# API
Swagger：`/docs`。健康检查 `GET /health`。
管理员登录 `POST /api/v1/auth/login`，返回 Bearer token。
管理员：`GET /api/v1/devices`、`GET /api/v1/tasks`、`GET /api/v1/audit`、`POST /api/v1/tasks`、`GET /api/v1/devices/{id}/grants`、`PUT /api/v1/devices/{id}/grants`（当前仅撤销）。
Agent：`POST /api/v1/devices/register`（X-Enrollment-Token）、`POST /api/v1/devices/heartbeat`、`GET /api/v1/devices/{id}/tasks`、`POST /api/v1/tasks/{id}/result`（X-Device-Token）。
