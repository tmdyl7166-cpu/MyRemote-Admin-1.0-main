"""文件能力：只列出**合成文件条目**，不读取设备真实文件内容。

文件审计关注的是"用户授权了哪些类型、设备回报了哪些条目、证据是否可复核"，
而不是拿到文件正文。测试代理回传条目元信息（名称/大小/哈希前缀），
不带内容，也不支持目录遍历。
"""
import hashlib
from typing import Any, Dict, List


def build_sample(seed: str, count: int = 3) -> Dict[str, Any]:
    names = ["sample-report.pdf", "sample-dataset.csv", "sample-notes.txt"]
    items: List[Dict[str, Any]] = []
    for index in range(min(count, len(names))):
        digest = hashlib.sha256(f"file:{seed}:{index}".encode("utf-8")).hexdigest()
        items.append(
            {
                "name": names[index],
                "size_bytes": 1024 * (index + 1) * 7,
                "sha256_prefix": digest[:16],
                "contains_real_content": False,
                "note": "合成条目 · 不含文件正文",
            }
        )
    return {
        "kind": "file_sample",
        "synthetic": True,
        "disclaimer": "这些是程序生成的条目，不代表设备上存在同名真实文件，也不含文件内容。",
        "items": items,
    }
