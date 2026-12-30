enum ReviewLanguage: Int, CaseIterable {
    case english, swedish, french, arabic
    var label: String { ["English", "Svenska", "Français", "العربية"][rawValue] }

    var title: String {
        ["Review your answers", "Granska dina svar", "Relisez vos réponses", "مراجعة إجاباتك"][rawValue]
    }
    var talk: String {
        ["Talk", "Tala", "Parler", "تحدّث"][rawValue]
    }
    var review: String {
        ["Review", "Granska", "Relire", "مراجعة"][rawValue]
    }
    var email: String {
        ["Email", "E-post", "E-mail", "البريد الإلكتروني"][rawValue]
    }
    var password: String {
        ["Password", "Lösenord", "Mot de passe", "كلمة المرور"][rawValue]
    }
    var signIn: String {
        ["Sign in", "Logga in", "Se connecter", "تسجيل الدخول"][rawValue]
    }
    var signOut: String {
        ["Sign out", "Logga ut", "Se déconnecter", "تسجيل الخروج"][rawValue]
    }
    var empty: String {
        ["You have no answers to review.", "Du har inga svar att granska.", "Aucune réponse à relire.", "لا توجد إجابات للمراجعة."][rawValue]
    }
    var note: String {
        ["Only confirmed answers are saved. Your draft expires after two minutes.", "Bara bekräftade svar sparas. Utkastet tas bort efter två minuter.", "Seules les réponses confirmées sont enregistrées. Le brouillon expire après deux minutes.", "لا تُحفظ إلا الإجابات المؤكدة. تُحذف المسودة بعد دقيقتين."][rawValue]
    }
    var answer: String {
        ["Your answer", "Ditt svar", "Votre réponse", "إجابتك"][rawValue]
    }
    var confirm: String {
        ["Confirm and save", "Bekräfta och spara", "Confirmer et enregistrer", "تأكيد وحفظ"][rawValue]
    }
    var discard: String {
        ["Discard", "Kasta utkast", "Supprimer le brouillon", "تجاهل المسودة"][rawValue]
    }
    var saved: String {
        ["Answer saved.", "Svaret har sparats.", "Réponse enregistrée.", "تم حفظ الإجابة."][rawValue]
    }
    var expired: String {
        ["Draft expired.", "Utkastet har gått ut.", "Brouillon expiré.", "انتهت صلاحية المسودة."][rawValue]
    }
    var failed: String {
        ["Unable to open your answers. Check your account and verification.", "Kunde inte öppna dina svar. Kontrollera ditt konto och din verifiering.", "Impossible d’ouvrir vos réponses. Vérifiez votre compte et votre vérification d’identité.", "تعذّر فتح الإجابات. تحقّق من حسابك وإثبات هويتك."][rawValue]
    }
    var uncertain: String {
        ["Save unconfirmed. Retry the same answer or reload to see the latest version.", "Vi kunde inte bekräfta att svaret sparats. Försök igen med samma svar eller läs in det senaste.", "Enregistrement non confirmé. Réessayez avec la même réponse ou rechargez la dernière version.", "لم يتأكد الحفظ. أعد المحاولة بالإجابة نفسها أو أعد تحميل أحدث نسخة."][rawValue]
    }
    var reload: String {
        ["Reload answers", "Hämta svar igen", "Recharger les réponses", "إعادة تحميل الإجابات"][rawValue]
    }
    var unavailable: String {
        ["Answer review is unavailable in this build.", "Granskning är inte tillgänglig i den här versionen.", "La relecture est indisponible dans cette version.", "مراجعة الإجابات غير متاحة في هذا الإصدار."][rawValue]
    }
    var languageCode: String {
        ["en",
         "sv",
         "fr",
         "ar"][rawValue]
    }
    var startVoice: String {
        ["Start voice interview",
         "Starta röstintervju",
         "Commencer l’entretien vocal",
         "ابدأ المقابلة الصوتية"][rawValue]
    }
    var endVoice: String {
        ["End interview",
         "Avsluta intervjun",
         "Terminer l’entretien",
         "إنهاء المقابلة"][rawValue]
    }
    var voiceNotice: String {
        ["The AI interviewer can hear you and read your confirmed answers. End the interview to turn off the microphone.",
         "AI-intervjuaren kan höra dig och läsa dina bekräftade svar. Avsluta intervjun för att stänga av mikrofonen.",
         "L’IA peut vous entendre et lire vos réponses confirmées. Terminez l’entretien pour couper le micro.",
         "يمكن لمحاور الذكاء الاصطناعي سماعك وقراءة إجاباتك المؤكدة. أنهِ المقابلة لإيقاف الميكروفون."][rawValue]
    }
    var voiceConnecting: String {
        ["Connecting to the interviewer…",
         "Ansluter till intervjuaren…",
         "Connexion en cours…",
         "جارٍ الاتصال بالمحاور…"][rawValue]
    }
    var micOn: String {
        ["Microphone on",
         "Mikrofonen är på",
         "Micro activé",
         "الميكروفون مُشغّل"][rawValue]
    }
    var voiceEnded: String {
        ["Interview stopped. Check your microphone permission and connection.",
         "Intervjun avbröts. Kontrollera mikrofonbehörigheten och anslutningen.",
         "Entretien interrompu. Vérifiez l’accès au micro et votre connexion.",
         "توقفت المقابلة. تحقق من إذن الميكروفون والاتصال."][rawValue]
    }
    var voiceUnavailable: String {
        ["Voice interviews are unavailable in this build.", "Röstintervjuer är inte tillgängliga i den här versionen.", "L’entretien vocal est indisponible dans cette version.", "المقابلة الصوتية غير متاحة في هذا الإصدار."][rawValue]
    }
}
