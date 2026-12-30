extension ReviewLanguage {
    var chatOpen: String {
        ["Open messages",
         "Öppna meddelanden",
         "Ouvrir les messages",
         "فتح الرسائل"][rawValue]
    }
    var chatClose: String {
        ["Close messages",
         "Stäng meddelanden",
         "Fermer les messages",
         "إغلاق الرسائل"][rawValue]
    }
    var chatNote: String {
        ["Both walis can read your messages. Only the two participants can send them.",
         "Era båda wali kan läsa meddelandena. Bara de två deltagarna kan skriva.",
         "Les deux walis peuvent lire les messages. Seules les deux personnes présentées peuvent écrire.",
         "يمكن للوليّين قراءة الرسائل، ولا يرسلها إلا المشاركان."][rawValue]
    }
    var chatReadOnly: String {
        ["You can read this conversation as a wali. Both walis have access.",
         "Som wali kan du läsa samtalet. Båda wali har åtkomst.",
         "En tant que wali, vous pouvez lire cet échange. Les deux walis y ont accès.",
         "يمكنك قراءة المحادثة بصفتك وليًا. يحق للوليّين الاطّلاع عليها."][rawValue]
    }
    var chatEmpty: String {
        ["No messages yet.",
         "Inga meddelanden än.",
         "Aucun message pour le moment.",
         "لا توجد رسائل بعد."][rawValue]
    }
    var chatYou: String {
        ["You",
         "Du",
         "Vous",
         "أنت"][rawValue]
    }
    var chatMember: String {
        ["Your participant",
         "Din deltagare",
         "La personne que vous accompagnez",
         "المشارك الذي تتولّى أمره"][rawValue]
    }
    var chatOther: String {
        ["Other participant",
         "Den andra deltagaren",
         "L’autre personne",
         "الطرف الآخر"][rawValue]
    }
    var chatInput: String {
        ["Message",
         "Meddelande",
         "Message",
         "الرسالة"][rawValue]
    }
    var chatSend: String {
        ["Send message",
         "Skicka meddelande",
         "Envoyer le message",
         "إرسال الرسالة"][rawValue]
    }
    var chatRefresh: String {
        ["Refresh messages",
         "Uppdatera meddelanden",
         "Actualiser les messages",
         "تحديث الرسائل"][rawValue]
    }
    var chatRetry: String {
        ["Retry same message",
         "Försök skicka samma meddelande igen",
         "Réessayer le même envoi",
         "إعادة إرسال الرسالة نفسها"][rawValue]
    }
    var chatUncertain: String {
        ["Delivery is unconfirmed. Refresh to check or retry the same message.",
         "Vi kan inte bekräfta leveransen. Uppdatera eller försök skicka samma meddelande igen.",
         "Envoi non confirmé. Actualisez pour vérifier ou réessayez le même envoi.",
         "لم يتأكد الإرسال. حدّث الرسائل للتحقق أو أعد إرسال الرسالة نفسها."][rawValue]
    }
    var chatError: String {
        ["Messages are unavailable. Refresh to check access.",
         "Meddelandena är inte tillgängliga. Uppdatera för att kontrollera åtkomsten.",
         "Messages indisponibles. Actualisez pour vérifier votre accès.",
         "الرسائل غير متاحة. حدّث الصفحة للتحقق من إمكانية الوصول."][rawValue]
    }
    var chatLatest: String {
        ["Showing the latest 50 messages.",
         "Visar de 50 senaste meddelandena.",
         "Les 50 derniers messages sont affichés.",
         "تظهر آخر ٥٠ رسالة."][rawValue]
    }
}
