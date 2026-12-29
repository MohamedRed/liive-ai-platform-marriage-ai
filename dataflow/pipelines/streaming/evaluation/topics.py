"""Parallel topic phrases for controlled, fictional interviews. Awaiting language review."""

LANGUAGES = ("en", "sv", "fr", "ar")

DEVELOPMENT = (
    ("a smoke-free home", "ett rökfritt hem", "un foyer sans tabac", "منزل بلا تدخين"),
    ("a pet at home", "ett husdjur hemma", "un animal à la maison", "وجود حيوان أليف في البيت"),
    ("weekly family visits", "familjebesök varje vecka", "les visites familiales chaque semaine", "زيارات عائلية أسبوعية"),
    ("a shared grocery budget", "en gemensam matbudget", "un budget alimentaire commun", "ميزانية مشتركة للطعام"),
    ("moving near parents", "att flytta nära föräldrarna", "vivre près des parents", "السكن قرب الوالدين"),
    ("early morning walks", "tidiga morgonpromenader", "les promenades matinales", "المشي في الصباح الباكر"),
    ("meals with neighbours", "måltider med grannarna", "les repas entre voisins", "تناول الطعام مع الجيران"),
    ("an evening class", "en kvällskurs", "un cours du soir", "دورة مسائية"),
    ("cycling to work", "att cykla till jobbet", "aller au travail à vélo", "الذهاب للعمل بالدراجة"),
    ("weekly meal planning", "veckovis matplanering", "prévoir les repas de la semaine", "تخطيط الوجبات كل أسبوع"),
    ("hosting Eid lunch", "att bjuda på lunch vid eid", "recevoir pour le déjeuner de l’Aïd", "استضافة غداء العيد"),
    ("holidays by train", "tågsemester", "les vacances en train", "السفر بالقطار في العطلات"),
    ("studying Arabic", "att studera arabiska", "l’apprentissage de l’arabe", "تعلّم العربية"),
    ("a vegetable garden", "ett grönsaksland", "un potager", "زراعة الخضروات"),
    ("weekend trips", "helgresor", "les escapades le week-end", "رحلات نهاية الأسبوع"),
    ("separate workspaces", "separata arbetsplatser", "des espaces de travail séparés", "مساحتان منفصلتان للعمل"),
    ("a monthly savings goal", "ett månadssparmål", "un objectif d’épargne mensuel", "هدف شهري للادخار"),
    ("a shared calendar", "en gemensam kalender", "un calendrier partagé", "تقويم مشترك"),
)

HOLDOUT = (
    ("private family photos", "privata familjefoton", "la confidentialité des photos de famille", "خصوصية الصور العائلية"),
    ("overnight guests", "övernattande gäster", "les invités qui passent la nuit", "مبيت الضيوف"),
    ("quiet evenings", "lugna kvällar", "les soirées calmes", "أمسيات هادئة"),
    ("shared household chores", "delat hushållsarbete", "le partage des tâches ménagères", "تقاسم أعمال المنزل"),
    ("volunteering together", "att volontärarbeta tillsammans", "le bénévolat en couple", "التطوع معًا"),
    ("an early bedtime", "att lägga sig tidigt", "se coucher tôt", "النوم المبكر"),
    ("a weekly sports club", "idrott varje vecka", "un club sportif hebdomadaire", "نشاط رياضي أسبوعي"),
    ("reading together", "att läsa tillsammans", "la lecture à deux", "القراءة معًا"),
    ("living without a car", "ett liv utan bil", "une vie sans voiture", "العيش دون سيارة"),
    ("regular library visits", "regelbundna biblioteksbesök", "les visites régulières à la bibliothèque", "زيارة المكتبة بانتظام"),
    ("a family business", "ett familjeföretag", "une entreprise familiale", "مشروع عائلي"),
    ("a short commute", "kort pendling", "un trajet court pour le travail", "قصر المسافة إلى العمل"),
    ("travel to see relatives", "resor till släkten", "les voyages pour voir la famille", "السفر لزيارة الأقارب"),
    ("weeknight study groups", "studiegrupper på vardagskvällar", "les groupes d’étude en semaine", "حلقات دراسية في المساء"),
    ("planning Ramadan meals", "måltidsplanering inför ramadan", "prévoir les repas du Ramadan", "تخطيط وجبات رمضان"),
    ("a renter’s lifestyle", "att bo i hyresrätt", "la vie en location", "السكن بالإيجار"),
    ("screen-free dinners", "skärmfria middagar", "les dîners sans écran", "تناول العشاء بلا شاشات"),
    ("a simple wedding", "ett enkelt bröllop", "un mariage simple", "حفل زفاف بسيط"),
)

QUESTIONS = {
    "self": ("How do you feel about {}?", "Hur ser du på {}?", "Que pensez-vous de {} ?", "ما رأيك في {}؟"),
    "partner": ("What would you want a spouse to think about {}?", "Hur vill du att din partner ska se på {}?",
                "Quel avis aimeriez-vous que votre conjoint ait sur {} ?", "ما موقف شريك الحياة الذي تتمناه من {}؟"),
}

# These are structured response options. A letter denotes a selected answer,
# never an inference from free text. Uppercase denotes a firm preference.
CHOICES = {
    "self": {
        "+": ("I support it.", "Jag är för det.", "J’y suis favorable.", "أؤيد ذلك."),
        "-": ("I’m against it.", "Jag är emot det.", "J’y suis opposé.", "أعارض ذلك."),
        "?": ("I’m undecided.", "Jag har inte bestämt mig.", "Je n’ai pas encore décidé.", "لم أحسم رأيي."),
    },
    "partner": {
        "Y": ("We must both support it.", "Vi måste båda stödja det.", "Il faut que nous soyons pour.", "يجب أن نؤيده معًا."),
        "N": ("We must both oppose it.", "Vi måste båda vara emot.", "Il faut que nous soyons contre.", "يجب أن نعارضه معًا."),
        "+": ("Agreement matters to me.", "Det är viktigt att min partner är för.", "Son accord compte pour moi.", "موافقته مهمة لي."),
        "-": ("I want a spouse who opposes it.", "Jag vill ha en partner som är emot.", "Je souhaite un avis défavorable.", "أريد شريكًا يعارضه."),
        "y": ("Support would be nice, but I’m flexible.", "Gärna stöd, men jag är flexibel.", "Un avis positif serait un plus.", "أفضل التأييد مع مرونة."),
        "n": ("I’d prefer opposition, but I’m flexible.", "Helst motstånd, men jag är flexibel.", "Je préfère un avis négatif sans l’exiger.", "أفضل الرفض مع مرونة."),
        "?": ("I have no preference.", "Jag har inga önskemål.", "Je n’ai pas de préférence.", "لا تفضيل لديّ."),
    },
}

DETAIL = (
    ("My experience comes from my family.", "Jag utgår från min familj.", "Je pense à ma famille.", "أستند إلى تجربة عائلتي."),
    ("I’d like to discuss this slowly.", "Jag vill prata om det i lugn och ro.", "J’aimerais en parler calmement.", "أود مناقشته بهدوء."),
    ("My work schedule affects this.", "Mitt arbetsschema påverkar det.", "Mes horaires jouent un rôle.", "لدوام عملي أثر هنا."),
    ("This changed after I moved.", "Det ändrades när jag flyttade.", "Mon avis a changé après un déménagement.", "تغيّر رأيي بعد الانتقال."),
)
