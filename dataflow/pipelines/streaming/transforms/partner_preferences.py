"""Explicit, reciprocal pilot constraints. No geocoding or model inference."""

from math import asin, ceil, cos, radians, sin, sqrt

# City centres only. Distances are great-circle kilometres rounded up.
CENTRES = {"uppsala": (59.8586, 17.6389), "stockholm": (59.3293, 18.0686)}


def distance_km(home, other):
    lat1, lon1 = map(radians, CENTRES[home])
    lat2, lon2 = map(radians, CENTRES[other])
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return ceil(12742 * asin(sqrt(a)))


def valid_preferences(profile):
    prefs = profile.get("preferences")
    if not isinstance(prefs, dict):
        return False
    ages, geo = prefs.get("ageRange"), prefs.get("geography")
    return (
        isinstance(ages, dict) and set(ages) == {"min", "max"}
        and type(ages["min"]) is int and type(ages["max"]) is int
        and 18 <= ages["min"] <= ages["max"] <= 119
        and isinstance(geo, dict) and set(geo) == {"home", "maxDistanceKm", "relocateTo", "acceptIncoming"}
        and isinstance(geo["home"], str) and geo["home"] in CENTRES
        and type(geo["maxDistanceKm"]) is int and 0 <= geo["maxDistanceKm"] <= 1000
        and type(geo["acceptIncoming"]) is bool
        and isinstance(geo["relocateTo"], list)
        and all(isinstance(city, str) and city in CENTRES and city != geo["home"]
                for city in geo["relocateTo"])
        and len(set(geo["relocateTo"])) == len(geo["relocateTo"])
    )


def _age_allowed(ages, other):
    lower, upper = other.get("age"), other.get("ageUpperBound")
    return (type(lower) is int and type(upper) is int
            and ages["min"] <= lower <= upper <= ages["max"])


def mutual_preferences(first, second):
    if not valid_preferences(first) or not valid_preferences(second):
        return False
    left, right = first["preferences"], second["preferences"]
    if not _age_allowed(left["ageRange"], second) or not _age_allowed(right["ageRange"], first):
        return False
    a, b = left["geography"], right["geography"]
    return (
        distance_km(a["home"], b["home"]) <= min(a["maxDistanceKm"], b["maxDistanceKm"])
        or (b["home"] in a["relocateTo"] and b["acceptIncoming"])
        or (a["home"] in b["relocateTo"] and a["acceptIncoming"])
    )
