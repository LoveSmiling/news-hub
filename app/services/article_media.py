"""Convert RSS article markup and attachments into reader blocks."""

import re
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from uuid import uuid4

from bs4 import BeautifulSoup

from app.utils.html_cleaner import clean_html


def _media_url(value: object, base: str) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        url = urljoin(base, value.strip())
        parts = urlsplit(url)
        if parts.scheme in ("http", "https") and parts.hostname and parts.username is None:
            return url
    except ValueError:
        pass
    return None


def _media_block(kind: str, url: str, *, alt: str = "", poster: str | None = None) -> dict:
    return {"kind": kind, "url": url, "alt": alt, "poster": poster}


def _bilibili_player(url: str) -> str | None:
    safe_url = _media_url(url, "")
    if not safe_url:
        return None
    parts = urlsplit(safe_url)
    if parts.hostname not in ("www.bilibili.com", "bilibili.com", "m.bilibili.com"):
        return None
    match = re.fullmatch(r"/video/(?:(BV[A-Za-z0-9]{10})|av([0-9]{1,18}))/?", parts.path)
    if not match:
        return None
    bvid, aid = match.groups()
    params = {"bvid": bvid} if bvid else {"aid": aid}
    page = parse_qs(parts.query).get("p", [""])[0]
    if re.fullmatch(r"[1-9][0-9]{0,5}", page):
        params["p"] = page
    params["autoplay"] = "0"
    return "https://player.bilibili.com/player.html?" + urlencode(params)


def feed_attachments(entry: dict) -> list[dict]:
    """Keep direct images and videos declared by RSS or Atom."""
    attachments = []
    for group in ("enclosures", "media_content", "media_thumbnail"):
        for attachment in entry.get(group, []):
            url = _media_url(attachment.get("href") or attachment.get("url"), entry.get("link", ""))
            if not url:
                continue
            mime = attachment.get("type", "").lower()
            medium = attachment.get("medium", "").lower()
            extension = urlsplit(url).path.lower().rsplit(".", 1)[-1]
            if mime.startswith("video/") or medium == "video" or extension in ("mp4", "webm", "ogv", "m4v"):
                attachments.append(_media_block("video", url))
            elif group == "media_thumbnail" or mime.startswith("image/") or medium == "image" or extension in (
                "jpg", "jpeg", "png", "webp", "gif", "avif",
            ):
                attachments.append(_media_block("image", url))
    return attachments


def _inline_blocks(html: str, base: str) -> list[str | dict]:
    if not re.search(r"<(?:img|video)\b", html, re.IGNORECASE):
        return []
    soup = BeautifulSoup(html, "html.parser")
    prefix = f"NewsHubMedia{uuid4().hex}"
    media = {}
    for tag in soup.find_all(["img", "video"]):
        if tag.parent is None or tag.find_parent(["script", "style", "iframe", "video", "audio", "template"]):
            continue
        if tag.name == "img":
            srcset = str(tag.get("srcset", "")).split(",", 1)[0].split()
            candidates = (tag.get("data-src"), tag.get("src"), srcset[0] if srcset else None)
            urls = (_media_url(value, base) for value in candidates)
            url = next((value for value in urls if value), None)
            if url:
                block = _media_block("image", url, alt=str(tag.get("alt", "")))
            else:
                continue
        else:
            candidates = [tag.get("src"), *(source.get("src") for source in tag.find_all("source"))]
            urls = (_media_url(value, base) for value in candidates)
            url = next((value for value in urls if value), None)
            if not url:
                continue
            block = _media_block("video", url, poster=_media_url(tag.get("poster"), base))
        marker = f"{prefix}{len(media)}"
        media[marker] = block
        tag.replace_with(f"\n\n{marker}\n\n")

    if not media:
        return []
    text = clean_html(str(soup), preserve_paragraphs=True)
    return [media.get(part) or part.strip() for part in re.split(rf"({prefix}\d+)", text) if part.strip()]


def reader_blocks(raw_data: dict | None, url: str, text: str, kind: str) -> list[dict]:
    data = raw_data or {}
    preferred = "body" if kind == "body" else "excerpt"
    fields = [("content", "body"), ("summary", "excerpt")]
    blocks = []
    seen = set()

    for field, field_kind in sorted(fields, key=lambda pair: pair[1] != preferred):
        raw = data.get(field)
        if not isinstance(raw, str) or not raw:
            continue
        inline = _inline_blocks(raw, url)
        if field_kind == kind and not inline:
            blocks.append({"kind": "text", "text": text})
        for part in inline:
            if isinstance(part, str):
                if field_kind == kind:
                    blocks.append({"kind": "text", "text": part})
                continue
            if part["url"] not in seen:
                seen.add(part["url"])
                blocks.append(part)

    for attachment in data.get("media") or []:
        if not isinstance(attachment, dict) or attachment.get("kind") not in ("image", "video"):
            continue
        media_url = _media_url(attachment.get("url"), url)
        if media_url and media_url not in seen:
            seen.add(media_url)
            blocks.append(_media_block(attachment["kind"], media_url))

    if not any(block["kind"] == "video" for block in blocks):
        player = _bilibili_player(url)
        if player:
            blocks.append(_media_block("bilibili", player))
    return blocks
