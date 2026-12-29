extension ReviewLanguage {
    var phoneTitle: String {
        ["Continue by phone",
         "Fortsätt med telefon",
         "Continuer par téléphone",
         "المتابعة برقم الهاتف"][rawValue]
    }
    var phoneEmail: String {
        ["Use email instead",
         "Använd e-post i stället",
         "Utiliser une adresse e-mail",
         "استخدام البريد الإلكتروني"][rawValue]
    }
    var phoneNumber: String {
        ["Mobile number with country code",
         "Mobilnummer med landskod",
         "Numéro de mobile avec indicatif international",
         "رقم الهاتف مع رمز الدولة"][rawValue]
    }
    var phoneNotice: String {
        ["Google checks your number to prevent abuse and may send a text. Your carrier may charge you. A new number creates an account.",
         "Google kontrollerar numret för att förhindra missbruk och kan skicka ett sms. Operatören kan ta ut en avgift. Ett nytt nummer skapar ett konto.",
         "Google vérifie votre numéro pour prévenir les abus et peut envoyer un SMS. Votre opérateur peut le facturer. Un nouveau numéro crée un compte.",
         "يتحقّق Google من رقمك لمنع إساءة الاستخدام وقد يرسل رسالة نصية. قد تفرض شركة الاتصالات رسومًا. ينشئ الرقم الجديد حسابًا."][rawValue]
    }
    var phoneRequest: String {
        ["Send code",
         "Skicka kod",
         "Envoyer le code",
         "إرسال الرمز"][rawValue]
    }
    var phoneCode: String {
        ["Six-digit code",
         "Sexsiffrig kod",
         "Code à six chiffres",
         "الرمز المكوّن من ستة أرقام"][rawValue]
    }
    var phoneVerify: String {
        ["Verify and continue",
         "Bekräfta och fortsätt",
         "Vérifier et continuer",
         "التحقق والمتابعة"][rawValue]
    }
    var phoneChange: String {
        ["Start again",
         "Börja om",
         "Recommencer",
         "البدء من جديد"][rawValue]
    }
    var phoneError: String {
        ["We couldn’t send the code. Check your number and try again.",
         "Det gick inte att skicka koden. Kontrollera numret och försök igen.",
         "Impossible d’envoyer le code. Vérifiez le numéro et réessayez.",
         "تعذّر إرسال الرمز. تحقّق من رقم الهاتف وحاول مجددًا."][rawValue]
    }
    var phoneInvalid: String {
        ["Check the code and try again. If it expired, start again.",
         "Kontrollera koden och försök igen. Börja om om koden har gått ut.",
         "Vérifiez le code et réessayez. S’il a expiré, recommencez.",
         "تحقّق من الرمز وحاول مجددًا. ابدأ من جديد إذا انتهت صلاحيته."][rawValue]
    }
    var phoneAutomatic: String {
        ["Your device verified the number. Continue to sign in.",
         "Enheten verifierade numret. Fortsätt för att logga in.",
         "Votre appareil a vérifié le numéro. Continuez pour vous connecter.",
         "تحقّق جهازك من الرقم. تابع لتسجيل الدخول."][rawValue]
    }
}
