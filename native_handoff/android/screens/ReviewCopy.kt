package com.justmarriage.app

enum class ReviewLanguage(val label: String) {
    English("English"), Swedish("Svenska"), French("Français"), Arabic("العربية");

    val title get() = listOf(
        "Review your answers", "Granska dina svar", "Relisez vos réponses", "مراجعة إجاباتك"
    )[ordinal]
    val talk get() = listOf(
        "Talk", "Tala", "Parler", "تحدّث"
    )[ordinal]
    val review get() = listOf(
        "Review", "Granska", "Relire", "مراجعة"
    )[ordinal]
    val email get() = listOf(
        "Email", "E-post", "E-mail", "البريد الإلكتروني"
    )[ordinal]
    val password get() = listOf(
        "Password", "Lösenord", "Mot de passe", "كلمة المرور"
    )[ordinal]
    val signIn get() = listOf(
        "Sign in", "Logga in", "Se connecter", "تسجيل الدخول"
    )[ordinal]
    val signOut get() = listOf(
        "Sign out", "Logga ut", "Se déconnecter", "تسجيل الخروج"
    )[ordinal]
    val empty get() = listOf(
        "You have no answers to review.", "Du har inga svar att granska.", "Aucune réponse à relire.", "لا توجد إجابات للمراجعة."
    )[ordinal]
    val note get() = listOf(
        "Only confirmed answers are saved. Your draft expires after two minutes.", "Bara bekräftade svar sparas. Utkastet tas bort efter två minuter.", "Seules les réponses confirmées sont enregistrées. Le brouillon expire après deux minutes.", "لا تُحفظ إلا الإجابات المؤكدة. تُحذف المسودة بعد دقيقتين."
    )[ordinal]
    val answer get() = listOf(
        "Your answer", "Ditt svar", "Votre réponse", "إجابتك"
    )[ordinal]
    val confirm get() = listOf(
        "Confirm and save", "Bekräfta och spara", "Confirmer et enregistrer", "تأكيد وحفظ"
    )[ordinal]
    val discard get() = listOf(
        "Discard", "Kasta utkast", "Supprimer le brouillon", "تجاهل المسودة"
    )[ordinal]
    val saved get() = listOf(
        "Answer saved.", "Svaret har sparats.", "Réponse enregistrée.", "تم حفظ الإجابة."
    )[ordinal]
    val expired get() = listOf(
        "Draft expired.", "Utkastet har gått ut.", "Brouillon expiré.", "انتهت صلاحية المسودة."
    )[ordinal]
    val failed get() = listOf(
        "Unable to open your answers. Check your account and verification.", "Kunde inte öppna dina svar. Kontrollera ditt konto och din verifiering.", "Impossible d’ouvrir vos réponses. Vérifiez votre compte et votre vérification d’identité.", "تعذّر فتح الإجابات. تحقّق من حسابك وإثبات هويتك."
    )[ordinal]
    val uncertain get() = listOf(
        "Save unconfirmed. Retry the same answer or reload to see the latest version.", "Vi kunde inte bekräfta att svaret sparats. Försök igen med samma svar eller läs in det senaste.", "Enregistrement non confirmé. Réessayez avec la même réponse ou rechargez la dernière version.", "لم يتأكد الحفظ. أعد المحاولة بالإجابة نفسها أو أعد تحميل أحدث نسخة."
    )[ordinal]
    val reload get() = listOf(
        "Reload answers", "Hämta svar igen", "Recharger les réponses", "إعادة تحميل الإجابات"
    )[ordinal]
    val unavailable get() = listOf(
        "Answer review is unavailable in this build.", "Granskning är inte tillgänglig i den här versionen.", "La relecture est indisponible dans cette version.", "مراجعة الإجابات غير متاحة في هذا الإصدار."
    )[ordinal]
    val signupCount get() = listOf(
        "Let Just Married count my signup for this link. Optional.",
        "Låt Just Married räkna min registrering för den här länken. Frivilligt.",
        "Autoriser Just Married à compter mon inscription pour ce lien. Facultatif.",
        "أسمح لـ Just Married باحتساب تسجيلي ضمن إحصاءات هذا الرابط. اختياري."
    )[ordinal]
    val languageCode get() = listOf(
        "en",
        "sv",
        "fr",
        "ar"
    )[ordinal]
    val startVoice get() = listOf(
        "Start voice interview",
        "Starta röstintervju",
        "Commencer l’entretien vocal",
        "ابدأ المقابلة الصوتية"
    )[ordinal]
    val endVoice get() = listOf(
        "End interview",
        "Avsluta intervjun",
        "Terminer l’entretien",
        "إنهاء المقابلة"
    )[ordinal]
    val voiceNotice get() = listOf(
        "The AI interviewer can hear you and read your confirmed answers. End the interview to turn off the microphone.",
        "AI-intervjuaren kan höra dig och läsa dina bekräftade svar. Avsluta intervjun för att stänga av mikrofonen.",
        "L’IA peut vous entendre et lire vos réponses confirmées. Terminez l’entretien pour couper le micro.",
        "يمكن لمحاور الذكاء الاصطناعي سماعك وقراءة إجاباتك المؤكدة. أنهِ المقابلة لإيقاف الميكروفون."
    )[ordinal]
    val voiceConnecting get() = listOf(
        "Connecting to the interviewer…",
        "Ansluter till intervjuaren…",
        "Connexion en cours…",
        "جارٍ الاتصال بالمحاور…"
    )[ordinal]
    val micOn get() = listOf(
        "Microphone on",
        "Mikrofonen är på",
        "Micro activé",
        "الميكروفون مُشغّل"
    )[ordinal]
    val voiceEnded get() = listOf(
        "Interview stopped. Check your microphone permission and connection.",
        "Intervjun avbröts. Kontrollera mikrofonbehörigheten och anslutningen.",
        "Entretien interrompu. Vérifiez l’accès au micro et votre connexion.",
        "توقفت المقابلة. تحقق من إذن الميكروفون والاتصال."
    )[ordinal]
    val voiceUnavailable get() = listOf(
        "Voice interviews are unavailable in this build.", "Röstintervjuer är inte tillgängliga i den här versionen.", "L’entretien vocal est indisponible dans cette version.", "المقابلة الصوتية غير متاحة في هذا الإصدار."
    )[ordinal]
}
