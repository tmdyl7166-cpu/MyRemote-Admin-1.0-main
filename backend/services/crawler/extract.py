"""HTML 结构抽取：标题、正文、链接、图片（含 alt）。

用标准库 `html.parser` 真解析，而不是正则切标签：
- 跳过 script/style/noscript 的内容，正文才干净；
- 记录链接的锚文本，命中关键词时能给出上下文；
- 图片保留 src（转绝对地址）与 alt，alt 本身就是"名称"匹配的一类证据。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Dict, List
from urllib.parse import urljoin, urlparse

MAX_LINKS = 500
MAX_IMAGES = 200
TEXT_LIMIT = 20000
SKIP_TAGS = {"script", "style", "noscript", "template"}


@dataclass
class ParsedPage:
    title: str = ""
    description: str = ""
    text: str = ""
    links: List[Dict[str, str]] = field(default_factory=list)
    images: List[Dict[str, str]] = field(default_factory=list)
    text_truncated: bool = False

    def to_dict(self) -> Dict[str, object]:
        return {
            "title": self.title,
            "description": self.description,
            "text_length": len(self.text),
            "text_truncated": self.text_truncated,
            "links": len(self.links),
            "images": len(self.images),
        }


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: List[str] = []
        self.text_parts: List[str] = []
        self.links: List[Dict[str, str]] = []
        self.images: List[Dict[str, str]] = []
        self.description = ""
        self._skip_depth = 0
        self._in_title = False
        self._anchor_href: str = ""

    def handle_starttag(self, tag: str, attrs) -> None:
        name = tag.lower()
        attr = {key.lower(): (value or "") for key, value in attrs}
        if name in SKIP_TAGS:
            self._skip_depth += 1
            return
        if name == "title":
            self._in_title = True
            return
        if name == "meta":
            if (attr.get("name") or "").lower() == "description" and attr.get("content"):
                self.description = attr["content"][:400]
            if (attr.get("property") or "").lower() == "og:description" and not self.description:
                self.description = attr.get("content", "")[:400]
            return
        if name == "img":
            src = attr.get("src") or attr.get("data-src") or ""
            if src and not src.startswith("data:") and len(self.images) < MAX_IMAGES:
                self.images.append({"src": src, "alt": attr.get("alt", "")[:200]})
            return
        if name == "a":
            href = attr.get("href") or ""
            if href and len(self.links) < MAX_LINKS:
                self._anchor_href = href
                self.links.append({"href": href, "text": ""})
            return

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        name = tag.lower()
        if name in SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if name == "title":
            self._in_title = False
            return
        if name == "a":
            self._anchor_href = ""

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if self._in_title:
            self.title_parts.append(data)
            return
        text = data.strip()
        if not text:
            return
        if sum(len(part) for part in self.text_parts) < TEXT_LIMIT:
            self.text_parts.append(text)
        if self._anchor_href and self.links:
            self.links[-1]["text"] = (self.links[-1]["text"] + text)[:120]


def parse_page(html: str, base_url: str) -> ParsedPage:
    parser = _PageParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # noqa: BLE001 - 畸形 HTML 尽量用已解析出来的部分
        pass
    raw_text = " ".join(parser.text_parts)
    page = ParsedPage(
        title=" ".join(part.strip() for part in parser.title_parts).strip()[:300],
        description=parser.description,
        text=raw_text[:TEXT_LIMIT],
        text_truncated=len(raw_text) >= TEXT_LIMIT,
    )
    seen_links = set()
    for item in parser.links:
        absolute = _absolute(item["href"], base_url)
        if not absolute or absolute in seen_links:
            continue
        seen_links.add(absolute)
        page.links.append({"url": absolute, "text": item.get("text", "")})
    seen_images = set()
    for item in parser.images:
        absolute = _absolute(item["src"], base_url)
        if not absolute or absolute in seen_images:
            continue
        seen_images.add(absolute)
        page.images.append({"url": absolute, "alt": item.get("alt", "")})
    return page


def _absolute(href: str, base_url: str) -> str:
    if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
        return ""
    absolute = urljoin(base_url, href.strip())
    if urlparse(absolute).scheme not in ("http", "https"):
        return ""
    return absolute.split("#", 1)[0]


def snippet(text: str, needle: str, span: int = 70) -> str:
    """取关键词上下文；找不到返回空串，不编造。"""
    if not needle or not text:
        return ""
    index = text.lower().find(needle.lower())
    if index < 0:
        return ""
    start = max(0, index - span)
    end = min(len(text), index + len(needle) + span)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(text) else ""
    return f"{prefix}{text[start:end].strip()}{suffix}"
