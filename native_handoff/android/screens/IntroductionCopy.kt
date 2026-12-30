package com.justmarriage.app

val ReviewLanguage.proposalTitle get() = listOf(
    "Introductions",
    "Introduktioner",
    "Présentations",
    "طلبات التعارف"
)[ordinal]
val ReviewLanguage.proposalAnswered get() = listOf(
    "Confirmed answers",
    "Bekräftade svar",
    "Réponses confirmées",
    "الإجابات المؤكدة"
)[ordinal]
val ReviewLanguage.proposalEstimate get() = listOf(
    "Estimated compatibility",
    "Uppskattad kompatibilitet",
    "Compatibilité estimée",
    "نسبة التوافق التقديرية"
)[ordinal]
val ReviewLanguage.proposalNote get() = listOf(
    "Your preferences match both ways. If you both accept, each wali reviews the introduction before you can talk.",
    "Era önskemål stämmer åt båda håll. Om ni båda tackar ja behöver era båda wali godkänna introduktionen innan ni får prata.",
    "Vos préférences sont réciproques. Si vous acceptez tous les deux, vos deux walis devront donner leur accord avant tout échange.",
    "تتوافق تفضيلات كل منكما مع الآخر. بعد موافقتكما، لا يبدأ التواصل إلا بعد موافقة كل من الوليّين."
)[ordinal]
val ReviewLanguage.proposalEmpty get() = listOf(
    "You have no current proposals.",
    "Du har inga aktuella förslag.",
    "Vous n’avez aucune proposition en cours.",
    "لا توجد اقتراحات حالية."
)[ordinal]
val ReviewLanguage.proposalAccepted get() = listOf(
    "You accepted. We’ll let you know when the introduction is ready.",
    "Du har tackat ja. Vi meddelar dig när introduktionen är klar.",
    "Vous avez accepté. Nous vous préviendrons quand la présentation sera prête.",
    "تم تسجيل موافقتك. سنخبرك عندما يصبح التعارف متاحًا."
)[ordinal]
val ReviewLanguage.proposalIntroduced get() = listOf(
    "You both accepted and both walis approved.",
    "Ni har båda tackat ja och era båda wali har godkänt introduktionen.",
    "Vous avez tous les deux accepté et les deux walis ont donné leur accord.",
    "وافق الطرفان ووافق الوليّان على التعارف."
)[ordinal]
val ReviewLanguage.proposalAccept get() = listOf(
    "Accept",
    "Tacka ja",
    "Accepter",
    "قبول"
)[ordinal]
val ReviewLanguage.proposalDecline get() = listOf(
    "Decline",
    "Tacka nej",
    "Refuser",
    "رفض"
)[ordinal]
val ReviewLanguage.proposalWithdraw get() = listOf(
    "Withdraw",
    "Dra tillbaka",
    "Me retirer",
    "سحب الموافقة"
)[ordinal]
val ReviewLanguage.proposalReview get() = listOf(
    "Wali review",
    "Granskning som wali",
    "Avis du wali",
    "مراجعة الولي"
)[ordinal]
val ReviewLanguage.proposalApprove get() = listOf(
    "Approve introduction",
    "Godkänn introduktionen",
    "Approuver la présentation",
    "الموافقة على التعارف"
)[ordinal]
val ReviewLanguage.proposalApproved get() = listOf(
    "You approved this introduction.",
    "Du har godkänt introduktionen.",
    "Vous avez approuvé cette présentation.",
    "تم تسجيل موافقتك على التعارف."
)[ordinal]
val ReviewLanguage.proposalConfirm get() = listOf(
    "This ends the introduction for both people. You won’t be matched again.",
    "Det här avslutar introduktionen för er båda. Ni matchas inte igen.",
    "Cette présentation prendra fin pour vous deux. Vous ne serez plus proposés l’un à l’autre.",
    "يُنهي هذا الإجراء التعارف للطرفين ولن نقترح أحدكما على الآخر مرة أخرى."
)[ordinal]
val ReviewLanguage.proposalCancel get() = listOf(
    "Cancel",
    "Avbryt",
    "Annuler",
    "إلغاء"
)[ordinal]
val ReviewLanguage.proposalRetry get() = listOf(
    "Refresh",
    "Uppdatera",
    "Actualiser",
    "تحديث"
)[ordinal]
val ReviewLanguage.proposalError get() = listOf(
    "We couldn’t verify the latest information. Refresh to try again.",
    "Vi kunde inte verifiera uppgifterna. Uppdatera för att försöka igen.",
    "Impossible de vérifier les dernières informations. Actualisez pour réessayer.",
    "تعذّر التحقق من أحدث المعلومات. يرجى التحديث للمحاولة مرة أخرى."
)[ordinal]
val ReviewLanguage.proposalBlock get() = listOf(
    "Block this person",
    "Blockera personen",
    "Bloquer cette personne",
    "حظر هذا الشخص"
)[ordinal]
val ReviewLanguage.proposalBlockNote get() = listOf(
    "Blocking prevents further matches and contact with this person. You can also report a safety concern to moderators. No messages will be attached.",
    "Blockering förhindrar nya matchningar och kontakt med personen. Du kan också anmäla en säkerhetsrisk till moderatorerna. Inga meddelanden bifogas.",
    "Le blocage empêche toute nouvelle mise en relation ou prise de contact. Vous pouvez aussi signaler un problème de sécurité à la modération. Aucun message ne sera joint.",
    "يمنع الحظر التعارف والتواصل مجددًا مع هذا الشخص. يمكنك أيضًا إبلاغ فريق الإشراف بمخاوف تتعلق بالسلامة. لن تُرفق أي رسائل."
)[ordinal]
val ReviewLanguage.proposalReport get() = listOf(
    "Block and report",
    "Blockera och anmäl",
    "Bloquer et signaler",
    "حظر وإبلاغ"
)[ordinal]
val ReviewLanguage.proposalReviewNote get() = listOf(
    "Review only after both participants accept. Both walis must independently approve.",
    "Granska först när båda har tackat ja. Båda wali måste godkänna var för sig.",
    "Examinez la demande après l’accord des deux personnes. Chaque wali doit donner son accord séparément.",
    "لا تبدأ المراجعة إلا بعد موافقة الطرفين. يجب أن يوافق كل ولي بشكل مستقل."
)[ordinal]
val ReviewLanguage.proposalBuild get() = listOf(
    "Introductions are unavailable in this build.",
    "Introduktioner är inte tillgängliga i den här versionen.",
    "Les présentations sont indisponibles dans cette version.",
    "التعارف غير متاح في هذا الإصدار."
)[ordinal]
