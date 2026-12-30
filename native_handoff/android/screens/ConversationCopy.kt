package com.justmarriage.app

val ReviewLanguage.chatOpen get() = listOf(
    "Open messages",
    "Öppna meddelanden",
    "Ouvrir les messages",
    "فتح الرسائل"
)[ordinal]
val ReviewLanguage.chatClose get() = listOf(
    "Close messages",
    "Stäng meddelanden",
    "Fermer les messages",
    "إغلاق الرسائل"
)[ordinal]
val ReviewLanguage.chatNote get() = listOf(
    "Both walis can read your messages. Only the two participants can send them.",
    "Era båda wali kan läsa meddelandena. Bara de två deltagarna kan skriva.",
    "Les deux walis peuvent lire les messages. Seules les deux personnes présentées peuvent écrire.",
    "يمكن للوليّين قراءة الرسائل، ولا يرسلها إلا المشاركان."
)[ordinal]
val ReviewLanguage.chatReadOnly get() = listOf(
    "You can read this conversation as a wali. Both walis have access.",
    "Som wali kan du läsa samtalet. Båda wali har åtkomst.",
    "En tant que wali, vous pouvez lire cet échange. Les deux walis y ont accès.",
    "يمكنك قراءة المحادثة بصفتك وليًا. يحق للوليّين الاطّلاع عليها."
)[ordinal]
val ReviewLanguage.chatEmpty get() = listOf(
    "No messages yet.",
    "Inga meddelanden än.",
    "Aucun message pour le moment.",
    "لا توجد رسائل بعد."
)[ordinal]
val ReviewLanguage.chatYou get() = listOf(
    "You",
    "Du",
    "Vous",
    "أنت"
)[ordinal]
val ReviewLanguage.chatMember get() = listOf(
    "Your participant",
    "Din deltagare",
    "La personne que vous accompagnez",
    "المشارك الذي تتولّى أمره"
)[ordinal]
val ReviewLanguage.chatOther get() = listOf(
    "Other participant",
    "Den andra deltagaren",
    "L’autre personne",
    "الطرف الآخر"
)[ordinal]
val ReviewLanguage.chatInput get() = listOf(
    "Message",
    "Meddelande",
    "Message",
    "الرسالة"
)[ordinal]
val ReviewLanguage.chatSend get() = listOf(
    "Send message",
    "Skicka meddelande",
    "Envoyer le message",
    "إرسال الرسالة"
)[ordinal]
val ReviewLanguage.chatRefresh get() = listOf(
    "Refresh messages",
    "Uppdatera meddelanden",
    "Actualiser les messages",
    "تحديث الرسائل"
)[ordinal]
val ReviewLanguage.chatRetry get() = listOf(
    "Retry same message",
    "Försök skicka samma meddelande igen",
    "Réessayer le même envoi",
    "إعادة إرسال الرسالة نفسها"
)[ordinal]
val ReviewLanguage.chatUncertain get() = listOf(
    "Delivery is unconfirmed. Refresh to check or retry the same message.",
    "Vi kan inte bekräfta leveransen. Uppdatera eller försök skicka samma meddelande igen.",
    "Envoi non confirmé. Actualisez pour vérifier ou réessayez le même envoi.",
    "لم يتأكد الإرسال. حدّث الرسائل للتحقق أو أعد إرسال الرسالة نفسها."
)[ordinal]
val ReviewLanguage.chatError get() = listOf(
    "Messages are unavailable. Refresh to check access.",
    "Meddelandena är inte tillgängliga. Uppdatera för att kontrollera åtkomsten.",
    "Messages indisponibles. Actualisez pour vérifier votre accès.",
    "الرسائل غير متاحة. حدّث الصفحة للتحقق من إمكانية الوصول."
)[ordinal]
val ReviewLanguage.chatLatest get() = listOf(
    "Showing the latest 50 messages.",
    "Visar de 50 senaste meddelandena.",
    "Les 50 derniers messages sont affichés.",
    "تظهر آخر ٥٠ رسالة."
)[ordinal]
