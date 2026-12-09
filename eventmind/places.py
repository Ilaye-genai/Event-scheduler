"""Venue scouting from OpenStreetMap data. No API keys required.

Geocoding: Nominatim (fallback Photon). Venues: Overpass API (with a mirror).
Please keep usage light: results are cached and requests carry a User-Agent.
"""
from __future__ import annotations

import math
import time
from typing import Any

import httpx

UA = "EventMind/1.0 (hackathon event planner; https://github.com/Ilaye-genai/Event-scheduler)"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
PHOTON = "https://photon.komoot.io/api/"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
SOURCE = "OpenStreetMap contributors"
CACHE_SECONDS = 3600
_cache: dict[str, tuple[float, dict[str, Any]]] = {}

# (OSM key, OSM value, label, group)
KIND_TAGS = [
    ("amenity", "events_venue", "Event venue", "venue"),
    ("amenity", "community_centre", "Community centre", "venue"),
    ("amenity", "conference_centre", "Conference centre", "venue"),
    ("amenity", "arts_centre", "Arts centre", "venue"),
    ("amenity", "theatre", "Theatre", "venue"),
    ("tourism", "hotel", "Hotel", "venue"),
    ("leisure", "resort", "Resort", "venue"),
    ("amenity", "restaurant", "Restaurant", "dining"),
    ("amenity", "cafe", "Cafe", "dining"),
    ("amenity", "bar", "Bar", "dining"),
    ("amenity", "pub", "Pub", "dining"),
    ("amenity", "nightclub", "Nightclub", "dining"),
    ("leisure", "park", "Park", "outdoor"),
    ("leisure", "garden", "Garden", "outdoor"),
    ("tourism", "attraction", "Attraction", "outdoor"),
    ("leisure", "sports_centre", "Sports centre", "outdoor"),
]
QUOTA = [6, 4, 3]


def groups_for(event_type: str) -> list[str]:
    t = (event_type or "").lower()
    if any(w in t for w in ("conference", "workshop", "seminar", "meetup", "networking", "training",
                            "summit", "expo", "launch", "corporate", "hackathon", "retreat")):
        return ["venue", "dining"]
    if any(w in t for w in ("picnic", "outdoor", "festival", "hike", "camp", "sport", "market", "fair")):
        return ["outdoor", "venue", "dining"]
    if any(w in t for w in ("dinner", "lunch", "brunch", "reception", "cocktail", "tasting")):
        return ["dining", "venue"]
    return ["venue", "dining", "outdoor"]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


async def _get_json(client: httpx.AsyncClient, url: str, **kwargs: Any) -> Any:
    resp = await client.get(url, **kwargs)
    resp.raise_for_status()
    return resp.json()


async def geocode(client: httpx.AsyncClient, query: str) -> dict[str, Any] | None:
    try:
        res = await _get_json(client, NOMINATIM, params={"q": query, "format": "jsonv2", "limit": 1})
        if res:
            return {"lat": float(res[0]["lat"]), "lon": float(res[0]["lon"]),
                    "label": res[0].get("display_name") or query}
    except Exception:
        pass
    try:
        res = await _get_json(client, PHOTON, params={"q": query, "limit": 1})
        feats = res.get("features") or []
        if feats:
            lon, lat = feats[0]["geometry"]["coordinates"]
            p = feats[0].get("properties", {})
            label = ", ".join(x for x in (p.get("name"), p.get("city"), p.get("state"), p.get("country")) if x)
            return {"lat": float(lat), "lon": float(lon), "label": label or query}
    except Exception:
        pass
    return None


def build_query(lat: float, lon: float, radius: int, groups: list[str]) -> str:
    by_key: dict[str, list[str]] = {}
    for key, value, _label, group in KIND_TAGS:
        if group in groups:
            by_key.setdefault(key, []).append(value)
    parts = "".join(
        f'nwr(around:{radius},{lat},{lon})["{k}"~"^({"|".join(vs)})$"]["name"];' for k, vs in by_key.items()
    )
    return f"[out:json][timeout:15];({parts});out center 150;"


