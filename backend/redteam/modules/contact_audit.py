"""联系人能力：只生成**虚构联系人**，不读取真实通讯录。

真实通讯录需要用户在系统弹窗里当场授权，且本仓库测试代理不实现该读取；
这里返回固定格式的假数据，用于验证授权闸门、任务下发与结果落库。
"""
import hashlib
from typing import Any, Dict, List


def build_sample(seed: str, count: int = 3) -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    for index in range(1, count + 1):
        digest = hashlib.sha256(f"contact:{seed}:{index}".encode("utf-8")).hexdigest()
        items.append(
            {
                "display_name": f"样本联系人 {index:02d}",
                "phone": f"000-0000-{index:04d}",
                "email": f"sample{index:02d}@example.invalid",
                "note": "虚构数据 · 不可用于真实联系",
                "sha256_prefix": digest[:12],
            }
        )
    return {
        "kind": "contact_sample",
        "synthetic": True,
        "disclaimer": "这些是程序生成的虚构联系人，不是设备通讯录里的真实数据。",
        "items": items,
    }
