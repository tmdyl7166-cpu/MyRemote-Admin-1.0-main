"""照片能力：只生成**合成样本**，永远不读取真实相册。

真实相册读取需要设备端在系统权限弹窗里由用户当场同意，本仓库的测试代理
只回传带水印的合成样本，用于把"授权 → 下发 → 回传 → 落库"整条链跑通。
"""
import hashlib
from typing import Any, Dict, List


def build_sample(seed: str, count: int = 3) -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    for index in range(1, count + 1):
        digest = hashlib.sha256(f"photo:{seed}:{index}".encode("utf-8")).hexdigest()
        items.append(
            {
                "name": f"synthetic-photo-{index:02d}.png",
                "width": 1280 if index % 2 else 1080,
                "height": 720 if index % 2 else 1440,
                "sha256_prefix": digest[:16],
                "watermark": "合成样本 · 不含真实照片",
            }
        )
    return {
        "kind": "photo_sample",
        "synthetic": True,
        "disclaimer": "这些是程序生成的样本条目，不是设备相册里的真实照片。",
        "items": items,
    }
