extension ReviewLanguage {
    var removalOpen: String {
        ["Delete my account",
         "Radera mitt konto",
         "Supprimer mon compte",
         "حذف حسابي"][rawValue]
    }
    var removalTitle: String {
        ["Delete this account?",
         "Radera kontot?",
         "Supprimer ce compte ?",
         "هل تريد حذف هذا الحساب؟"][rawValue]
    }
    var removalEffect: String {
        ["You’ll be signed out. This ends matching, wali relationships and access to introductions. Your profile, answers and notification settings will be removed.",
         "Du loggas ut. Matchning, relationer med wali och åtkomst till introduktioner upphör. Din profil, dina svar och dina aviseringsinställningar tas bort.",
         "Votre session sera fermée. Les propositions, les liens avec les walis et l’accès aux présentations prendront fin. Votre profil, vos réponses et vos préférences de notification seront supprimés.",
         "سيتم تسجيل خروجك وإيقاف المطابقة وإنهاء روابط الولاية والوصول إلى طلبات التعارف. سنحذف ملفك وإجاباتك وإعدادات الإشعارات."][rawValue]
    }
    var removalRetained: String {
        ["Safety records, past conversations, decisions and external verification records may remain. Deleting your account won’t erase other people’s records.",
         "Säkerhetsuppgifter, tidigare samtal, beslut och externa verifieringsuppgifter kan finnas kvar. Andras uppgifter raderas inte.",
         "Certains éléments peuvent subsister, notamment les dossiers de sécurité, les conversations, les décisions et les vérifications externes. Les données des autres personnes seront conservées.",
         "قد نحتفظ بسجلات السلامة والمحادثات السابقة والقرارات وسجلات التحقق الخارجية. لن يؤدي حذف حسابك إلى حذف سجلات الآخرين."][rawValue]
    }
    var removalAcknowledge: String {
        ["I understand that I can’t undo this.",
         "Jag förstår att det här inte går att ångra.",
         "Je comprends que cette action est irréversible.",
         "أفهم أنه لا يمكن التراجع عن الحذف."][rawValue]
    }
    var removalConfirm: String {
        ["Permanently delete my account",
         "Radera mitt konto permanent",
         "Supprimer définitivement mon compte",
         "حذف حسابي نهائيًا"][rawValue]
    }
    var removalCancel: String {
        ["Keep my account",
         "Behåll mitt konto",
         "Conserver mon compte",
         "الاحتفاظ بحسابي"][rawValue]
    }
    var removalFailed: String {
        ["We couldn’t confirm deletion. Check your account before trying again.",
         "Vi kunde inte bekräfta att kontot raderats. Kontrollera kontot innan du försöker igen.",
         "La suppression n’a pas pu être confirmée. Vérifiez votre compte avant de réessayer.",
         "تعذّر تأكيد الحذف. تحقّق من حسابك قبل إعادة المحاولة."][rawValue]
    }
    var removalDone: String {
        ["Account deleted. Cleanup has been requested.",
         "Kontot har raderats. Rensning har begärts.",
         "Compte supprimé. Le nettoyage des données a été demandé.",
         "تم حذف الحساب وطلب تنظيف البيانات."][rawValue]
    }
}
