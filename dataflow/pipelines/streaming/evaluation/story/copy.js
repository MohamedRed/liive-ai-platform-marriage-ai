const editions = {
  en: {
    language: 'Language', title: 'The last train', format: 'Story format',
    modes: ['Text', 'Illustration', 'Animation'], play: 'Play', pause: 'Pause', replay: 'Replay',
    alt: 'A train approaches Uppsala in the evening snow. Two cups of tea sit by a window.',
    next: 'Continue', back: 'Back', skip: 'Skip story', finish: 'Finish', restart: 'Read again',
    done: 'Which question would you ask each of them now?',
    privacy: 'A fictional story. You can change your mind or stop at any time. Nothing is recorded or scored.',
    pages: [
      ['An unexpected visit', 'In Uppsala, Lina tells her husband Sami that her sister and niece are coming for tea tonight. Sami quietly puts two of the four cups back in the cupboard.',
       'What might each of them be thinking?'],
      ['A change of plans', 'The last train home has been cancelled in the snow. Lina told her sister they could stay until morning. She thought Sami had seen the message.',
       'What would you like to know before suggesting what they could do?'],
      ['A quiet room', 'Sami has just finished a night shift. The only room where he can sleep is also their guest room. He was about to suggest meeting at his parents’ home nearby.',
       'What could they ask each other before deciding together?']
    ]
  },
  sv: {
    language: 'Språk', title: 'Sista tåget', format: 'Berättelsens format',
    modes: ['Text', 'Illustration', 'Animering'], play: 'Spela', pause: 'Pausa', replay: 'Spela igen',
    alt: 'Ett tåg närmar sig Uppsala i kvällens snöfall. Två tekoppar står vid ett fönster.',
    next: 'Fortsätt', back: 'Tillbaka', skip: 'Hoppa över', finish: 'Avsluta', restart: 'Läs igen',
    done: 'Vad skulle du vilja fråga var och en av dem nu?',
    privacy: 'En påhittad berättelse. Du kan ändra dig eller sluta när du vill. Inget sparas eller poängsätts.',
    pages: [
      ['Ett oväntat besök', 'I Uppsala berättar Lina för sin man Sami att hennes syster och systerdotter kommer på te i kväll. Sami ställer tyst tillbaka två av de fyra kopparna i skåpet.',
       'Vad tror du att de tänker på?'],
      ['Ändrade planer', 'Sista tåget hem har ställts in på grund av snön. Lina har sagt till sin syster att de kan stanna över natten. Hon trodde att Sami hade sett meddelandet.',
       'Vad skulle du vilja veta innan du föreslår en lösning?'],
      ['Ett tyst rum', 'Sami har precis gått av sitt nattpass. Det enda rummet där han kan sova är också deras gästrum. Han tänkte föreslå att de skulle träffas hos hans föräldrar som bor i närheten.',
       'Vad kan de fråga varandra innan de bestämmer sig tillsammans?']
    ]
  },
  fr: {
    language: 'Langue', title: 'Le dernier train', format: 'Format du récit',
    modes: ['Texte', 'Illustration', 'Animation'], play: 'Lire', pause: 'Pause', replay: 'Rejouer',
    alt: 'Un train approche d’Uppsala sous la neige à la tombée du jour. Deux tasses de thé sont posées près de la fenêtre.',
    next: 'Continuer', back: 'Retour', skip: 'Passer le récit', finish: 'Terminer', restart: 'Relire',
    done: 'Quelle question aimeriez-vous poser à chacun maintenant ?',
    privacy: 'Ce récit est fictif. Vous pouvez changer d’avis ou arrêter à tout moment. Rien n’est enregistré ni évalué.',
    pages: [
      ['Une visite imprévue', 'À Uppsala, Lina annonce à son mari Sami que sa sœur et sa nièce viennent prendre le thé ce soir. Sans un mot, Sami range deux des quatre tasses dans le placard.',
       'À quoi pensent-ils, chacun de leur côté ?'],
      ['Un changement de programme', 'Le dernier train pour rentrer a été annulé à cause de la neige. Lina a dit à sa sœur qu’elles pouvaient passer la nuit chez eux. Elle pensait que Sami avait vu le message.',
       'Que voudriez-vous savoir avant de leur proposer une solution ?'],
      ['Une pièce au calme', 'Sami vient de finir son service de nuit. La seule pièce où il arrive à dormir est aussi leur chambre d’amis. Il allait proposer de se retrouver chez ses parents, qui habitent tout près.',
       'Que pourraient-ils se demander avant de décider ensemble ?']
    ]
  },
  ar: {
    language: 'اللغة', title: 'القطار الأخير', format: 'طريقة عرض القصة',
    modes: ['نص', 'رسم توضيحي', 'رسوم متحركة'], play: 'تشغيل', pause: 'إيقاف مؤقت', replay: 'إعادة التشغيل',
    alt: 'قطار يقترب من أوبسالا في مساء مثلج، وفنجانا شاي قرب النافذة.',
    next: 'متابعة', back: 'رجوع', skip: 'تخطي القصة', finish: 'إنهاء', restart: 'قراءة من جديد',
    done: 'ما السؤال الذي تود طرحه على كل منهما الآن؟',
    privacy: 'هذه قصة خيالية. يمكنك تغيير رأيك أو التوقف في أي وقت. لا نسجل أي إجابة ولا نعطي درجات.',
    pages: [
      ['زيارة غير متوقعة', 'في أوبسالا، أخبرت لينا زوجها سامي أن أختها وابنة أختها ستأتيان لشرب الشاي هذا المساء. أعاد سامي فنجانين من الفناجين الأربعة إلى الخزانة بصمت.',
       'فيم قد يفكر كل منهما؟'],
      ['تغيّر الخطط', 'أُلغي آخر قطار للعودة إلى المنزل بسبب الثلوج. قالت لينا لأختها إن بإمكانهما المبيت عندهما. كانت تظن أن سامي قد رأى الرسالة.',
       'ما الذي تود معرفته قبل اقتراح حل؟'],
      ['غرفة هادئة', 'أنهى سامي للتو مناوبته الليلية. غرفة الضيوف هي المكان الوحيد الذي يستطيع النوم فيه. وكان على وشك أن يقترح اللقاء في منزل والديه القريب.',
       'ما الذي يمكن أن يسأله كل منهما للآخر قبل اتخاذ قرار مشترك؟']
    ]
  }
};
