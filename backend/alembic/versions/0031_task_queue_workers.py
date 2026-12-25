"""持久化任务队列 + Worker 注册心跳（task_queue / workers / worker_events）（0031 / TASK-QUEUE-001）

Revision ID: 0031_task_queue_workers
Revises: 0030_execution_nodes
Create Date: 2026-12-25

背景（总任务书 §6.1）：现有"异步执行"是**进程内** `ThreadPoolExecutor(4)` + 内存 `set`
（`backend/services/execution_runner.py`）。它能防止事件循环被阻塞，但不能回答：

- 进程重启后，排队中的任务去哪了？（现实现一律标 UNKNOWN，等于丢队列）
- 谁在执行？执行者还在吗？（没有 Worker 实体、没有心跳）
- 同一任务会不会被两个进程同时执行？（只有单进程内存锁）
- 执行者挂了，任务能不能自动重排？（没有租约 → 没有重排）

本迁移只做新增，不改既有表语义：

1. `workers`：Worker 台账
   - `worker_ref` UNIQUE（`WRK-XXXXXXXX`）；
   - `node_pk` 可空外键到 `execution_nodes`：Worker 是**跑在某个执行节点上的进程**，
     节点是机器、Worker 是进程，两者不是同一层，也不重复建节点表；
   - `token_hash` 只存 `sha256`，明文仅在注册/轮换响应出现一次（与节点同一套做法）；
   - `configured_status`（offline/draining/disabled）与读取时计算的在线态分开，
     `last_heartbeat_at` 是事实，不因读取而改写；
   - `capability_tags` / `max_concurrency` / `running_tasks`：Worker 自报，服务端不伪造。
2. `worker_events`：只追加历史（registered/heartbeat/status_changed/token_rotated）。
3. `task_queue`：持久化队列条目
   - `job_ref` UNIQUE（`JOB-XXXXXXXX`）；
   - `task_id` → `test_tasks.id`（CASCADE）：队列是"任务的执行请求"，不复制任务本体；
   - `campaign_id` → `test_campaigns.id`（CASCADE）：项目隔离在 SQL 层可过滤；
   - `status`：QUEUED / LEASED / RUNNING / SUCCEEDED / FAILED / CANCELLED / TIMEOUT / DEAD_LETTER；
   - `attempt` / `max_attempts` / `available_at`：重试与退避；
   - `lease_token` + `lease_expires_at` + `worker_pk`：**租约**，Worker 挂了租约自然过期，
     由 sweep 重排或进 DEAD_LETTER（不假设成功）；
   - `cancel_requested`：排队中可直接取消；执行中只能登记"取消请求"（无法中断已在跑的子进程，
     这一点必须在接口与页面上如实说明）；
   - 部分唯一索引 `uq_task_queue_open_task(task_id) WHERE status IN ('QUEUED','LEASED','RUNNING')`：
     同一任务**同时只能有一个未结束的队列条目**，由数据库保证，不靠内存锁。
4. **不新增权限码**：队列读用 `task.read`、取消/重试用 `task.update`；Worker 台账复用
   `node.read` / `node.manage`（Worker 与执行节点同属执行侧基础设施，不再造第二套权限）。

降级：删三个表与索引，不动任务、节点与任何既有数据。
"""

import sqlalchemy as sa
from alembic import op

revision = "0031_task_queue_workers"
down_revision = "0030_execution_nodes"
branch_labels = None
depends_on = None

WORKERS = "workers"
WORKER_EVENTS = "worker_events"
QUEUE = "task_queue"

WORKER_INDEXES = (
    "ix_workers_last_heartbeat_at",
    "ix_workers_status",
    "ix_workers_node_pk",
)
WORKER_EVENT_INDEXES = ("ix_worker_events_worker_pk", "ix_worker_events_created_at")
QUEUE_INDEXES = (
    "ix_task_queue_task_id",
    "ix_task_queue_campaign_id",
    "ix_task_queue_status",
    "ix_task_queue_available_at",
    "ix_task_queue_lease_expires_at",
)
QUEUE_OPEN_UNIQUE_INDEX = "uq_task_queue_open_task"
QUEUE_OPEN_PREDICATE = sa.text("status IN ('QUEUED', 'LEASED', 'RUNNING')")


def _inspector():
    return sa.inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return name in _inspector().get_table_names()


