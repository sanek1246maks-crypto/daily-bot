window.DATA = window.DATA || {};

// Темы видео: y — ID ролика на YouTube, t — название, c — канал (пусто, если не подтверждён), l — язык: ru | uk | en.
window.DATA.videos = {

  // Разминка
  'warmup': [
    {y:'yg6rHVcwfPQ', t:'Упражнения для голоса. Расслабляющая разминка', c:'', l:'ru'},
    {y:'EdbAl7PJlxg', t:'Physical Vocal Warmup: Stretch & Release the Neck, Jaw, Tongue & Larynx', c:'', l:'en'}
  ],

  // Осанка
  'posture-basics': [
    {y:'UkWAPzOMI2g', t:'Осанка. Сидеть криво опасно? Какие нужны упражнения?', c:'Антон Епифанов', l:'ru'},
    {y:'OyK0oE5rwFY', t:'The benefits of good posture — Murat Dalkilinç', c:'TED-Ed', l:'en'}
  ],
  'chin-tuck': [
    {y:'Mtw5H4VyhjE', t:'Ретракция головы сидя/стоя у вертикальной опоры и без (втягивание головы)', c:'', l:'ru'},
    {y:'7rnlAVhAK-8', t:'Chin Tucks Sitting — Ask Doctor Jo', c:'AskDoctorJo', l:'en'}
  ],
  'wall-angel': [
    {y:'tsW1YoYDa4s', t:'Упражнение для осанки и мышц спины. «Ангел» у стены', c:'', l:'ru'},
    {y:'CwoPzrBDfpk', t:'Wall Angels — Posture Exercise', c:'', l:'en'}
  ],
  'cat-cow': [
    {y:'z1qZGyqcktw', t:'Упражнение «Кошка». Безопасная техника выполнения', c:'', l:'ru'},
    {y:'1Y0YjXS9sKI', t:'How to Do a Cat Cow Stretch: A Guide from Physical Therapists', c:'', l:'en'}
  ],
  'thoracic': [
    {y:'SHQ7FG5hy_4', t:'Подвижность позвоночника. Разгибание грудного отдела', c:'', l:'ru'},
    {y:'ukf2c64njow', t:'Three Exercises to Enhance Mid Back (Thoracic) Mobility with Doula Riley, PT, DPT, ATC', c:'', l:'en'}
  ],
  'core': [
    {y:'w3d8lKDXUVs', t:'ЛФК упражнение «Мёртвый жук». Техника выполнения, кому и зачем делать', c:'', l:'ru'},
    {y:'P8YiZO3OGjk', t:'The McGill Big 3: Full Breakdown with Brian Carroll', c:'', l:'en'}
  ],
  'neck-stretch': [
    {y:'C6HlSgRS1M8', t:'Комплекс упражнений для расслабления мышц шеи', c:'', l:'ru'},
    {y:'d80gdxLZtcE', t:'Stretching Levator Scapulae & Upper Fibers of Trapezius — Kyle Crosby PT', c:'', l:'en'}
  ],
  'sit-right': [
    {y:'MNNSvj1OS4s', t:'Как правильно сидеть за компьютером? Секреты идеальной осанки', c:'', l:'ru'},
    {y:'MifB2Nu_lFQ', t:'How to position your office chair in 90 seconds!', c:'', l:'en'}
  ],

  // Дыхание
  'breath-ribs': [
    {y:'J7mBVlFS0jY', t:'Дыхание смешанное диафрагмально-реберное', c:'', l:'ru'},
    {y:'8Zkxgjp70j4', t:'Техника речи и правильное дыхание. Искусство речи', c:'VideoForMe', l:'ru'}
  ],
  'breath-belly': [
    {y:'i31cZ1M_6Uk', t:'Диафрагмальное дыхание. Как правильно дышать?', c:'', l:'ru'},
    {y:'8gO0NC8VoIA', t:'Diaphragmatic Breathing', c:'', l:'en'}
  ],
  'breath-box': [
    {y:'1PgJPNeF1Jc', t:'Техніка «Квадратне дихання» для швидкого заспокоєння', c:'', l:'uk'},
    {y:'S0K5D8UlggU', t:'Дыхательная техника «Квадрат» — дышим по квадрату', c:'', l:'ru'},
    {y:'EiLMb26MpjU', t:'Box Breathing Timer: 4-4-4-4', c:'', l:'en'}
  ],
  'breath-slow': [
    {y:'hsZZHEKcmro', t:'Как быстро успокоиться. Диафрагмальное дыхание против тревоги и стресса', c:'', l:'ru'},
    {y:'no2Fznj6rcY', t:'4-6 Breathing Technique to Calm Your Nervous System', c:'', l:'en'}
  ],

  // Голос
  'sss': [
    {y:'uw5O9cUNH3Y', t:'Техника речи: поставленный голос и опора дыхания', c:'', l:'ru'},
    {y:'YgiKGKXpRFs', t:'Breathing SSS Vocal Exercise', c:'', l:'en'}
  ],
  'hum': [
    {y:'c4TxnQxCYtc', t:'Включаем грудной и головной резонаторы голоса', c:'', l:'ru'},
    {y:'wlqWzHAfSmc', t:'Voice exercises — Hmmm', c:'', l:'en'}
  ],
  'trill': [
    {y:'_Yw3RWUbO5Y', t:'Трель губами: техника, типичные ошибки', c:'', l:'ru'},
    {y:'SzWGZWymCrA', t:'Упражнения с трубочкой: голос чистый, «уйти с горла»', c:'', l:'ru'}
  ],
  'vfe': [
    {y:'uM2TLN7nQW0', t:'Vocal Function Exercises — показывает сам Джозеф Стемпл', c:'', l:'en'},
    {y:'_v2xYMHjxEQ', t:'Vocal Function Exercises — логопед для взрослых', c:'', l:'en'}
  ],
  'pitch': [
    {y:'oxZTyppHHJ0', t:'Что такое примарный тон. Упражнения на освобождение голоса. Андрей Борисов', c:'', l:'ru'},
    {y:'dz2-9jNn4TU', t:'Find Your Natural Speaking Pitch', c:'', l:'en'},
    {y:'enJXK36X_yg', t:'Finding Your Ideal Pitch Range', c:'', l:'en'}
  ],

  // Дикция и речь
  'articulation': [
    {y:'IUcelmSU5ZI', t:'Артикуляционная гимнастика для взрослых', c:'', l:'ru'},
    {y:'StK9TlMAeSc', t:'Артикуляционная гимнастика. Упражнения для дикции, голоса. Как снять зажимы и улучшить дикцию', c:'', l:'ru'}
  ],
  'syll': [
    {y:'BmtYgbT_E1w', t:'Сценическая речь. Дикция. Урок 4', c:'', l:'ru'},
    {y:'t8oHeAxDwT8', t:'Сценическая речь. Отработка согласных звуков', c:'', l:'ru'}
  ],
  'twisters': [
    {y:'GjIQ4u7_wZc', t:'Как правильно работать со скороговорками', c:'', l:'ru'},
    {y:'bYSU2UbVC5U', t:'Скороговорки. Искусство речи', c:'', l:'ru'}
  ],
  'stress': [
    {y:'C4ImV7nR5ik', t:'Слова, в ударении которых часто ошибаются', c:'', l:'ru'},
    {y:'9AqHETKlYNw', t:'Лагідна українізація: як правильно ставити наголоси', c:'', l:'uk'}
  ],
  'intonation': [
    {y:'ODwuEWZQIz8', t:'Как правильно расставить логические ударения', c:'', l:'ru'},
    {y:'JAKw-_s1T90', t:'Falling or Rising Intonation', c:'', l:'en'}
  ],
  'markup': [
    {y:'uqwHRPVCiqE', t:'«Старая школа». Логика речи: пауза', c:'', l:'ru'},
    {y:'lyca2Dw6Jxk', t:'Marking Up Scripts for Voice Over', c:'', l:'en'}
  ],
  'mic': [
    {y:'I_UHEf_H0jU', t:'Диктор и микрофон. Техника работы', c:'', l:'ru'},
    {y:'QTaYtWjT2Bo', t:'Microphone Technique for Voice Over', c:'', l:'en'}
  ],
  'news': [
    {y:'VZU1sx1Kdpg', t:'Школа журналистики: как читать с телесуфлёра — BBC Academy', c:'', l:'ru'},
    {y:'O3BqluVM_7c', t:'Anchoring and Teleprompters 101', c:'', l:'en'}
  ],

  // Импровизация и истории
  'improv-basics': [
    {y:'AUlndD7ev-M', t:'10 базових правил імпровізації. Імпровізація для сцени, роботи та життя', c:'', l:'uk'},
    {y:'uXXLTD3ERRQ', t:'Урок 18. Импровизация. Упражнения', c:'', l:'ru'},
    {y:'fr7jw8S6zqc', t:'Applying Improvisation: The Power of «Yes And» — Paul Z Jackson at TEDxLSE', c:'TEDx Talks', l:'en'}
  ],
  'improv-word': [
    {y:'Pj0HKnhgjTM', t:'Словесная импровизация. Три упражнения «Монологи»', c:'', l:'ru'},
    {y:'HAnw168huqA', t:'Think Fast, Talk Smart: Communication Techniques', c:'Stanford Graduate School of Business', l:'en'}
  ],
  'storytelling': [
    {y:'b-EeTvMsjTk', t:'Как сочинять истории? Сторителлинг на примере Pixar', c:'', l:'ru'},
    {y:'w75JlA4vHE8', t:'Сторителлинг / Структура хорошей истории', c:'', l:'ru'},
    {y:'KxDwieKpawg', t:'Andrew Stanton: The clues to a great story', c:'TED', l:'en'}
  ],

  // Общение
  'fillers': [
    {y:'oYnNrjv9wrc', t:'Как бороться со словами-паразитами и звуками-паразитами', c:'Говори с Леонидом Смеховым', l:'ru'},
    {y:'7DoCXRi_0HE', t:'Toastmasters Tips — Filler Words & Pausing', c:'', l:'en'}
  ],
  'pauses': [
    {y:'EmsTVSYcfHk', t:'Техника выразительной речи. Анна Бруссер', c:'', l:'ru'},
    {y:'N-ONtCNC_gU', t:'Аркона. Паузи у мовленні. Випуск 2', c:'', l:'uk'}
  ],
  'smalltalk': [
    {y:'MfCzGwkZ4Pk', t:'Як за допомогою маленької розмови досягти успіху — експерт з етикету Юлія Юдіна', c:'', l:'uk'},
    {y:'r-VHYjtC5dI', t:'Техника Small Talk: как вести разговор и расположить к себе собеседника', c:'', l:'ru'},
    {y:'F4Zu5ZZAG7I', t:'7 Ways to Make a Conversation With Anyone', c:'TEDx Talks', l:'en'}
  ],
  'listening': [
    {y:'iL5t7k8aq9Q', t:'Юлия Гиппенрейтер о методе активного слушания', c:'', l:'ru'},
    {y:'cSohjlYQI2A', t:'Julian Treasure: 5 ways to listen better', c:'TED', l:'en'}
  ],
  'questions': [
    {y:'-pOlCOg-bzc', t:'Искусство спрашивать. Алексей Осипенко / как правильно задавать вопросы', c:'', l:'ru'},
    {y:'R1vskiVDwl4', t:'Celeste Headlee: 10 ways to have a better conversation', c:'TED', l:'en'}
  ],
  'body-language': [
    {y:'mjDbBcIpdME', t:'Жесты: куда девать руки?', c:'Говори с Леонидом Смеховым', l:'ru'},
    {y:'cFLjudWTuGQ', t:'Make Body Language Your Superpower', c:'Stanford Graduate School of Business', l:'en'}
  ],
  'confidence': [
    {y:'zUnIziqbWAI', t:'Страх публичных выступлений. Упражнения и лайфхаки для успешной подготовки выступления', c:'', l:'ru'},
    {y:'K93fMnFKwfI', t:'The science of stage fright (and how to overcome it) — Mikael Cho', c:'TED-Ed', l:'en'}
  ],
  'refuse': [
    {y:'C6EuAPO-VMA', t:'Как научиться отказывать? «Вопросы психологу»', c:'', l:'ru'},
    {y:'IWBoZcP6aOM', t:'How to get comfortable with saying «no»', c:'TEDx Talks', l:'en'}
  ],
  'compliments': [
    {y:'sioRqZ5ipuo', t:'Як правильно говорити компліменти — експерт із етикету Юлія Юдіна', c:'', l:'uk'},
    {y:'cgDCSgOBXcA', t:'The Power of Accepting a Compliment', c:'TEDx Talks', l:'en'}
  ],
  'persuade': [
    {y:'B3p5PpRe0uQ', t:'Теза — Аргумент. Як правильно побудувати лінію аргументації в публічному виступі?', c:'', l:'uk'},
    {y:'cBVqGbHsbKk', t:'«Аргументация: правила, ошибки и уловки». Лекция философа Екатерины Звоновой', c:'', l:'ru'},
    {y:'3klMM9BkW5o', t:'How to use rhetoric to get what you want — Camille A. Langston', c:'TED-Ed', l:'en'}
  ]
};
