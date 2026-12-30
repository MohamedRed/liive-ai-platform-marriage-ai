package com.justmarriage.app

val ReviewLanguage.signupTitle get() = listOf(
    "Create your account",
    "Skapa ditt konto",
    "Créez votre compte",
    "أنشئ حسابك"
)[ordinal]
val ReviewLanguage.signupIntro get() = listOf(
    "Meet Muslims who are looking for marriage. Your values and preferences guide introductions across one shared network.",
    "Möt muslimer som vill gifta sig. Dina värderingar och önskemål styr vilka du introduceras för i vårt gemensamma nätverk.",
    "Rencontrez des musulmans qui souhaitent se marier. Vos valeurs et vos préférences guident les présentations dans un réseau commun.",
    "تعرّف إلى مسلمين يسعون إلى الزواج. نراعي قيمك وتفضيلاتك عند اقتراح شريك من شبكة واحدة تجمع الجميع."
)[ordinal]
val ReviewLanguage.signupFirst get() = listOf(
    "First name",
    "Förnamn",
    "Prénom",
    "الاسم الأول"
)[ordinal]
val ReviewLanguage.signupLast get() = listOf(
    "Last name",
    "Efternamn",
    "Nom",
    "اسم العائلة"
)[ordinal]
val ReviewLanguage.signupMinimum get() = listOf(
    "At least 6 characters",
    "Minst 6 tecken",
    "6 caractères minimum",
    "٦ أحرف على الأقل"
)[ordinal]
val ReviewLanguage.signupTerms get() = listOf(
    "By joining, you agree to the terms of service and privacy policy.",
    "Genom att registrera dig godkänner du användarvillkoren och integritetspolicyn.",
    "En vous inscrivant, vous acceptez les conditions d’utilisation et la politique de confidentialité.",
    "بالتسجيل، فإنك توافق على شروط الخدمة وسياسة الخصوصية."
)[ordinal]
val ReviewLanguage.signupCreate get() = listOf(
    "Join Just Married",
    "Gå med i Just Married",
    "Rejoindre Just Married",
    "انضم إلى Just Married"
)[ordinal]
val ReviewLanguage.signupSent get() = listOf(
    "Follow the link in your email to verify your account before signing in.",
    "Följ länken i mejlet för att verifiera ditt konto innan du loggar in.",
    "Suivez le lien reçu par e-mail pour vérifier votre compte avant de vous connecter.",
    "اتبع الرابط في الرسالة لتأكيد حسابك قبل تسجيل الدخول."
)[ordinal]
val ReviewLanguage.signupError get() = listOf(
    "We couldn’t complete your request. Check your details and try again.",
    "Det gick inte att slutföra din begäran. Kontrollera dina uppgifter och försök igen.",
    "Impossible de terminer cette opération. Vérifiez vos informations et réessayez.",
    "تعذّر إكمال طلبك. تحقّق من بياناتك وحاول مرة أخرى."
)[ordinal]
val ReviewLanguage.signupPending get() = listOf(
    "Your account was created. Try again to finish setting it up.",
    "Ditt konto har skapats. Försök igen för att slutföra registreringen.",
    "Votre compte a été créé. Réessayez pour terminer sa configuration.",
    "تم إنشاء حسابك. حاول مجددًا لإكمال إعداده."
)[ordinal]
val ReviewLanguage.signupRetry get() = listOf(
    "Finish setup",
    "Slutför registreringen",
    "Terminer l’inscription",
    "إكمال الإعداد"
)[ordinal]
val ReviewLanguage.proofIntro get() = listOf(
    "Everyone on Just Married must be at least 18. Stripe checks your photo ID and takes a live selfie to confirm it’s you.",
    "Alla på Just Married måste ha fyllt 18 år. Stripe kontrollerar din fotolegitimation och tar en selfie i realtid för att bekräfta att det är du.",
    "Pour rejoindre Just Married, vous devez avoir au moins 18 ans. Stripe vérifie votre pièce d’identité et prend un selfie en direct pour confirmer votre identité.",
    "يجب أن يكون عمرك 18 عامًا على الأقل للانضمام إلى Just Married. تتحقق Stripe من وثيقة هويتك وتلتقط صورة مباشرة لوجهك للتأكد من هويتك."
)[ordinal]
val ReviewLanguage.proofPrivacy get() = listOf(
    "We keep your verified age. Your date of birth and ID photos stay off your profile. The person who shared your invitation can’t see the result.",
    "Vi sparar din verifierade ålder. Ditt födelsedatum och dina ID-bilder visas inte i profilen. Den som bjöd in dig kan inte se resultatet.",
    "Nous conservons votre âge vérifié. Votre date de naissance et les photos de votre pièce d’identité restent hors de votre profil. La personne qui vous a invité ne voit pas le résultat.",
    "نحتفظ بعمرك بعد التحقق منه. لا يظهر تاريخ ميلادك أو صور هويتك في ملفك الشخصي، ولا يمكن لمن دعاك الاطّلاع على النتيجة."
)[ordinal]
val ReviewLanguage.proofStart get() = listOf(
    "Have your ID ready",
    "Ha legitimationen redo",
    "Préparez votre pièce d’identité",
    "جهّز وثيقة هويتك"
)[ordinal]
val ReviewLanguage.proofAction get() = listOf(
    "Continue to Stripe",
    "Fortsätt till Stripe",
    "Continuer vers Stripe",
    "المتابعة إلى Stripe"
)[ordinal]
val ReviewLanguage.proofResume get() = listOf(
    "Resume verification",
    "Fortsätt verifieringen",
    "Reprendre la vérification",
    "متابعة التحقق"
)[ordinal]
val ReviewLanguage.proofRequiresInput get() = listOf(
    "Finish your identity check",
    "Slutför din verifiering",
    "Terminez la vérification",
    "أكمل التحقق من هويتك"
)[ordinal]
val ReviewLanguage.proofProcessing get() = listOf(
    "Stripe is reviewing your ID",
    "Stripe granskar din legitimation",
    "Stripe examine votre pièce d’identité",
    "تراجع Stripe وثيقة هويتك"
)[ordinal]
val ReviewLanguage.proofUnderage get() = listOf(
    "You must be 18 to join",
    "Du måste ha fyllt 18 år",
    "Vous devez avoir 18 ans",
    "يجب أن تبلغ 18 عامًا للانضمام"
)[ordinal]
val ReviewLanguage.proofCanceled get() = listOf(
    "Verification was canceled",
    "Verifieringen avbröts",
    "Vérification annulée",
    "أُلغي التحقق"
)[ordinal]
val ReviewLanguage.proofRedacted get() = listOf(
    "Your verification was removed",
    "Din verifiering har tagits bort",
    "Vos données de vérification ont été supprimées",
    "حُذفت بيانات التحقق"
)[ordinal]
val ReviewLanguage.proofIncomplete get() = listOf(
    "We couldn’t confirm your age",
    "Vi kunde inte bekräfta din ålder",
    "Nous n’avons pas pu confirmer votre âge",
    "تعذّر تأكيد عمرك"
)[ordinal]
val ReviewLanguage.proofExpired get() = listOf(
    "Please verify your identity again",
    "Verifiera din identitet igen",
    "Veuillez vérifier à nouveau votre identité",
    "يرجى تأكيد هويتك مجددًا"
)[ordinal]
val ReviewLanguage.proofVerified get() = listOf(
    "Your identity is verified",
    "Din identitet är verifierad",
    "Votre identité est vérifiée",
    "تم تأكيد هويتك"
)[ordinal]
val ReviewLanguage.proofFailed get() = listOf(
    "We couldn’t open Stripe. Please try again.",
    "Det gick inte att öppna Stripe. Försök igen.",
    "Impossible d’ouvrir Stripe. Veuillez réessayer.",
    "تعذّر فتح Stripe. حاول مرة أخرى."
)[ordinal]
val ReviewLanguage.proofEmail get() = listOf(
    "Verify your email, then sign in again.",
    "Verifiera din e-postadress och logga sedan in igen.",
    "Vérifiez votre adresse e-mail, puis reconnectez-vous.",
    "أكّد بريدك الإلكتروني ثم سجّل الدخول مجددًا."
)[ordinal]
val ReviewLanguage.proofSend get() = listOf(
    "Send verification email",
    "Skicka verifieringsmeddelande",
    "Envoyer l’e-mail de vérification",
    "إرسال رسالة التحقق"
)[ordinal]
val ReviewLanguage.proofReload get() = listOf(
    "Check status",
    "Kontrollera status",
    "Vérifier le statut",
    "التحقق من الحالة"
)[ordinal]
val ReviewLanguage.proofDisabled get() = listOf(
    "Account access is unavailable in this build.",
    "Kontot är inte tillgängligt i den här versionen.",
    "L’accès au compte est indisponible dans cette version.",
    "الوصول إلى الحساب غير متاح في هذا الإصدار."
)[ordinal]
val ReviewLanguage.accountProfile get() = listOf(
    "Profile",
    "Profil",
    "Profil",
    "الملف الشخصي"
)[ordinal]
val ReviewLanguage.accountSettings get() = listOf(
    "Settings",
    "Inställningar",
    "Réglages",
    "الإعدادات"
)[ordinal]
val ReviewLanguage.accountMatches get() = listOf(
    "Matches",
    "Förslag",
    "Propositions",
    "اقتراحات"
)[ordinal]
val ReviewLanguage.accountWali get() = listOf(
    "Wali",
    "Wali",
    "Wali",
    "الولي"
)[ordinal]
