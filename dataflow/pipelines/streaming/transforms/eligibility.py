"""Shared hard constraints applied before ranking and again before publication."""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from .partner_preferences import mutual_preferences

TRUE_VALUES = {"true", "1", "yes", "y", "active", "verified"}
FALSE_VALUES = {"false", "0", "no", "n", "inactive", "disabled", "deleted", "hidden", "archived"}
GENDER_ALIASES = {
    "m": "male",
    "man": "male",
    "men": "male",
    "male": "male",
    "f": "female",
    "woman": "female",
    "women": "female",
    "female": "female",
}


def _get_path(data: Mapping[str, Any] | None, path: str) -> Any:
    current: Any = data or {}
    for part in path.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]
    return current


def _first_value(data: Mapping[str, Any] | None, paths: Iterable[str]) -> Any:
    for path in paths:
        value = _get_path(data, path)
        if value is not None and value != "":
            return value
    return None


def _normalize_string(value: Any) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip().lower()
    return normalized or None


def _normalize_bool(value: Any, default: bool | None = None) -> bool | None:
    if isinstance(value, bool):
        return value
    normalized = _normalize_string(value)
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    return default


def _normalize_string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        raw_values = [part.strip() for part in value.replace(";", ",").split(",")]
    elif isinstance(value, Iterable) and not isinstance(value, (Mapping, bytes, bytearray)):
        raw_values = [str(part).strip() for part in value]
    else:
        raw_values = [str(value).strip()]
    return [item.lower() for item in raw_values if item]


def normalize_gender(value: Any) -> str | None:
    normalized = _normalize_string(value)
    if not normalized:
        return None
    return GENDER_ALIASES.get(normalized, normalized)


def profile_id(profile: Mapping[str, Any] | None) -> str | None:
    value = _first_value(profile, ("id", "userId", "uid", "user_id"))
    return str(value) if value is not None and value != "" else None


def profile_gender(profile: Mapping[str, Any] | None) -> str | None:
    return normalize_gender(_first_value(profile, (
        "gender",
        "sex",
        "profile.gender",
        "personalInfo.gender",
        "marriageProfile.gender",
        "demographics.gender",
    )))


def looking_for_genders(profile: Mapping[str, Any] | None) -> list[str]:
    value = _first_value(profile, (
        "lookingFor",
        "looking_for",
        "interestedIn",
        "interested_in",
        "seekingGender",
        "seeking_gender",
        "preferredGender",
        "preferred_gender",
        "preferences.gender",
        "preferences.genders",
        "preferences.lookingFor",
        "matchPreferences.gender",
        "matchPreferences.genders",
        "marriagePreferences.gender",
        "marriagePreferences.genders",
    ))
    return [gender for gender in (normalize_gender(item) for item in _normalize_string_list(value)) if gender]


def profile_country(profile: Mapping[str, Any] | None) -> str | None:
    return _normalize_string(_first_value(profile, (
        "country",
        "address.country",
        "personalInfo.address.country",
        "location.country",
        "profile.location.country",
    )))


def is_profile_active(profile: Mapping[str, Any] | None) -> bool:
    if not isinstance(profile, Mapping):
        return False
    flags = ("isDeleted", "isHidden", "isArchived", "deleted", "hidden", "archived")
    if _any_explicit_true(profile, (prefix + flag for prefix in ("", "userMetadata.") for flag in flags)):
        return False
    denied = {"deleted", "hidden", "archived", "suspended", "banned", "disabled"}
    statuses = ("status", "accountStatus", "profileStatus", "safety.moderationStatus")
    return not any(_normalize_string(_get_path(profile, key)) in denied for key in statuses)


def _any_explicit_false(profile: Mapping[str, Any] | None, paths: Iterable[str]) -> bool:
    return any(_normalize_bool(_get_path(profile, path), default=None) is False for path in paths)


def _any_explicit_true(profile: Mapping[str, Any] | None, paths: Iterable[str]) -> bool:
    return any(_normalize_bool(_get_path(profile, path), default=None) is True for path in paths)


def is_profile_matchable(profile: Mapping[str, Any] | None) -> bool:
    if not is_profile_active(profile):
        return False

    if _any_explicit_false(profile, (
        "isMatchable",
        "matchable",
        "discoverable",
        "isDiscoverable",
        "showInMatches",
        "privacy.discoverable",
        "privacy.isDiscoverable",
        "privacy.showInMatches",
        "matching.enabled",
        "matching.isEnabled",
        "matching.discoverable",
        "matching.isDiscoverable",
        "marriageProfile.discoverable",
    )):
        return False

    if _any_explicit_true(profile, (
        "matching.paused",
        "matchingPaused",
        "matchPaused",
        "privacy.matchingPaused",
        "privacy.discoveryPaused",
        "discoveryPaused",
    )):
        return False

    visibility = ("profileVisibility", "visibility", "privacy.profileVisibility", "privacy.visibility",
                  "disclosure.profileVisibility", "marriageProfile.visibility")
    denied = {"private", "hidden", "paused", "disabled", "unlisted", "invite_only", "wali_only"}
    return not any(_normalize_string(_get_path(profile, key)) in denied for key in visibility)


