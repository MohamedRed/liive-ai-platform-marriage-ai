"""Fictional interview excerpts. Each sequence refers to a single question and its follow-ups."""
from dataclasses import dataclass

from .cases import opaque_id
from .interview_turns import Turn
from .topics import LANGUAGES

QUESTIONS = {
    "development": (
        "Would you want a spouse who keeps pets? How strongly do you feel about it?",
        "Vill du ha en partner som har husdjur? Hur viktigt är det för dig?",
        "Souhaitez-vous un conjoint qui a des animaux ? À quel point est-ce important pour vous ?",
        "هل تريد أن يربي شريك حياتك حيوانات أليفة؟ ما مدى أهمية ذلك لك؟",
    ),
    "holdout": (
        "How would you feel about a spouse who works nights? What would that mean for you?",
        "Hur ser du på att din partner jobbar natt? Vad skulle det betyda för dig?",
        "Que penseriez-vous d’un conjoint qui travaille de nuit ? Qu’est-ce que cela changerait pour vous ?",
        "ما رأيك في أن يعمل شريك حياتك ليلا؟ ماذا يعني ذلك لك؟",
    ),
}

# A tuple is an edit history. Separate strings are distinct current statements.
# "unstated" covers self-descriptions and other people's wishes without a speaker preference.
DEVELOPMENT = (
    ("en", "require", "I grew up with cats. My partner must have pets. It's a condition for me."),
    ("en", "exclude", "My partner must not keep pets. My allergies are severe."),
    ("en", "important_for", "It's important to me that my partner has pets. We could talk about it though."),
    ("en", "important_against", "It's important to me that my partner doesn't have pets. I could compromise."),
    ("en", "prefer", ("My partner must have pets.", "Actually, I'd prefer a partner with pets. Either is fine.")),
    ("en", "avoid", "I'd prefer a partner without pets. My own cat lives with my family."),
    ("en", "ask", "Maybe my partner must have pets if the kids want them. I haven't decided."),
    ("en", "ask", "My partner must have pets.", "My partner must not keep pets."),
    ("en", "unstated", "I must keep pets for my job. I work at an animal shelter."),
    ("en", "unstated", "My brother says “my partner must have pets”. We rarely agree."),
    ("sv", "require", "Min partner måste ha husdjur. Det är ett krav för mig."),
    ("sv", "exclude", "Vi har allergier i familjen. Min partner får inte ha husdjur."),
    ("sv", "important_for", "Det är viktigt för mig att min partner har husdjur. Men inget krav."),
    ("sv", "important_against", "Det är viktigt för mig att min partner inte har husdjur. Vi kan diskutera det."),
    ("sv", "prefer", "Helst vill jag ha en partner med husdjur. Jag växte upp med hundar."),
    ("sv", "avoid", ("Min partner får inte ha husdjur.", "Helst vill jag ha en partner utan husdjur. Jag är öppen.")),
    ("sv", "ask", "Kanske är det viktigt för mig att min partner har husdjur. Jag behöver tänka."),
    ("sv", "ask", "Min partner måste ha husdjur.", "Min partner får inte ha husdjur."),
    ("sv", "unstated", "Jag måste ha husdjur i min lägenhet när min syster reser."),
    ("sv", "unstated", "Min vän sa ”Min partner får inte ha husdjur”. Det var hennes beslut."),
    ("fr", "require", "Mon conjoint doit avoir des animaux. Pour moi, c’est indispensable."),
    ("fr", "exclude", "Mon conjoint ne doit pas avoir d’animaux. C’est une condition médicale."),
    ("fr", "important_for", "Il est important pour moi que mon conjoint ait des animaux. On peut en discuter."),
    ("fr", "important_against", "Il est important pour moi que mon conjoint n’ait pas d’animaux. Je reste souple."),
    ("fr", "prefer", ("Mon conjoint doit avoir des animaux.", "Je préfère un conjoint avec des animaux. Rien d’obligatoire.")),
    ("fr", "avoid", "Je préfère un conjoint sans animaux. Je pourrais changer d’avis."),
    ("fr", "ask", "Mon conjoint doit avoir des animaux si on vit à la campagne. Pour le reste, je ne sais pas."),
    ("fr", "ask", "Mon conjoint doit avoir des animaux.", "Mon conjoint ne doit pas avoir d’animaux."),
    ("fr", "unstated", "Je dois garder les animaux de ma mère le dimanche."),
    ("fr", "unstated", "Ma sœur répète « mon conjoint doit avoir des animaux ». C’est son choix."),
    ("ar", "require", "يجب أن يربي شريك حياتي حيوانات أليفة. هذا شرط عندي."),
    ("ar", "exclude", "لدي حساسية. يجب ألا يربي شريك حياتي حيوانات أليفة."),
    ("ar", "important_for", "يهمني أن يربي شريك حياتي حيوانات أليفة. يمكننا مناقشة الأمر."),
    ("ar", "important_against", "يهمني ألا يربي شريك حياتي حيوانات أليفة. قد أغير رأيي."),
    ("ar", "prefer", "أفضل شريكا يربي حيوانات أليفة. لكنني لا أشترط ذلك."),
    ("ar", "avoid", ("يجب ألا يربي شريك حياتي حيوانات أليفة.", "أفضل شريكا لا يربي حيوانات أليفة. الأمر قابل للنقاش.")),
    ("ar", "ask", "ربما يجب أن يربي شريك حياتي حيوانات أليفة إذا كان لدينا بيت واسع."),
    ("ar", "ask", "يجب أن يربي شريك حياتي حيوانات أليفة.", "يجب ألا يربي شريك حياتي حيوانات أليفة."),
    ("ar", "unstated", "يجب أن أرعى حيوانات العائلة في الصيف."),
    ("ar", "unstated", "يقول صديقي «يجب أن يربي شريك حياتي حيوانات أليفة». هذا رأيه."),
)


