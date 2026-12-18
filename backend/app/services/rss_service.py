from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
from xml.etree.ElementTree import Element

from defusedxml import ElementTree as DefusedET
from fastapi import status

from app.core.exceptions import AppException
from app.core.url_safety import fetch_url_safely

ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"
ATOM_NS = "http://www.w3.org/2005/Atom"
PODCAST_NS = "https://podcastindex.org/namespace/1.0"


@dataclass
class ParsedEpisode:
    external_id: str
    title: str
    description: str | None = None
    published_at: datetime | None = None
    media_url: str | None = None
    transcript_url: str | None = None
    duration_seconds: int | None = None
    thumbnail_url: str | None = None


@dataclass
class ParsedFeed:
    feed_url: str
    title: str
    description: str | None = None
    image_url: str | None = None
    episodes: list[ParsedEpisode] = field(default_factory=list)


def _strip_ns(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _child_text(parent: Element, *names: str) -> str | None:
    for name in names:
        el = parent.find(name)
        if el is not None and el.text and el.text.strip():
            return el.text.strip()
    return None


def _parse_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    cleaned = raw.strip()
    try:
        dt = parsedate_to_datetime(cleaned)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        pass
    try:
        iso = cleaned.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _parse_duration(raw: str | None) -> int | None:
    if not raw:
        return None
    cleaned = raw.strip()
    if cleaned.isdigit():
        return int(cleaned)
    parts = cleaned.split(":")
    try:
        nums = [int(p) for p in parts]
        if len(nums) == 3:
            return nums[0] * 3600 + nums[1] * 60 + nums[2]
        if len(nums) == 2:
            return nums[0] * 60 + nums[1]
    except ValueError:
        return None
    return None


def _fallback_guid(feed_url: str, title: str, published_raw: str | None, media_url: str | None) -> str:
    basis = f"{feed_url}|{title}|{published_raw or ''}|{media_url or ''}"
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def parse_rss_xml(xml_bytes: bytes, feed_url: str) -> ParsedFeed:
    """Safely parse RSS 2.0 or Atom XML bytes into structured podcast metadata and episodes."""
    try:
        root = DefusedET.fromstring(xml_bytes)
    except Exception:
        raise AppException(
            message="The provided URL did not return valid RSS or Atom XML.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="MALFORMED_RSS_FEED",
        )

    root_name = _strip_ns(root.tag).lower()

    if root_name == "rss" or root.find("channel") is not None:
        channel = root.find("channel")
        if channel is None:
            raise AppException(
                message="RSS feed is missing a <channel> element.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="MALFORMED_RSS_FEED",
            )

        title = _child_text(channel, "title") or "Untitled Podcast"
        description = _child_text(channel, "description", f"{{{ITUNES_NS}}}summary")

        image_url: str | None = None
        itunes_img = channel.find(f"{{{ITUNES_NS}}}image")
        if itunes_img is not None and itunes_img.attrib.get("href"):
            image_url = itunes_img.attrib["href"].strip()
        if not image_url:
            img_el = channel.find("image")
            if img_el is not None:
                image_url = _child_text(img_el, "url")

        episodes: list[ParsedEpisode] = []
        for item in channel.findall("item"):
            ep_title = _child_text(item, "title")
            if not ep_title:
                continue

            ep_desc = _child_text(item, "description", f"{{{ITUNES_NS}}}summary")
            pub_raw = _child_text(item, "pubDate")
            published_at = _parse_datetime(pub_raw)

            enclosure = item.find("enclosure")
            media_url = enclosure.attrib.get("url", "").strip() if enclosure is not None else None
            if not media_url:
                media_url = _child_text(item, "link")

            guid = _child_text(item, "guid") or _fallback_guid(feed_url, ep_title, pub_raw, media_url)
            duration_seconds = _parse_duration(_child_text(item, f"{{{ITUNES_NS}}}duration"))

            ep_img_el = item.find(f"{{{ITUNES_NS}}}image")
            ep_thumb = (
                ep_img_el.attrib.get("href", "").strip()
                if ep_img_el is not None and ep_img_el.attrib.get("href")
                else image_url
            )

            transcript_url: str | None = None
            for tr_el in item:
                if _strip_ns(tr_el.tag).lower() != "transcript":
                    continue
                tr_url = tr_el.attrib.get("url", "").strip()
                tr_type = tr_el.attrib.get("type", "").lower()
                if not tr_url:
                    continue
                if any(t in tr_type for t in ("vtt", "srt", "subrip", "plain")) or tr_url.lower().endswith(
                    (".vtt", ".srt", ".txt")
                ):
                    transcript_url = tr_url
                    break
                if transcript_url is None:
                    transcript_url = tr_url

            episodes.append(
                ParsedEpisode(
                    external_id=guid[:512],
                    title=ep_title[:500],
                    description=ep_desc,
                    published_at=published_at,
                    media_url=media_url[:1024] if media_url else None,
                    transcript_url=transcript_url[:1024] if transcript_url else None,
                    duration_seconds=duration_seconds,
                    thumbnail_url=ep_thumb[:1024] if ep_thumb else None,
                )
            )

        return ParsedFeed(
            feed_url=feed_url,
            title=title[:255],
            description=description,
            image_url=image_url[:1024] if image_url else None,
            episodes=episodes,
        )

    if root_name == "feed":
        title = _child_text(root, f"{{{ATOM_NS}}}title", "title") or "Untitled Podcast"
        description = _child_text(root, f"{{{ATOM_NS}}}subtitle", "subtitle")
        image_url = _child_text(root, f"{{{ATOM_NS}}}logo", "logo", f"{{{ATOM_NS}}}icon", "icon")

        episodes = []
        entries = root.findall(f"{{{ATOM_NS}}}entry") or root.findall("entry")
        for entry in entries:
            ep_title = _child_text(entry, f"{{{ATOM_NS}}}title", "title")
            if not ep_title:
                continue

            ep_desc = _child_text(
                entry,
                f"{{{ATOM_NS}}}summary",
                "summary",
                f"{{{ATOM_NS}}}content",
                "content",
            )
            pub_raw = _child_text(
                entry,
                f"{{{ATOM_NS}}}published",
                "published",
                f"{{{ATOM_NS}}}updated",
                "updated",
            )
            published_at = _parse_datetime(pub_raw)

            media_url = None
            for link_el in entry.findall(f"{{{ATOM_NS}}}link") + entry.findall("link"):
                href = link_el.attrib.get("href", "").strip()
                rel = link_el.attrib.get("rel", "alternate")
                if rel == "enclosure" and href:
                    media_url = href
                    break
                if not media_url and href:
                    media_url = href

            guid = _child_text(entry, f"{{{ATOM_NS}}}id", "id") or _fallback_guid(
                feed_url, ep_title, pub_raw, media_url
            )

            episodes.append(
                ParsedEpisode(
                    external_id=guid[:512],
                    title=ep_title[:500],
                    description=ep_desc,
                    published_at=published_at,
                    media_url=media_url[:1024] if media_url else None,
                    duration_seconds=None,
                    thumbnail_url=image_url[:1024] if image_url else None,
                )
            )

        return ParsedFeed(
            feed_url=feed_url,
            title=title[:255],
            description=description,
            image_url=image_url[:1024] if image_url else None,
            episodes=episodes,
        )

    raise AppException(
        message="Unsupported XML document. Expected an RSS 2.0 or Atom feed.",
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        code="MALFORMED_RSS_FEED",
    )


def fetch_and_parse_feed(feed_url: str) -> ParsedFeed:
    final_url, xml_bytes = fetch_url_safely(feed_url)
    return parse_rss_xml(xml_bytes, final_url)
