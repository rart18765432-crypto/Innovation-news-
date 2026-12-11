"""
Fetch business/innovation news from RSS feeds, translate to Arabic,
and write docs/news.json for the static site.

Requirements: pip install feedparser deep-translator
"""
import json
import re
import html
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
from deep_translator import GoogleTranslator

ROOT = Path(__file__).parent
SOURCES = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
OUT = ROOT / "docs" / "news.json"

MAX_PER_SOURCE = 10
MAX_AGE = timedelta(days=3)
MAX_TOTAL = 300


def clean(text: str, limit: int = 300) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit] + ("…" if len(text) > limit else "")


def to_arabic(text: str, src_lang: str) -> str:
    if not text or src_lang == "ar":
        return text
    try:
        return GoogleTranslator(source=src_lang, target="ar").translate(text) or ""
    except Exception as e:
        print(f"  translation failed: {e}")
        return ""


def parse_date(entry) -> datetime | None:
    struct = entry.get("published_parsed") or entry.get("updated_parsed")
    if not struct:
        return None
    return datetime(*struct[:6], tzinfo=timezone.utc)


def load_previous() -> dict:
    """Reuse earlier translations so each run only translates new items."""
    if not OUT.exists():
        return {}
    data = json.loads(OUT.read_text(encoding="utf-8"))
    return {item["link"]: item for item in data.get("items", [])}


def main():
    previous = load_previous()
    now = datetime.now(timezone.utc)
    items = []

    for src in SOURCES:
        print(f"Fetching {src['name']}...")
        feed = feedparser.parse(src["url"])
        for entry in feed.entries[:MAX_PER_SOURCE]:
            link = entry.get("link")
            if not link:
                continue
            published = parse_date(entry)
            if published and now - published > MAX_AGE:
                continue

            old = previous.get(link)
            if old and old.get("title_ar") and old.get("source") == src["name"]:
                items.append(old)
                continue

            title = clean(entry.get("title", ""), 200)
            summary = clean(entry.get("summary", ""), 300)
            items.append({
                "title": title,
                "title_ar": to_arabic(title, src["lang"]),
                "summary": summary,
                "summary_ar": to_arabic(summary, src["lang"]),
                "link": link,
                "source": src["name"],
                "lang": src["lang"],
                "published": published.isoformat() if published else None,
            })

    items.sort(key=lambda i: i["published"] or "", reverse=True)
    items = items[:MAX_TOTAL]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps({"updated": now.isoformat(), "items": items},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Wrote {len(items)} items to {OUT}")


if __name__ == "__main__":
    main()
