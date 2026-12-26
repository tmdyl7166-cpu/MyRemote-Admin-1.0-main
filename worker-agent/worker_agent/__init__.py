"""MyRemote-Admin 外部执行 Worker（TASK-QUEUE-002）

本包是一个**独立进程**，通过控制中心公开的 Worker 协议领取任务：

    POST /api/v1/workers/{worker_ref}/capabilities        上报本机检测到的能力
    POST /api/v1/workers/{worker_ref}/heartbeat           心跳（含运行中数量）
    POST /api/v1/workers/{worker_ref}/jobs/claim          拉取一条匹配自己能力的条目
    POST /api/v1/workers/{worker_ref}/jobs/{ref}/start    宣告开始（带执行代次）
    POST /api/v1/workers/{worker_ref}/jobs/{ref}/finish   回写结果（带执行代次，旧代次会被拒绝）

设计约束（刻意的，不是遗漏）：

- **不自行注册**：Worker 行与令牌由控制中心管理员创建后下发（`worker_ref` + `token`），
  避免任何人凭网络可达就给自己发一张执行牌照。
- **能力必须本机实测**：`capabilities.py` 用 `shutil.which` / `platform` 真实探测，
  探测不到的工具不会上报，服务端也就不会把需要该工具的任务派给我。
- **执行代次必须回传**：`start` / `finish` 都带 `generation`，租约过期被重新派发后，
  旧代次的回写会被服务端 409 拒绝（fencing），不会覆盖新执行者的结果。
- **只报自己真做了的事**：执行器返回非 0 就报 FAILED；本轮执行器是 `http_probe`
  （真实 HTTP GET），完整的工具适配器接入属于 TASK-TOOL-001。
"""

__version__ = "1.0.0"
