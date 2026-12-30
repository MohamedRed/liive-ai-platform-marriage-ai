extension ReviewLanguage {
    var videoClose: String { ["Close", "Stäng", "Fermer", "إغلاق"][rawValue] }
    var videoNote: String {
        ["Join with your camera and microphone. The call starts when both participants and both walis are connected. If anyone leaves, the call ends.",
         "Anslut med kamera och mikrofon. Samtalet börjar när båda deltagarna och båda wali är anslutna. Om någon lämnar avslutas samtalet.",
         "Activez votre caméra et votre micro. L’appel commence quand les deux participants et les deux walis sont connectés. Il se termine dès que quelqu’un part.",
         "انضم بالكاميرا والميكروفون. تبدأ المكالمة عند اتصال الطرفين والوليّين، وتنتهي إذا غادر أي شخص."][rawValue]
    }
    var videoJoin: String {
        ["Join with camera and microphone",
         "Anslut med kamera och mikrofon",
         "Activer la caméra et le micro",
         "الانضمام بالكاميرا والميكروفون"][rawValue]
    }
    var videoLeave: String {
        ["Leave call",
         "Lämna samtalet",
         "Quitter l’appel",
         "مغادرة المكالمة"][rawValue]
    }
    var videoWaiting: String {
        ["Waiting for all four people to connect…",
         "Väntar på att alla fyra ska ansluta…",
         "En attente des quatre personnes…",
         "بانتظار اتصال الأشخاص الأربعة…"][rawValue]
    }
    var videoFailed: String {
        ["This call is unavailable. Check your permissions and the introduction before trying again.",
         "Samtalet är inte tillgängligt. Kontrollera dina behörigheter och introduktionen innan du försöker igen.",
         "Cet appel est indisponible. Vérifiez vos autorisations et la présentation avant de réessayer.",
         "المكالمة غير متاحة. تحقّق من الأذونات وحالة طلب التعارف قبل المحاولة مجددًا."][rawValue]
    }
    var videoActive: String {
        ["All four people are connected.",
         "Alla fyra är anslutna.",
         "Les quatre personnes sont connectées.",
         "الأشخاص الأربعة متصلون."][rawValue]
    }
    var videoEnded: String {
        ["The call has ended.",
         "Samtalet har avslutats.",
         "L’appel est terminé.",
         "انتهت المكالمة."][rawValue]
    }
    var videoYou: String {
        ["You",
         "Du",
         "Vous",
         "أنت"][rawValue]
    }
    var videoParticipant: String {
        ["Participant",
         "Deltagare",
         "Participant",
         "المشارك"][rawValue]
    }
    var videoWali: String {
        ["Wali",
         "Wali",
         "Wali",
         "الولي"][rawValue]
    }
    var videoTitle: String {
        ["Supervised video",
         "Övervakat videosamtal",
         "Appel vidéo supervisé",
         "مكالمة فيديو بإشراف الوليّين"][rawValue]
    }
}