async def overpass(client: httpx.AsyncClient, query: str) -> list[dict[str, Any]]:
    last: Exception | None = None
    for url in OVERPASS:
        try:
            resp = await client.post(url, data={"data": query})
            resp.raise_for_status()
            return resp.json().get("elements", [])
        except Exception as exc:
            last = exc
    if last is not None:
        raise last
    return []


def parse_venues(elements: list[dict[str, Any]], lat: float, lon: float, groups: list[str]) -> list[dict[str, Any]]:
    lookup = {(k, v): (label, group) for k, v, label, group in KIND_TAGS}
    seen: set[str] = set()
    by_group: dict[str, list[dict[str, Any]]] = {g: [] for g in groups}
    for el in elements:
        tags = el.get("tags") or {}
        name = (tags.get("name") or "").strip()
        plat = el.get("lat", (el.get("center") or {}).get("lat"))
        plon = el.get("lon", (el.get("center") or {}).get("lon"))
        if not name or plat is None or plon is None:
            continue
        kind = None
        for (k, v), (label, group) in lookup.items():
            if tags.get(k) == v and group in by_group:
                kind = (label, group)
                break
        if not kind:
            continue
        key = f"{name.lower()}|{kind[0]}"
        if key in seen:
            continue
        seen.add(key)
        street = f"{tags.get('addr:housenumber', '')} {tags.get('addr:street', '')}".strip()
        area = tags.get("addr:suburb") or tags.get("addr:city") or ""
        site = tags.get("website") or tags.get("contact:website") or ""
        by_group[kind[1]].append({
            "id": f"{el.get('type', 'n')}{el.get('id', '')}",
            "name": name[:90], "kind": kind[0], "group": kind[1],
            "lat": round(float(plat), 6), "lon": round(float(plon), 6),
            "distance_km": round(haversine_km(lat, lon, float(plat), float(plon)), 1),
            "address": ", ".join(x for x in (street, area) if x)[:120],
            "website": site if site.startswith(("http://", "https://")) else "",
        })
    out: list[dict[str, Any]] = []
    for i, group in enumerate(groups):
        items = sorted(by_group[group], key=lambda v: v["distance_km"])
        out.extend(items[:QUOTA[i] if i < len(QUOTA) else 3])
    return sorted(out, key=lambda v: v["distance_km"])[:12]


async def scout(location: str, event_type: str = "", radius: int = 3000) -> dict[str, Any]:
    location = (location or "").strip()
    if not location:
        return {"ok": False, "query": location, "message": "Enter a city or location to find nearby venues."}
    cache_key = f"{location.lower()}|{(event_type or '').lower()}|{radius}"
    hit = _cache.get(cache_key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    headers = {"User-Agent": UA, "Accept": "application/json"}
    async with httpx.AsyncClient(timeout=12, headers=headers, follow_redirects=True) as client:
        geo = await geocode(client, location)
        if not geo:
            return {"ok": False, "query": location,
                    "message": "We couldn't find that place on the map. Try adding the city and country."}
        groups = groups_for(event_type)
        venues: list[dict[str, Any]] = []
        used, message = radius, ""
        try:
            for current_radius in (radius, 9000):
                used = current_radius
                venues = parse_venues(
                    await overpass(client, build_query(geo["lat"], geo["lon"], current_radius, groups)),
                    geo["lat"], geo["lon"], groups,
                )
                if len(venues) >= 6:
                    break
        except Exception:
            message = "Venue data is temporarily unavailable. The map still shows your location."
    if not venues and not message:
        message = "No named venues found nearby in OpenStreetMap. Try a larger town or a nearby landmark."
    result = {"ok": True, "query": location, "center": geo, "radius_m": used, "venues": venues,
              "source": SOURCE, "message": message}
    if venues:
        _cache[cache_key] = (time.time(), result)
    return result
