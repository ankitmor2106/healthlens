"""Healthcare facility discovery via Google Places API (New), server-side only.

Only a coarse location (rounded coordinates, or the city / PIN code the user typed) and a
facility type are sent to Google — never report contents. Locations are not stored.
Ranking prioritises care capability and accessibility; public ratings are secondary and
availability of doctors or beds is never claimed.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.errors import AppError, ConfigurationMissing, ServiceUnavailable

PLACES_NEARBY = "https://places.googleapis.com/v1/places:searchNearby"
PLACES_TEXT = "https://places.googleapis.com/v1/places:searchText"
ROUTE_MATRIX = "https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix"
FIELD_MASK = ",".join(
    [
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.location",
        "places.types",
        "places.primaryType",
        "places.nationalPhoneNumber",
        "places.internationalPhoneNumber",
        "places.regularOpeningHours.weekdayDescriptions",
        "places.currentOpeningHours.openNow",
        "places.businessStatus",
        "places.rating",
        "places.userRatingCount",
        "places.googleMapsUri",
    ]
)
EMERGENCY_HINT = re.compile(
    r"\b(emergency|trauma|casualty|24\s*x\s*7|24/7|multi[- ]?speciality|multispecialty|medical college|aiims|district hospital|general hospital)\b",
    re.I,
)


@dataclass(slots=True)
class SearchRequest:
    care_type: str  # emergency | urgent_care | routine
    latitude: float | None = None
    longitude: float | None = None
    query_text: str | None = None  # city or PIN code typed by the user


def _haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371.0
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _types(care_type: str) -> list[str]:
    return ["hospital"] if care_type == "emergency" else ["hospital", "doctor"]


def _directions(place: dict[str, Any]) -> str:
    loc = place.get("location", {})
    return (
        "https://www.google.com/maps/dir/?api=1&destination="
        f"{loc.get('latitude')},{loc.get('longitude')}&destination_place_id={place.get('id', '')}"
    )


def _rank_key(f: dict[str, Any], care_type: str) -> tuple[Any, ...]:
    capability = 0 if f["category"] == "hospital" else 1
    if care_type == "emergency" and f["emergency_hint"]:
        capability -= 0.5
    operational = 0 if f["operational_status"] == "OPERATIONAL" else 1
    open_rank = {True: 0, None: 1, False: 2}[f["open_now"]]
    distance = f["distance_km"] if f["distance_km"] is not None else 9999
    rating = -(f["rating"] or 0)
    return (operational, capability, open_rank, round(distance, 1), rating)


def search_facilities(req: SearchRequest) -> dict[str, Any]:
    settings = get_settings()
    if not settings.google_maps_api_key:
        raise ConfigurationMissing(
            "Facility search is not configured on this server (GOOGLE_MAPS_API_KEY).", code="facility_search_not_configured"
        )
    key = settings.google_maps_api_key.get_secret_value()
    headers = {"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELD_MASK, "Content-Type": "application/json"}
    origin: tuple[float, float] | None = None
    if req.latitude is not None and req.longitude is not None:
        # Coarsen to ~100 m before sending to the provider.
        origin = (round(req.latitude, 3), round(req.longitude, 3))
        body: dict[str, Any] = {
            "includedTypes": _types(req.care_type),
            "maxResultCount": 20,
            "rankPreference": "DISTANCE",
            "locationRestriction": {
                "circle": {"center": {"latitude": origin[0], "longitude": origin[1]}, "radius": float(settings.places_search_radius_m)}
            },
            "languageCode": "en",
            "regionCode": "IN",
        }
        url = PLACES_NEARBY
    elif req.query_text:
        text = re.sub(r"[^\w\s,\-]", " ", req.query_text)[:80].strip()
        if not text:
            raise AppError("Please enter a city or PIN code.", code="location_required", status_code=422)
        noun = "hospital" if req.care_type == "emergency" else "hospital or clinic"
        body = {
            "textQuery": f"{noun} near {text}, India",
            "includedType": "hospital" if req.care_type == "emergency" else None,
            "maxResultCount": 20,
            "languageCode": "en",
            "regionCode": "IN",
        }
        body = {k: v for k, v in body.items() if v is not None}
        url = PLACES_TEXT
    else:
        raise AppError("A location (current position, city or PIN code) is required.", code="location_required", status_code=422)
    try:
        resp = httpx.post(url, json=body, headers=headers, timeout=12.0)
    except httpx.HTTPError as exc:
        raise ServiceUnavailable("The maps service could not be reached.", code="maps_unavailable") from exc
    if resp.status_code in (401, 403):
        raise ServiceUnavailable("The maps service rejected the request (check API key restrictions).", code="maps_auth_failed")
    if resp.status_code == 429:
        raise ServiceUnavailable("The maps service is busy. Please try again shortly.", code="maps_rate_limited")
    if resp.status_code != 200:
        raise ServiceUnavailable("The maps service returned an error.", code="maps_error")
    places = resp.json().get("places", []) or []
    facilities = []
    for p in places:
        loc = p.get("location") or {}
        coords = (loc.get("latitude"), loc.get("longitude"))
        distance = round(_haversine_km(origin, coords), 2) if origin and None not in coords else None  # type: ignore[arg-type]
        name = (p.get("displayName") or {}).get("text", "Unnamed facility")
        types = p.get("types") or []
        category = (
            "hospital"
            if "hospital" in types or p.get("primaryType") == "hospital"
            else "doctor"
            if "doctor" in types
            else (p.get("primaryType") or "health")
        )
        facilities.append(
            {
                "id": p.get("id"),
                "name": name,
                "category": category,
                "address": p.get("formattedAddress"),
                "distance_km": distance,
                "travel_time_minutes": None,
                "phone": p.get("nationalPhoneNumber") or p.get("internationalPhoneNumber"),
                "opening_hours": (p.get("regularOpeningHours") or {}).get("weekdayDescriptions"),
                "open_now": (p.get("currentOpeningHours") or {}).get("openNow"),
                "operational_status": p.get("businessStatus"),
                "emergency_hint": bool(EMERGENCY_HINT.search(name)),
                "emergency_department": "unverified",
                "rating": p.get("rating"),
                "rating_count": p.get("userRatingCount"),
                "maps_url": p.get("googleMapsUri"),
                "directions_url": _directions(p),
            }
        )
    facilities.sort(key=lambda f: _rank_key(f, req.care_type))
    facilities = facilities[:12]
    if origin and facilities:
        _add_travel_times(origin, facilities, key)
    return {
        "care_type": req.care_type,
        "facilities": facilities,
        "searched_by": "device_location" if origin else "manual_location",
        "limitations": [
            "Emergency department availability, doctor availability and bed availability are not verified. Call ahead if possible.",
            "Ratings come from public reviews and do not indicate quality of medical care.",
            "Opening hours are as published by the facility and may be out of date.",
        ],
        "emergency_number": settings.emergency_number,
        "provider": "Google Places API",
    }


def _add_travel_times(origin: tuple[float, float], facilities: list[dict[str, Any]], key: str) -> None:
    body = {
        "origins": [{"waypoint": {"location": {"latLng": {"latitude": origin[0], "longitude": origin[1]}}}}],
        "destinations": [{"waypoint": {"placeId": f["id"]}} for f in facilities if f.get("id")],
        "travelMode": "DRIVE",
    }
    try:
        resp = httpx.post(
            ROUTE_MATRIX,
            json=body,
            timeout=10.0,
            headers={
                "X-Goog-Api-Key": key,
                "X-Goog-FieldMask": "originIndex,destinationIndex,duration,distanceMeters,condition",
                "Content-Type": "application/json",
            },
        )
        if resp.status_code != 200:
            return
        rows = resp.json()
    except (httpx.HTTPError, ValueError):
        return  # travel times are optional; distances remain available
    for row in rows if isinstance(rows, list) else []:
        idx = row.get("destinationIndex")
        if row.get("condition") == "ROUTE_EXISTS" and idx is not None and idx < len(facilities):
            dur = str(row.get("duration", "")).rstrip("s")
            if dur.isdigit():
                facilities[idx]["travel_time_minutes"] = round(int(dur) / 60)