def _create_workers_table() -> None:
    if _has_table(WORKERS):
        return
    op.create_table(
        WORKERS,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("worker_ref", sa.String(32), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("host", sa.String(255), nullable=True),
        sa.Column("process_id", sa.Integer(), nullable=True),
        sa.Column("version", sa.String(64), nullable=True),
        sa.Column(
            "node_pk",
            sa.String(),
            sa.ForeignKey("execution_nodes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("configured_status", sa.String(16), nullable=False, server_default="offline"),
        sa.Column("status", sa.String(16), nullable=False, server_default="offline"),
        sa.Column("capability_tags", sa.JSON(), nullable=True),
        sa.Column("max_concurrency", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("running_tasks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("last_heartbeat_at", sa.DateTime(), nullable=True),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("token_hint", sa.String(16), nullable=False),
        sa.Column("token_rotated_at", sa.DateTime(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.UniqueConstraint("worker_ref", name="uq_worker_ref"),
    )
    for index_name, columns in (
        (WORKER_INDEXES[0], ["last_heartbeat_at"]),
        (WORKER_INDEXES[1], ["status"]),
        (WORKER_INDEXES[2], ["node_pk"]),
    ):
        op.create_index(index_name, WORKERS, columns, unique=False)


def _create_worker_events_table() -> None:
    if _has_table(WORKER_EVENTS):
        return
    op.create_table(
        WORKER_EVENTS,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "worker_pk",
            sa.String(),
            sa.ForeignKey(f"{WORKERS}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_id", sa.String(32), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.String(), nullable=True),
        sa.Column("actor_name", sa.String(64), nullable=True),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.UniqueConstraint("event_id", name="uq_worker_event_id"),
    )
    op.create_index(WORKER_EVENT_INDEXES[0], WORKER_EVENTS, ["worker_pk"], unique=False)
    op.create_index(WORKER_EVENT_INDEXES[1], WORKER_EVENTS, ["created_at"], unique=False)


def _create_queue_table() -> None:
    if _has_table(QUEUE):
        return
    op.create_table(
        QUEUE,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("job_ref", sa.String(32), nullable=False),
        sa.Column(
            "task_id",
            sa.String(),
            sa.ForeignKey("test_tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "campaign_id",
            sa.String(),
            sa.ForeignKey("test_campaigns.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("requested_by", sa.String(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="QUEUED"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("available_at", sa.DateTime(), nullable=False),
        sa.Column("lease_token", sa.String(64), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(), nullable=True),
        sa.Column(
            "worker_pk",
            sa.String(),
            sa.ForeignKey(f"{WORKERS}.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("execution_id", sa.String(32), nullable=True),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="1800"),
        sa.Column("lease_seconds", sa.Integer(), nullable=False, server_default="300"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.UniqueConstraint("job_ref", name="uq_task_queue_job_ref"),
    )
    for index_name, columns in (
        (QUEUE_INDEXES[0], ["task_id"]),
        (QUEUE_INDEXES[1], ["campaign_id"]),
        (QUEUE_INDEXES[2], ["status"]),
        (QUEUE_INDEXES[3], ["available_at"]),
        (QUEUE_INDEXES[4], ["lease_expires_at"]),
    ):
        op.create_index(index_name, QUEUE, columns, unique=False)
    # 同一任务同时只允许一个未结束的队列条目：由数据库保证唯一性，不依赖内存锁
    op.create_index(
        QUEUE_OPEN_UNIQUE_INDEX,
        QUEUE,
        ["task_id"],
        unique=True,
        sqlite_where=QUEUE_OPEN_PREDICATE,
        postgresql_where=QUEUE_OPEN_PREDICATE,
    )


def upgrade() -> None:
    _create_workers_table()
    _create_worker_events_table()
    _create_queue_table()


def downgrade() -> None:
    if _has_table(QUEUE):
        existing = {idx["name"] for idx in _inspector().get_indexes(QUEUE)}
        for index_name in (*QUEUE_INDEXES, QUEUE_OPEN_UNIQUE_INDEX):
            if index_name in existing:
                op.drop_index(index_name, table_name=QUEUE)
        op.drop_table(QUEUE)

    if _has_table(WORKER_EVENTS):
        existing = {idx["name"] for idx in _inspector().get_indexes(WORKER_EVENTS)}
        for index_name in WORKER_EVENT_INDEXES:
            if index_name in existing:
                op.drop_index(index_name, table_name=WORKER_EVENTS)
        op.drop_table(WORKER_EVENTS)

    if _has_table(WORKERS):
        existing = {idx["name"] for idx in _inspector().get_indexes(WORKERS)}
        for index_name in WORKER_INDEXES:
            if index_name in existing:
                op.drop_index(index_name, table_name=WORKERS)
        op.drop_table(WORKERS)
