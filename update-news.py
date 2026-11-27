import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "latest-news.json"

FEEDS = [
    ("Digi24", "https://www.digi24.ro/rss"),
    ("HotNews", "https://hotnews.ro/rss"),
    ("Libertatea", "https://www.libertatea.ro/rss"),
    ("Gândul", "https://www.gandul.ro/rss"),
    ("DigiSport", "https://www.digisport.ro/rss"),
    ("ProSport", "https://www.prosport.ro/feed"),
]


def first_text(item, names):
    for name in names:
        node = item.find(name)
        if node is not None and node.text:
            return node.text.strip()
    return ""


def strip_html(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def infer_category(title, source=""):
    text = title.lower()
    if source in ("DigiSport", "ProSport"):
        return "Sport"
    if any(word in text for word in (
        "fotbal", "sport", "tenis", "fcsb", "dinamo", "cfr",
        "craiova", "handbal", "baschet", "rugby", "formula 1",
        "liga 1", "superliga", "campionatul", "echipa", "jucător",
        "jucator", "rapid", "u cluj", "fc voluntari", "petrolul",
        "universitatea", "real madrid", "fc barcelona", "nba",
        "atletism", "canotaj", "motogp", "box", "tenisman",
    )):
        return "Sport"
    if any(word in text for word in ("economie", "bursa", "bnr", "fiscal", "buget", "preț", "pret", "carburan", "energie")):
        return "Economie"
    if any(word in text for word in ("guvern", "parlament", "președint", "presedint", "prim-ministr", "politic", "minister")):
        return "Politică"
    if any(word in text for word in ("ucraina", "rusia", "sua", "trump", "europa", "japonia", "iran")):
        return "Externe"
    return "Actual"


def parse_feed(source, url):
    request = urllib.request.Request(url, headers={"User-Agent": "StiriInCap-NewsUpdater/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        xml = response.read()

    root = ET.fromstring(xml)
    items = root.findall(".//item")
    if not items:
        items = root.findall(".//{http://www.w3.org/2005/Atom}entry")

    news = []
    for item in items:
        if item.tag.endswith("item"):
            title = first_text(item, ("title",))
            link = first_text(item, ("link",))
            summary = first_text(item, ("description", "summary"))
            date = first_text(item, ("pubDate",))
        else:
            title = first_text(item, ("{http://www.w3.org/2005/Atom}title",))
            link_node = item.find("{http://www.w3.org/2005/Atom}link")
            link = link_node.get("href", "") if link_node is not None else ""
            summary = first_text(item, (
                "{http://www.w3.org/2005/Atom}summary",
                "{http://www.w3.org/2005/Atom}content",
            ))
            date = first_text(item, (
                "{http://www.w3.org/2005/Atom}published",
                "{http://www.w3.org/2005/Atom}updated",
            ))

        title = strip_html(title)
        summary = strip_html(summary)
        if not title or not link:
            continue

        published = None
        if date:
            try:
                parsed = parsedate_to_datetime(date)
            except (TypeError, ValueError, OverflowError):
                try:
                    parsed = datetime.fromisoformat(date.replace("Z", "+00:00"))
                except ValueError:
                    parsed = None
            if parsed:
                published = parsed.astimezone(timezone.utc).isoformat()

        news.append({
            "title": title,
            "url": link,
            "source": source,
            "summary": summary[:220],
            "category": infer_category(title, source),
            "published": published,
        })
    return news


def main():
    articles = []
    errors = []
    for source, url in FEEDS:
        try:
            articles.extend(parse_feed(source, url))
        except Exception as exc:
            errors.append(f"{source}: {exc}")

    unique = {}
    for article in articles:
        key = article["url"] or article["title"].lower()
        if key not in unique:
            unique[key] = article

    def sort_key(article):
        value = article["published"]
        if not value:
            return ""
        return value

    latest = sorted(unique.values(), key=sort_key, reverse=True)[:30]
    payload = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "articles": latest,
        "errors": errors,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(latest)} articles to {OUTPUT.name}")
    if errors:
        print("Feed errors:", *errors, sep="\n- ")
    return 0 if latest else 1


if __name__ == "__main__":
    sys.exit(main())
