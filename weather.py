"""Current conditions and forecast from Met Office Weather DataHub (Site-Specific).

Usage:
    export MET_OFFICE_API_KEY="your-key"        # Windows: set MET_OFFICE_API_KEY=your-key
    python weather.py                            # central London
    python weather.py 53.4808 -2.2426            # any latitude / longitude
    python weather.py 53.4808 -2.2426 --json     # output for your app to consume
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

BASE_URL = "https://data.hub.api.metoffice.gov.uk/sitespecific/v0/point"

WEATHER_CODES = {
    -1: "Trace rain", 0: "Clear night", 1: "Sunny", 2: "Partly cloudy", 3: "Partly cloudy",
    5: "Mist", 6: "Fog", 7: "Cloudy", 8: "Overcast",
    9: "Light rain shower", 10: "Light rain shower", 11: "Drizzle", 12: "Light rain",
    13: "Heavy rain shower", 14: "Heavy rain shower", 15: "Heavy rain",
    16: "Sleet shower", 17: "Sleet shower", 18: "Sleet",
    19: "Hail shower", 20: "Hail shower", 21: "Hail",
    22: "Light snow shower", 23: "Light snow shower", 24: "Light snow",
    25: "Heavy snow shower", 26: "Heavy snow shower", 27: "Heavy snow",
    28: "Thunder shower", 29: "Thunder shower", 30: "Thunder",
}


class WeatherError(Exception):
    pass


def fetch(timestep, lat, lon, api_key):
    """timestep is 'hourly', 'three-hourly' or 'daily'."""
    query = urllib.parse.urlencode({
        "latitude": lat,
        "longitude": lon,
        "includeLocationName": "true",
        "excludeParameterMetadata": "true",
    })
    request = urllib.request.Request(
        f"{BASE_URL}/{timestep}?{query}",
        headers={"apikey": api_key, "accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.load(response)
        return data["features"][0]["properties"]
    except urllib.error.HTTPError as e:
        hints = {401: "check your API key",
                 403: "check you subscribed to the Site-Specific API",
                 429: "daily call limit reached"}
        raise WeatherError(f"Met Office returned {e.code}: {hints.get(e.code, e.reason)}")
    except urllib.error.URLError as e:
        raise WeatherError(f"Could not reach the Met Office: {e.reason}")
    except (KeyError, IndexError, ValueError):
        raise WeatherError("Unexpected response from the Met Office")


def parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def rounded(value):
    return None if value is None else round(value)


def describe(code):
    return WEATHER_CODES.get(code, "Unknown")


def mph(metres_per_second):
    return None if metres_per_second is None else round(metres_per_second * 2.23694)


def hour_entry(h):
    return {
        "time": h["time"],
        "temp_c": rounded(h.get("screenTemperature")),
        "feels_like_c": rounded(h.get("feelsLikeTemperature")),
        "summary": describe(h.get("significantWeatherCode")),
        "rain_chance_pct": h.get("probOfPrecipitation"),
        "wind_mph": mph(h.get("windSpeed10m")),
    }


def day_entry(d):
    return {
        "date": d["time"][:10],
        "high_c": rounded(d.get("dayMaxScreenTemperature")),
        "low_c": rounded(d.get("nightMinScreenTemperature")),  # the following night
        "summary": describe(d.get("daySignificantWeatherCode")),
        "rain_chance_pct": d.get("dayProbabilityOfPrecipitation"),
        "wind_mph": mph(d.get("midday10MWindSpeed")),
    }


def get_weather(lat, lon, api_key, now=None):
    now = now or datetime.now(timezone.utc)
    hourly = fetch("hourly", lat, lon, api_key)
    daily = fetch("daily", lat, lon, api_key)

    this_hour = now.replace(minute=0, second=0, microsecond=0)
    hours = [h for h in hourly["timeSeries"] if parse_time(h["time"]) >= this_hour]
    # The daily feed can start with yesterday, so drop past days.
    days = [d for d in daily["timeSeries"] if parse_time(d["time"]).date() >= now.date()]
    if not hours:
        raise WeatherError("No current forecast data returned")

    return {
        "location": hourly.get("location", {}).get("name", f"{lat}, {lon}"),
        "now": hour_entry(hours[0]),
        "next_hours": [hour_entry(h) for h in hours[1:13]],
        "days": [day_entry(d) for d in days],
    }


def print_report(w):
    n = w["now"]
    print(f"\n{w['location']}")
    print(f"Now: {n['temp_c']}°C (feels like {n['feels_like_c']}°C), {n['summary']}, "
          f"rain {n['rain_chance_pct']}%, wind {n['wind_mph']} mph\n")
    print("Next hours (UTC)")
    for h in w["next_hours"]:
        print(f"  {h['time'][11:16]}  {h['temp_c']}°C  {h['summary']}, rain {h['rain_chance_pct']}%")
    print("\nDaily")
    for d in w["days"]:
        print(f"  {d['date']}  {d['high_c']}° / {d['low_c']}°  {d['summary']}, rain {d['rain_chance_pct']}%")


def main():
    parser = argparse.ArgumentParser(description="Met Office forecast")
    parser.add_argument("latitude", nargs="?", type=float, default=51.5074)
    parser.add_argument("longitude", nargs="?", type=float, default=-0.1278)
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args()

    api_key = os.environ.get("MET_OFFICE_API_KEY")
    if not api_key:
        sys.exit("Set the MET_OFFICE_API_KEY environment variable first.")
    try:
        weather = get_weather(args.latitude, args.longitude, api_key)
    except WeatherError as e:
        sys.exit(str(e))

    if args.json:
        print(json.dumps(weather, indent=2))
    else:
        print_report(weather)


if __name__ == "__main__":
    main()