def verification_is_verified(document_data: Mapping[str, Any] | None) -> bool:
    if not isinstance(document_data, Mapping):
        return False
    status = _normalize_string(document_data.get("status"))
    return status == "verified"


def _blocked_ids(profile: Mapping[str, Any]) -> set[str] | None:
    # Firebase UIDs are case sensitive. Check all historical block locations.
    blocked = set()
    for path in ("pairExclusions", "blockedUserIds", "blocked_user_ids", "blockedUsers",
                 "privacy.blockedUserIds", "safety.blockedUserIds"):
        parent, _, field = path.rpartition(".")
        container = _get_path(profile, parent) if parent else profile
        if not isinstance(container, Mapping) or field not in container:
            continue
        values = container[field]
        if isinstance(values, str):
            values = [uid.strip() for uid in values.replace(";", ",").split(",") if uid.strip()]
        if not isinstance(values, list) or any(not isinstance(uid, str) or not 0 < len(uid) <= 128
                                               or uid.strip() != uid or "/" in uid or uid in (".", "..")
                                               for uid in values):
            return None
        blocked.update(values)
    return blocked


def _gender_allowed(requesting_profile: Mapping[str, Any], candidate_profile: Mapping[str, Any]) -> bool:
    requester_gender = profile_gender(requesting_profile)
    candidate_gender = profile_gender(candidate_profile)
    requester_looking_for = looking_for_genders(requesting_profile)
    candidate_looking_for = looking_for_genders(candidate_profile)

    if requester_looking_for and candidate_gender not in requester_looking_for:
        return False
    if candidate_looking_for and requester_gender not in candidate_looking_for:
        return False
    return True


def is_candidate_hard_eligible(
    triggering_profile: Mapping[str, Any] | None,
    candidate_profile: Mapping[str, Any] | None,
    candidate_identity_verification: Mapping[str, Any] | None,
    candidate_wali_verification: Mapping[str, Any] | None,
) -> bool:
    if not isinstance(triggering_profile, Mapping) or not isinstance(candidate_profile, Mapping):
        return False
    if not is_profile_matchable(triggering_profile) or not is_profile_matchable(candidate_profile):
        return False
    if not verification_is_verified(candidate_identity_verification):
        return False
    if not verification_is_verified(candidate_wali_verification):
        return False

    triggering_id = profile_id(triggering_profile)
    candidate_id = profile_id(candidate_profile)
    if not triggering_id or not candidate_id or triggering_id == candidate_id:
        return False
    own, other = _blocked_ids(triggering_profile), _blocked_ids(candidate_profile)
    if own is None or other is None or candidate_id in own or triggering_id in other:
        return False
    return (_gender_allowed(triggering_profile, candidate_profile)
            and mutual_preferences(triggering_profile, candidate_profile))


def build_match_metadata(profile: Mapping[str, Any] | None) -> dict[str, Any]:
    """Extract Pinecone-safe hard-filter metadata from a user profile."""
    metadata: dict[str, Any] = {
        "is_matchable": bool(is_profile_matchable(profile)),
    }
    gender = profile_gender(profile)
    if gender:
        metadata["gender"] = gender
    looking_for = looking_for_genders(profile)
    if looking_for:
        metadata["looking_for_genders"] = looking_for
    country = profile_country(profile)
    if country:
        metadata["country"] = country
    # Never send age evidence, city or relocation choices to the vector index.
    return metadata


def build_pinecone_hard_filter(triggering_metadata: Mapping[str, Any], target_facet: str) -> dict[str, Any]:
    """Build a Pinecone metadata filter for cheap hard eligibility pruning.

    Firestore filtering remains authoritative. Pinecone filtering only applies
    constraints that can be represented in vector metadata.
    """
    triggering_user_id = triggering_metadata.get("user_id")
    pinecone_filter: dict[str, Any] = {
        "user_id": {"$ne": str(triggering_user_id)},
        "facet": target_facet,
        "is_matchable": True,
    }

    looking_for = _normalize_string_list(triggering_metadata.get("looking_for_genders"))
    if looking_for:
        pinecone_filter["gender"] = {"$in": looking_for}

    triggering_gender = normalize_gender(triggering_metadata.get("gender"))
    if triggering_gender:
        pinecone_filter["looking_for_genders"] = {"$in": [triggering_gender]}

    return pinecone_filter
