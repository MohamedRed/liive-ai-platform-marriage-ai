"""Read only current, confirmed evidence for interview follow-up selection."""
from datetime import datetime, timezone

from google.cloud import firestore

from ..transforms.network_source import current_member, eligible_pair, network_member


def get_user_profile_and_answers(db, user_id, profiles_collection):
    source = current_member(db, user_id)
    if not source["eligible"]:
        return None, {}
    return source["profile"], source["questions"]


def context_for_matches(db, user_id, matches):
    """Recheck the owner and peers in one snapshot before composing the prompt."""
    @firestore.transactional
    def read(tx):
        owner = network_member(db, user_id, tx)
        if not owner["eligible"] or not owner["questions"]:
            return {}, {}, []
        peers, selected = {}, []
        for match in matches:
            uid = match.get("id") if isinstance(match, dict) else None
            if not isinstance(uid, str) or not uid.strip() or "/" in uid or uid in peers or uid == user_id:
                continue
            candidate = network_member(db, uid, tx)
            if not eligible_pair(owner, candidate) or not candidate["questions"]:
                continue
            peers[uid] = _prompt_answers(candidate)
            selected.append({"id": uid})
        return _prompt_answers(owner), peers, selected

    return read(db.transaction(read_only=True))


def _prompt_answers(member):
    return {key: {"question": row["question"], "answer": row["answer"]}
            for key, row in member["questions"].items()}


def get_qas_by_tag(db, qa_collection_name, user_id, tag, logger_instance=None):
    source = current_member(db, user_id)
    if not source["eligible"]:
        return []
    rows = [dict(row, qa_id=key) for key, row in source["questions"].items()
            if row.get("clarificationTag") == tag]
    rows.sort(key=lambda row: row.get("createdAt", datetime.min.replace(tzinfo=timezone.utc)))
    return rows
