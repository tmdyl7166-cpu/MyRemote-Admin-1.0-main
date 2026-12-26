# MyRemote-Admin 外部执行 Worker（TASK-QUEUE-002）

被控端独立进程：注册信息与令牌由控制中心下发，本程序只负责**如实上报能力、领取匹配的任务、
真实执行、按执行代次回写结果**。纯 Python 标准库，无第三方依赖（3.10+）。

## 它做什么

| 环节 | 真实行为 |
| --- | --- |
| 能力探测 | `platform` / `os.cpu_count` / 物理内存 / `shutil.which` 逐个真实探测，探测不到的工具不上报 |
| 能力上报 | `POST /api/v1/workers/{ref}/capabilities` |
| 心跳 | `POST /api/v1/workers/{ref}/heartbeat`，带运行中数量（服务端据此判忙） |
| 领取 | `POST /api/v1/workers/{ref}/jobs/claim`，服务端按 `requirements` 与自报能力匹配；无匹配返回 204 |
| 执行 | `executor`：当前内置 `http_probe`（真实 HTTP GET）与 `echo`（协议自检，明确标注不算测试结果） |
| 回写 | `POST .../jobs/{ref}/finish`，**必须带领取时拿到的 `generation`**；旧代次返回 409 被拒 |

不做的事（刻意划清）：Worker **不能自注册**（令牌由管理员在控制中心创建后下发），
也 **不能** 把条目写成 CANCELLED / DEAD_LETTER（那是服务端与管理员的行为）。

## 部署

### 1. 在控制中心创建 Worker 并拿令牌（管理员）

```bash
curl -X POST http://<控制中心>/api/v1/workers \
  -H "Authorization: Bearer <管理员 JWT>" -H "Content-Type: application/json" \
  -d '{"name":"node-lab-1","host":"10.0.0.21","max_concurrency":2,
       "capabilities":{"os_name":"linux","arch":"x86_64"}}'
```

响应里的 `worker_ref`（`WRK-xxxxxxxx`）与 `token`（`workertok_...`，**只出现一次**）写入下面的配置。

### 2. 配置并启动

```yaml
# worker.yaml
base_url: http://127.0.0.1:8000
worker_ref: WRK-xxxxxxxx
token: workertok_xxxxxxxx
name: node-lab-1
max_concurrency: 2
executor: http_probe
```

```bash
# Linux / macOS
./scripts/run.sh worker.yaml
# Windows PowerShell
./scripts/run.ps1 -Config worker.yaml
# 或直接
python -m worker_agent.main --config worker.yaml
```

密钥建议走环境变量，不落文件：

```bash
MR_WORKER_REF=WRK-xxxxxxxx MR_WORKER_TOKEN=workertok_... ./scripts/run.sh worker.yaml
```

### 3. Docker

```bash
docker build -t myremote-worker .
docker run --rm -e MR_BASE_URL=http://control:8000 \
  -e MR_WORKER_REF=WRK-xxxxxxxx -e MR_WORKER_TOKEN=workertok_... myremote-worker
```

## 自检命令

```bash
python -m worker_agent.capabilities            # 打印本机真实探测到的能力
python -m worker_agent.main --print-capabilities
python -m worker_agent.main --config worker.yaml --once   # 领一条就跑，退出码 0=处理过 / 3=没任务
```

## 配置项

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `base_url` | `http://127.0.0.1:8000` | 控制中心地址 |
| `worker_ref` / `token` | 必填 | 管理员创建 Worker 时下发 |
| `max_concurrency` | `1` | 同时执行数；忙时不会再去领取（服务端也会判忙） |
| `poll_interval` | `2.0` | 空转等待秒数 |
| `heartbeat_interval` | `15` | 心跳间隔（服务端 90s 无心跳判离线） |
| `capabilities_interval` | `300` | 能力重新探测间隔（装了新工具会自动出现在下一轮派发依据里） |
| `executor` | `http_probe` | 执行器名，见 `worker_agent/runner.py` |
| `executor_timeout` | `30` | 单个任务的执行超时 |
| `extra_tools` | `[]` | 额外希望上报的工具名（仍须在 PATH 中真实存在） |
| `environments` | `["external-process"]` | 参与匹配的 `env_types` |
| `verify_tls` | `true` | HTTPS 控制中心证书校验 |

## 边界（诚实说明）

- 本轮执行器只到 `http_probe`：真实 HTTP 请求 + 响应头安全项采样。ZAP / Nmap / TLS 等
  工具适配器在 TASK-TOOL-001 接入，契约相同（`ExecutorResult`）。
- 结果目前回写到队列条目（状态 + 摘要 + 错误），结构化证据落库要等 TASK-EXECUTION-004
  的执行的证据通道；在此之前不会伪造 `evidence_records`。
- 进程级硬取消（收到取消信号真的杀掉子进程）属于 TASK-EXECUTION-004；当前 Worker 在执行
  结束回写时才会看到取消结果。
