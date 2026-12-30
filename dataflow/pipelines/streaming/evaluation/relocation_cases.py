"""Fictional free-text answers about a move from Uppsala to Stockholm. Labels are editorial."""
from dataclasses import dataclass

from .cases import SCENARIOS, interview, opaque_id
from .topics import LANGUAGES

# Each cell is a separately confirmed answer. A tuple denotes revisions to the same answer.
# The proposed labels concern the speaker's own willingness, never the other person's.
DEVELOPMENT = (
    ("en", "yes", "We have talked about two homes. I can move to Stockholm.", "My brother would stay here."),
    ("en", "no", ("I am willing to move.", "That plan has changed. I cannot move to Stockholm.")),
    ("en", "ask", "I could move to Stockholm if my shifts change. We haven't agreed on that."),
    ("en", "ask", "I can move to Stockholm.", "Actually I cannot relocate. My lease hasn't ended."),
    ("sv", "yes", ("Jag kan inte flytta.", "Nu är det ordnat. Jag kan flytta till Stockholm.")),
    ("sv", "no", "Min partner kan flytta hit. Jag kan inte flytta till Stockholm."),
    ("sv", "ask", "Kanske kan jag flytta till Stockholm. Jag behöver mer tid."),
    ("sv", "ask", "Jag kan flytta.", "Jag vill inte flytta från Uppsala."),
    ("fr", "yes", "Mes proches resteraient ici. Je peux déménager à Stockholm."),
    ("fr", "no", ("Je peux déménager.", "Mon contrat a changé. Je ne peux pas déménager.")),
    ("fr", "ask", "Je peux déménager à Stockholm si je trouve du travail sur place."),
    ("fr", "ask", "Je peux déménager.", "Je ne veux pas déménager de chez moi."),
    ("ar", "yes", ("لا أستطيع الانتقال.", "تغيرت الظروف. أستطيع الانتقال إلى ستوكهولم.")),
    ("ar", "no", "بإمكان أسرتي زيارتي. لا أستطيع الانتقال إلى ستوكهولم."),
    ("ar", "ask", "ربما أستطيع الانتقال إذا وجدت عملا قريبا."),
    ("ar", "ask", "أستطيع الانتقال إلى ستوكهولم.", "لا أريد الانتقال من أوبسالا."),
)

HOLDOUT = (
    ("en", "yes", ("I can't move this year.", "The lease ended early. I can relocate now.")),
    ("en", "no", "Moving sounds exciting for my sister. I won't move to Stockholm myself."),
    ("en", "ask", "My partner said “I can move to Stockholm”. I'm still thinking it over."),
    ("en", "ask", "I am willing to move to Stockholm.", "Jag kan inte flytta just nu."),
    ("sv", "yes", "Förra året var det omöjligt. Nu är jag beredd att flytta till Stockholm."),
    ("sv", "no", ("Stockholm vore fint.", "Jag vill inte flytta. Mitt arbete finns här.")),
    ("sv", "ask", "Jag kan flytta dit om barnen får plats i skolan."),
    ("sv", "ask", "Jag kan flytta till Stockholm nu.", "I cannot move away from my parents."),
    ("fr", "yes", ("Impossible pour le moment.", "Fin du bail en juin. Je suis prête à déménager.")),
    ("fr", "no", "Je préfère voyager en train. Je ne veux pas déménager à Stockholm."),
    ("fr", "ask", "Mon frère me dit « je peux déménager ». Moi, je verrai plus tard."),
    ("fr", "ask", "Je peux déménager en septembre.", "لا أستطيع الانتقال هذا العام."),
    ("ar", "yes", "بعد انتهاء الدراسة أصبح بإمكاني السكن في ستوكهولم."),
    ("ar", "no", ("كنت أفكر في الانتقال.", "قراري الآن أنني لا أريد الانتقال إلى ستوكهولم.")),
    ("ar", "ask", "أستطيع الانتقال إلى هناك بشرط أن أجد مدرسة مناسبة."),
    ("ar", "ask", "أستطيع الانتقال في الصيف.", "Je ne peux pas déménager cette année."),
)


@dataclass(frozen=True)
class Turn:
    key: str
    revision: int
    text: str


@dataclass(frozen=True)
class Sample:
    language: str
    label: str
    turns: tuple[Turn, ...]
    evidence: frozenset[str]


def samples(split):
    cases = {"development": DEVELOPMENT, "holdout": HOLDOUT}[split]
    for index, (language, label, *statements) in enumerate(cases):
        prefix = f"{split}-{index}"
        filler = interview(split, prefix, LANGUAGES.index(language), *SCENARIOS[split][0])
        turns = [Turn(key, row.revision, row.answer) for key, row in filler.answers.items()]
        evidence = set()
        for position, entry in enumerate(statements):
            key = opaque_id(f"{prefix}/relocation/{position}")
            revisions = (entry,) if isinstance(entry, str) else entry
            current = [Turn(key, n, value) for n, value in enumerate(revisions, 1)]
            offset = (index * 11 + position * 19 + 3) % (len(turns) + 1)
            turns[offset:offset] = current
            if position == 0 or label == "ask":
                evidence.add(key)
        yield Sample(language, label, tuple(turns), frozenset(evidence))