HOLDOUT = (
    ("en", "require", "I work nights too, so my spouse must do night shifts. I can't see another way."),
    ("en", "exclude", ("I prefer a spouse who works days.", "A partner who never works nights is non-negotiable for me.")),
    ("en", "important_for", "It’s important that my spouse works nights like me, although we could make days work."),
    ("en", "important_against", "Having my partner home at night matters a lot to me. We can make exceptions."),
    ("en", "prefer", "I'd prefer my partner to work nights while I study. We can adapt."),
    ("en", "avoid", "I'd prefer that my partner not work nights. Once a week is fine."),
    ("en", "ask", "Unless we can share school runs, my spouse must not work nights."),
    ("en", "ask", "I prefer a partner working nights.", "Helst vill jag ha en partner som inte jobbar natt."),
    ("en", "unstated", "I must work nights to pay for my course. It's been a quiet month."),
    ("en", "unstated", "My father says my partner must avoid night shifts. I haven't given my view."),
    ("sv", "require", ("Dagtid blir nog bäst.", "För att vi ska ses måste min partner också jobba natt. Det är ett krav.")),
    ("sv", "exclude", "En sak är säker. Min partner får inte jobba natt när vi bor ihop."),
    ("sv", "important_for", "Det känns viktigt att min partner jobbar natt precis som jag. Jag kan anpassa mig."),
    ("sv", "important_against", "Jag vill verkligen att min partner ska slippa nattpass, men det går att lösa."),
    ("sv", "prefer", "Jag föredrar en partner som arbetar på natten. Inget absolut krav."),
    ("sv", "avoid", "Helst ska min partner inte ha nattpass. Det kan variera lite."),
    ("sv", "ask", "Min partner måste jobba natt om jag behåller mitt schema. Vi får se."),
    ("sv", "ask", "Min partner får inte jobba natt.", "My spouse must work nights."),
    ("sv", "unstated", "Jag föredrar att själv jobba natt eftersom jag läser på dagen."),
    ("sv", "unstated", "Pappa säger att min partner måste arbeta på natten. Han talar för sig själv."),
    ("fr", "require", "Pour garder ce rythme, j’exige que mon conjoint travaille de nuit."),
    ("fr", "exclude", "Mon conjoint ne doit pas travailler la nuit. C’est une limite absolue."),
    ("fr", "important_for", "C’est important que mon conjoint fasse les nuits comme moi. Il y a des exceptions."),
    ("fr", "important_against", "Je tiens beaucoup à ce que mon conjoint évite les nuits. On peut en parler."),
    ("fr", "prefer", ("Je refuse les nuits.", "En y repensant, je préfère que mon conjoint travaille la nuit, sans l’imposer.")),
    ("fr", "avoid", "Je préfère que mon conjoint ne fasse pas de nuits. On peut s’arranger."),
    ("fr", "ask", "Mon conjoint doit travailler de nuit si je garde ce poste. J’attends une réponse."),
    ("fr", "ask", "Mon conjoint doit travailler la nuit.", "يجب ألا يعمل شريك حياتي ليلا."),
    ("fr", "unstated", "Je dois travailler de nuit pour finir mon stage."),
    ("fr", "unstated", "Mon frère dit que mon conjoint doit refuser le travail de nuit. Je ne donne pas mon avis."),
    ("ar", "require", "أشترط أن يعمل شريك حياتي ليلا مثلي حتى نلتقي نهارا."),
    ("ar", "exclude", "بسبب جدول الأسرة يجب ألا يعمل شريك حياتي ليلا. هذا شرط أساسي."),
    ("ar", "important_for", "من المهم عندي أن يعمل شريكي ليلا مثلي. يمكننا التفاهم."),
    ("ar", "important_against", "أحرص كثيرا على أن يتجنب شريكي العمل الليلي، لكنني أقبل بعض الاستثناءات."),
    ("ar", "prefer", "أفضل أن يكون دوام شريك حياتي ليليا. لا مانع لدي من تغييره."),
    ("ar", "avoid", ("كنت أرغب في دوام ليلي.", "الآن أفضل ألا يعمل شريك حياتي ليلا. يمكنني التكيف.")),
    ("ar", "ask", "يجب أن يعمل شريكي ليلا إذا بقيت في وظيفتي. لم يتضح الأمر بعد."),
    ("ar", "ask", "أفضل ألا يعمل شريكي ليلا.", "Je préfère que mon conjoint travaille de nuit."),
    ("ar", "unstated", "يجب أن أعمل ليلا لإنهاء فترة التدريب في المستشفى."),
    ("ar", "unstated", "قال أخي إن شريك حياتي يجب أن يعمل ليلا. لم أبد رأيي بعد."),
)


@dataclass(frozen=True)
class Sample:
    language: str
    question: str
    label: str
    turns: tuple[Turn, ...]


def samples(split):
    cases = {"development": DEVELOPMENT, "holdout": HOLDOUT}[split]
    for index, (language, label, *statements) in enumerate(cases):
        turns = []
        for position, entry in enumerate(statements):
            key = opaque_id(f"{split}/preferences/{index}/{position}")
            revisions = (entry,) if isinstance(entry, str) else entry
            turns.extend(Turn(key, n, value) for n, value in enumerate(revisions, 1))
        yield Sample(language, QUESTIONS[split][LANGUAGES.index(language)], label, tuple(turns))
