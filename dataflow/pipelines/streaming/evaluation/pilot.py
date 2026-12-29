"""Aggregate a single synthetic pilot snapshot without joining acquisition records."""
from dataclasses import dataclass
from itertools import combinations
from statistics import median

from ..transforms.eligibility import is_profile_matchable
from ..transforms.live_vector_registry import MAX_ACTIVE_USERS
from ..transforms.network_source import eligible_pair, network_opted_in


@dataclass(frozen=True)
class Journey:
    user: str
    enrolled_ms: int
    interview: str
    first_proposal_ms: int | None = None


@dataclass(frozen=True)
class Proposal:
    members: tuple[str, str]
    accepted: tuple[str, ...] = ()
    approved: tuple[str, ...] = ()
    introduced: bool = False


def _enrolled(source):
    profile = source["profile"]
    return (source["identity"].get("status") == "verified" and network_opted_in(profile)
            and profile.get("userId") == source["user"] and is_profile_matchable(profile))


def _ratio(total, count):
    return total / count if count else None


def _votes(votes, roles):
    if type(votes) is not tuple or len(set(votes)) != len(votes) or not set(votes).issubset(roles):
        raise ValueError("Invalid decision roles")
    return len(votes)


def pilot_summary(sources, journeys, proposals, *, registry_count):
    """Provide complete current sources and registry count, including inactive vector records."""
    if type(registry_count) is not int or registry_count < 0:
        raise ValueError("Invalid registry count")
    if registry_count > MAX_ACTIVE_USERS:
        raise RuntimeError("Adaptive pilot active-user limit exceeded")
    all_members = {row["user"]: row for row in sources}
    if len(all_members) != len(sources):
        raise ValueError("Duplicate source")
    cohort = {uid: row for uid, row in all_members.items() if _enrolled(row)}
    count = len(cohort)
    if count > MAX_ACTIVE_USERS:
        raise RuntimeError("Adaptive pilot cohort limit exceeded")
    pairs = set()
    covered = set()
    for a, b in combinations(sorted(cohort), 2):
        if eligible_pair(cohort[a], cohort[b]) and eligible_pair(cohort[b], cohort[a]):
            pairs.add((a, b))
            covered.update((a, b))

    lookup = {row.user: row for row in journeys}
    if set(lookup) != set(cohort) or len(lookup) != len(journeys):
        raise ValueError("Expected one journey per active participant")
    elapsed = []
    started = completed = stopped = 0
    for row in journeys:
        if type(row.enrolled_ms) is not int or row.enrolled_ms < 0:
            raise ValueError("Invalid enrollment time")
        if row.interview not in {"unstarted", "started", "completed", "stopped"}:
            raise ValueError("Invalid interview state")
        started += row.interview != "unstarted"
        completed += row.interview == "completed"
        stopped += row.interview == "stopped"
        if row.first_proposal_ms is not None:
            if type(row.first_proposal_ms) is not int or row.first_proposal_ms < row.enrolled_ms:
                raise ValueError("Invalid proposal time")
            elapsed.append(row.first_proposal_ms - row.enrolled_ms)

    proposed = set()
    mutual = approvals = introduced = both = 0
    for item in proposals:
        key = tuple(sorted(item.members))
        if key not in pairs or key in proposed or type(item.introduced) is not bool:
            raise ValueError("Duplicate or ineligible proposal")
        proposed.add(key)
        accepted = _votes(item.accepted, key)
        votes = _votes(item.approved, {cohort[uid]["wali"]["waliId"] for uid in key})
        if (votes and accepted != 2) or (item.introduced and votes != 2):
            raise ValueError("Missing prerequisite")
        mutual += accepted == 2
        approvals += votes
        both += votes == 2
        introduced += item.introduced

    return {
        "registry_records": registry_count, "registry_limit": MAX_ACTIVE_USERS,
        "active_participants": count, "covered_participants": len(covered),
        "mutual_eligibility_coverage": _ratio(len(covered), count), "eligible_pairs": len(pairs),
        "interviews_started": started, "completed": completed, "explicitly_stopped": stopped,
        "completion_per_start": _ratio(completed, started), "dropoff_per_start": _ratio(stopped, started),
        "median_time_to_first_proposal_ms": median(elapsed) if elapsed else None,
        "without_first_proposal": count - len(elapsed), "current_proposed_pairs": len(proposed),
        "mutual_acceptances": mutual, "acceptance_per_pair": _ratio(mutual, len(proposed)),
        "wali_approvals": approvals, "approved_pairs": both, "introductions": introduced,
    }
