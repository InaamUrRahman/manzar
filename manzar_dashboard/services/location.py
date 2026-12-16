"""City search through the Open-Meteo geocoding API."""
from __future__ import annotations

import urllib.parse

from ..util import ServiceError, http_json


def search_cities(query, count=8):
    query = (query or "").strip()
    if not query:
        raise ServiceError("Type a city name first")
    params = {"name": query, "count": count, "language": "en", "format": "json"}
    payload = http_json("https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode(params))
    results = []
    for item in (payload.get("results") or [])[:count]:
        try:
            results.append({
                "name": item["name"],
                "admin1": item.get("admin1") or "",
                "country": item.get("country") or "",
                "latitude": float(item["latitude"]),
                "longitude": float(item["longitude"]),
                "timezone": item.get("timezone") or "auto",
            })
        except (KeyError, TypeError, ValueError):
            continue
    return results


def describe_place(place):
    parts = [place.get("name") or ""]
    if place.get("admin1"):
        parts.append(place["admin1"])
    if place.get("country"):
        parts.append(place["country"])
    return ", ".join(part for part in parts if part)
