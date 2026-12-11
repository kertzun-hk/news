"""News and Weather web app. Run: python app.py  then open http://localhost:8000"""
import json
import os
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import weather

PAGE = Path(__file__).parent / "static" / "index.html"
FEEDS = {
    "top": "https://feeds.bbci.co.uk/news/rss.xml",
    "uk": "https://feeds.bbci.co.uk/news/uk/rss.xml",
    "world": "https://feeds.bbci.co.uk/news/world/rss.xml",
    "business": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "technology": "https://feeds.bbci.co.uk/news/technology/rss.xml",
}
_cache = {}
# Each forecast refresh costs 2 Met Office calls; stay under 360 a day.
MAX_REFRESHES = 170
_used = {"day": None, "count": 0}


def get_forecast(lat, lon, key):
    today = datetime.now(timezone.utc).date()
    if _used["day"] != today:
        _used.update(day=today, count=0)
    if _used["count"] >= MAX_REFRESHES:
        raise weather.WeatherError("Daily forecast limit reached. Try again tomorrow.")
    _used["count"] += 1
    return weather.get_weather(lat, lon, key)


def cached(key, seconds, make):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < seconds:
        return hit[1]
    value = make()
    if len(_cache) > 500:
        _cache.clear()
    _cache[key] = (time.time(), value)
    return value


def get_json(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.load(r)


def find_place(text):
    """UK postcode or place name -> (name, lat, lon), via postcodes.io (no key)."""
    quoted = urllib.parse.quote(text.strip(), safe="")
    if any(c.isdigit() for c in text):
        r = get_json(f"https://api.postcodes.io/postcodes/{quoted}")["result"]
        return r["postcode"], r["latitude"], r["longitude"]
    results = get_json(f"https://api.postcodes.io/places?limit=10&q={quoted}")["result"]
    if not results:
        raise LookupError
    # Prefer a city or town over a hamlet with the same name.
    rank = {"City": 0, "Town": 1}
    r = min(results, key=lambda p: (p["name_1"].lower() != text.strip().lower(),
                                    rank.get(p["local_type"], 2)))
    return r["name_1"], r["latitude"], r["longitude"]


def sample_weather():
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    hour = lambda i: {"time": (now + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%MZ"),
                      "temp_c": 7 + i % 3, "feels_like_c": 4 + i % 3, "summary": "Cloudy",
                      "rain_chance_pct": 20, "wind_mph": 11}
    return {"location": "London", "now": hour(0), "next_hours": [hour(i) for i in range(1, 13)],
            "days": [{"date": (now + timedelta(days=i)).strftime("%Y-%m-%d"), "high_c": 9,
                      "low_c": 4, "summary": "Cloudy", "rain_chance_pct": 20, "wind_mph": 11}
                     for i in range(7)]}


def weather_for(query):
    name, lat, lon = None, 51.5074, -0.1278
    if query.get("q"):
        text = query["q"][0][:60]
        name, lat, lon = cached(("place", text.lower()), 86400, lambda: find_place(text))
    elif query.get("lat") and query.get("lon"):
        lat, lon = float(query["lat"][0]), float(query["lon"][0])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError
    key = os.environ.get("MET_OFFICE_API_KEY")
    if not key:
        return {**sample_weather(), "sample": True}
    lat, lon = round(lat, 2), round(lon, 2)
    result = cached(("wx", lat, lon), 1800, lambda: get_forecast(lat, lon, key))
    return {**result, "location": name or result["location"]}


def live_news():
    """Live coverage pages currently listed in any of the feeds."""
    found, loaded = {}, 0
    for topic in FEEDS:
        try:
            items = news_for(topic)
        except Exception:
            continue
        loaded += 1
        for item in items:
            if "/live/" in item["link"]:
                found.setdefault(item["link"].split("?")[0], item)
    if not loaded:
        raise OSError("No news feed could be loaded")
    return list(found.values())


def news_for(topic):
    def load():
        with urllib.request.urlopen(FEEDS[topic], timeout=10) as r:
            root = ET.fromstring(r.read())
        return [{"title": i.findtext("title", ""), "summary": i.findtext("description", ""),
                 "link": i.findtext("link", ""), "published": i.findtext("pubDate", "")}
                for i in root.iter("item")]
    return cached(("news", topic), 600, load)[:30]


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, kind="application/json"):
        if kind == "application/json":
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(url.query)
        if url.path == "/":
            return self.send(200, PAGE.read_bytes(), "text/html")
        try:
            if url.path == "/api/weather":
                return self.send(200, weather_for(query))
            if url.path == "/api/news":
                topic = query.get("topic", ["top"])[0]
                if topic == "live":
                    return self.send(200, live_news())
                if topic in FEEDS:
                    return self.send(200, news_for(topic))
            self.send(404, {"error": "Not found"})
        except weather.WeatherError as e:
            self.send(502, {"error": str(e)})
        except Exception as e:
            self.log_error("%r", e)
            what = "news" if url.path == "/api/news" else "weather. Check the place name or postcode"
            self.send(502, {"error": f"Could not load the {what}."})


if __name__ == "__main__":
    address = (os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", 8000)))
    print(f"Open http://localhost:{address[1]}")
    if not os.environ.get("MET_OFFICE_API_KEY"):
        print("No MET_OFFICE_API_KEY set: showing SAMPLE weather.")
    ThreadingHTTPServer(address, Handler).serve_forever()
