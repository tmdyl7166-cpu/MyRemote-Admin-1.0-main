"""公共入口：按 User-Agent 识别设备系统（不落库、不追踪个人）。"""
from typing import Dict

IOS_MARKERS = ("iphone", "ipad", "ipod", "ios")
ANDROID_MARKERS = ("android",)
WINDOWS_MARKERS = ("windows nt", "windows phone", "win64", "win32")


def detect(ua: str | None) -> Dict[str, object]:
    """返回 os_family / label / 是否支持，识别不到就给 unknown（不猜）。"""
    text = (ua or "").lower()
    if not text:
        return {"os_family": "unknown", "label": "未识别", "supported": False, "reason": "没有收到 User-Agent"}
    if any(marker in text for marker in IOS_MARKERS):
        return {"os_family": "ios", "label": "iOS", "supported": True, "reason": "命中 iOS / iPhone / iPad 特征"}
    if any(marker in text for marker in ANDROID_MARKERS):
        return {"os_family": "android", "label": "Android", "supported": True, "reason": "命中 Android 特征"}
    if any(marker in text for marker in WINDOWS_MARKERS):
        return {"os_family": "windows", "label": "Windows", "supported": True, "reason": "命中 Windows NT 特征"}
    return {"os_family": "unknown", "label": "未识别", "supported": False, "reason": "User-Agent 里没有受支持的平台特征"}
