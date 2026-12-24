"""红方设备测试中心（同意优先）。

这个包**不是**远控组件，边界写死在代码里：

1. 设备必须由管理员/普通测试用户先登记，登记响应一次性返回设备令牌，库里只存 sha256；
2. 设备在线状态只由设备主动心跳驱动（`device_manager/heartbeat.py`），后台不做隐蔽保活；
3. 任何照片 / 联系人 / 文件能力都要求设备侧用户**显式授予**对应 scope，
   撤销后立即失效（`authorization/`）；
4. 所有任务只产出**合成样本**（`modules/`），不含真实照片、真实联系人、真实文件内容；
5. 不提供隐藏安装、绕过系统权限、静默采集、隐蔽上传的任何入口。

对外 API 在 `backend/api/v1/redteam.py`，前端在 `frontend/src/pages/redteam/`。
"""

SCOPES = {
    "photo": "照片样本",
    "contact": "联系人样本",
    "file": "文件样本",
}

# 任务类型 -> 需要用户授予的 scope
TASK_SCOPE = {
    "photo_sample": "photo",
    "contact_sample": "contact",
    "file_sample": "file",
}

# 心跳 TTL：超过这个秒数没有心跳即视为离线（前端如实显示"最后在线时间"，不伪装在线）
HEARTBEAT_TTL_SECONDS = 90
