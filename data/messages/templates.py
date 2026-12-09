"""Utterance templates for generate_messages.py.

Slots (entity type in brackets; the rest are plain text):
  {PRODUCT}      any surface form of the model, incl. Cyrillic slang ("самбы")       [PRODUCT]
  {PRODUCT_LAT}  Latin forms only (brand + model, or model), for positions where a
                 Russian slang form would need another case                          [PRODUCT]
  {QTY}          number of pairs ("2 пары", "екі жұп", "two pairs")                  [QTY]
  {ORDER}        order number ("100345") or full delivery reference                  [ORDER_ID]
  {CITY}         nominative                                                          [CITY]
  {CITY_TO}      ru "в Астану", kk "Астанаға", en "to Astana" (preposition is not
                 part of the span)                                                   [CITY]
  {CITY_IN}      ru "в Астане", kk "Астанада", en "in Astana"                        [CITY]
  {DATE}         past period for a sales report ("прошлую неделю", "қазан айында")   [DATE]
  {HORIZON}      forecast horizon ("следующую неделю", "келесі аптаға")              [DATE]
  {DDATE}        a future day for a delivery ("завтра", "20 декабря", "жұмаға")      [DATE]
  {SIZE}         EU size; {COLOR} colour; {FOOT} foot length in cm                  (none)

In `mix` templates a slot may name the language of its surface form: {CITY_TO:kk}.
Owner templates carry metadata: target (UNITS/VALUE) and an explicit granularity.
Kazakh and mixed templates are written by a non-native author and are flagged
needs_review in the output.
"""

from __future__ import annotations

# --- customer ------------------------------------------------------------------------------

CUSTOMER: dict[str, dict[str, list[str]]] = {
    "product_availability": {
        "ru": [
            "Есть {PRODUCT} {SIZE} размера?",
            "Здравствуйте, {PRODUCT} в {SIZE} размере есть в наличии?",
            "{PRODUCT} {SIZE} есть?",
            "А {PRODUCT} {SIZE}-го размера остались?",
            "Подскажите, пожалуйста, есть ли {PRODUCT} на {SIZE} размер",
            "Есть в наличии {PRODUCT} размер {SIZE}?",
            "{PRODUCT} {COLOR} {SIZE} размер есть?",
            "у вас есть {PRODUCT}? нужен {SIZE}",
            "Ищу {PRODUCT}, размер {SIZE}. Есть?",
            "{PRODUCT} есть в наличии?",
            "Какие размеры {PRODUCT_LAT} остались?",
        ],
        "kk": [
            "{PRODUCT} {SIZE} размері бар ма?",
            "Сәлеметсіз бе, {PRODUCT} {SIZE} өлшемі бар ма?",
            "{SIZE} размерлі {PRODUCT} бар ма екен?",
            "{PRODUCT} қоймада бар ма? Маған {SIZE} размер керек",
            "{PRODUCT} {COLOR} түсті, {SIZE} размер қалды ма?",
            "Сізде {PRODUCT} бар ма? {SIZE} өлшем керек еді",
            "{PRODUCT} бар ма?",
            "{PRODUCT_LAT} қандай размерлері қалды?",
        ],
        "mix": [
            "{PRODUCT} {SIZE} размер бар ма?",
            "Сәлем, {PRODUCT} есть {SIZE} размер?",
            "{PRODUCT} {SIZE}-ый бар ма, нужно срочно",
            "Здравствуйте, {PRODUCT} бар ма қазір? {SIZE} размер керек",
            "Привет, {SIZE} размерге {PRODUCT} қалды ма?",
            "{PRODUCT} в наличии бар ма?",
            "{PRODUCT_LAT} какие размеры қалды?",
        ],
        "en": [
            "Do you have {PRODUCT_LAT} in size {SIZE}?",
            "Is {PRODUCT_LAT} {SIZE} in stock?",
            "Hi, any {PRODUCT_LAT} left in EU {SIZE}?",
            "Looking for {PRODUCT_LAT}, size {SIZE}. Available?",
            "Do you still have {PRODUCT_LAT}?",
            "{PRODUCT_LAT} {COLOR} size {SIZE} available?",
        ],
    },
    "product_price": {
        "ru": [
            "Сколько стоят {PRODUCT}?",
            "Какая цена на {PRODUCT_LAT}?",
            "{PRODUCT} почём?",
            "Подскажите стоимость {PRODUCT_LAT}",
            "Цена {PRODUCT_LAT} {SIZE} размер?",
            "А сколько сейчас {PRODUCT}? Есть скидка?",
        ],
        "kk": [
            "{PRODUCT} қанша тұрады?",
            "{PRODUCT} бағасы қанша?",
            "{PRODUCT_LAT} неше теңге?",
            "{PRODUCT} бағасын айтып жібересіз бе?",
            "{PRODUCT} қазір қанша? Жеңілдік бар ма?",
        ],
        "mix": [
            "{PRODUCT} сколько стоит, айтыңызшы",
            "{PRODUCT} бағасы какая?",
            "Сәлем, {PRODUCT} цена қанша?",
            "{PRODUCT} почём, скидка бар ма?",
        ],
        "en": [
            "How much are {PRODUCT_LAT}?",
            "What's the price of {PRODUCT_LAT}?",
            "Price for {PRODUCT_LAT} size {SIZE}?",
            "How much do {PRODUCT_LAT} cost now? Any discount?",
        ],
    },
    "place_order": {
        "ru": [
            "Хочу заказать {QTY} {PRODUCT_LAT}, цвет {COLOR}, {SIZE} размер",
            "Оформите, пожалуйста, {PRODUCT}, {COLOR}, размер {SIZE}, {QTY}",
            "Беру {PRODUCT} {COLOR} {SIZE} размера, {QTY}. Доставка {CITY_TO}",
            "Можно заказать {QTY} {PRODUCT_LAT} {SIZE} размера? Цвет {COLOR}, доставка {CITY_TO}",
            "Хочу купить {PRODUCT}, {SIZE}, {COLOR}. Нужно {QTY}",
            "Закажу {PRODUCT_LAT} {COLOR} на {SIZE}, {QTY}, отправьте {CITY_TO}",
        ],
        "kk": [
            "{PRODUCT} {COLOR} түсті, {SIZE} размер, {QTY} алғым келеді",
            "{QTY} {PRODUCT_LAT} тапсырыс беремін, {SIZE} өлшем, түсі {COLOR}",
            "{PRODUCT} {SIZE} размер {COLOR} түсін алайын, {QTY}. {CITY_TO} жеткізіп бересіз бе?",
            "Маған {PRODUCT_LAT} керек: {SIZE} өлшем, {COLOR}, {QTY}. Жеткізу {CITY_TO}",
            "{PRODUCT} алғым келеді, {SIZE} размер, түсі {COLOR}, {QTY}",
        ],
        "mix": [
            "Хочу заказать {PRODUCT} {COLOR:ru} {SIZE} размер, {QTY:ru}, {CITY_TO:kk} жеткізу бар ма?",
            "{PRODUCT} {SIZE} размер {COLOR:kk} түсін алайын, {QTY:ru} нужно",
            "Заказ берейін: {PRODUCT_LAT}, {SIZE}, {COLOR:ru}, {QTY:kk}",
            "{QTY:kk} {PRODUCT_LAT} керек, {SIZE} размер, цвет {COLOR:ru}, доставка {CITY_TO:ru}",
        ],
        "en": [
            "I'd like to order {QTY} of {PRODUCT_LAT}, {COLOR}, size {SIZE}",
            "Can I order {PRODUCT_LAT} in {COLOR}, size {SIZE}? {QTY} please",
            "Please place an order: {PRODUCT_LAT}, {COLOR}, EU {SIZE}, {QTY}. Ship {CITY_TO}",
            "I want to buy {QTY} of {PRODUCT_LAT} size {SIZE} ({COLOR}), delivery {CITY_TO}",
        ],
    },
    "size_advice": {
        "ru": [
            "Какой размер взять, если стопа {FOOT} см?",
            "Подскажите по размерам {PRODUCT_LAT}, маломерят?",
            "У меня {SIZE} размер, {PRODUCT} какой брать?",
            "Есть таблица размеров?",
            "{PRODUCT} большемерят или нет?",
        ],
        "kk": [
            "Табаным {FOOT} см, қай размер аламын?",
            "{PRODUCT} кішілеу ме, әлде өз өлшемімді алайын ба?",
            "Өлшем кестесі бар ма?",
            "Менің өлшемім {SIZE}, {PRODUCT} қайсысын алу керек?",
        ],
        "mix": [
            "Стопа {FOOT} см, қай размер алсам болады?",
            "{PRODUCT} маломерят па?",
            "Размеров таблицасы бар ма?",
            "{SIZE} ношу, {PRODUCT} қай өлшем алайын?",
        ],
        "en": [
            "My foot is {FOOT} cm, what size should I take?",
            "Do {PRODUCT_LAT} run small?",
            "Do you have a size chart?",
            "I wear {SIZE}, which size of {PRODUCT_LAT} should I get?",
        ],
    },
    "payment_question": {
        "ru": [
            "Можно оплатить через Kaspi?",
            "Есть рассрочка?",
            "Можно оплатить при самовывозе?",
            "Как оплатить заказ?",
            "Принимаете наличные?",
        ],
        "kk": [
            "Kaspi арқылы төлеуге бола ма?",
            "Бөліп төлеу бар ма?",
            "Қалай төлеймін?",
            "Қолма-қол ақшамен төлеуге бола ма?",
            "Картамен төлеуге бола ма?",
        ],
        "mix": [
            "Kaspi рассрочка бар ма?",
            "Оплата қалай жасалады?",
            "Наличными төлеуге бола ма?",
            "Рассрочкаға алуға можно?",
        ],
        "en": [
            "Can I pay with Kaspi?",
            "Do you offer installments?",
            "How do I pay for the order?",
            "Do you accept cash on pickup?",
        ],
    },
    "order_status": {
        "ru": [
            "Где мой заказ {ORDER}?",
            "Какой статус заказа {ORDER}?",
            "Подскажите по заказу {ORDER}, он подтверждён?",
            "Заказ {ORDER}, что с ним?",
            "Я оформлял заказ {ORDER}, он принят?",
            "Можно узнать статус заказа номер {ORDER}?",
        ],
        "kk": [
            "{ORDER} тапсырысым қайда?",
            "{ORDER} тапсырыстың статусы қандай?",
            "Тапсырыс нөмірі {ORDER}, қабылданды ма?",
            "Менің {ORDER} заказым қайда жүр?",
            "{ORDER} тапсырыс расталды ма?",
        ],
        "mix": [
            "Заказ {ORDER} қайда?",
            "{ORDER} заказ статус қандай?",
            "Тапсырыс {ORDER}, он подтвердился ма?",
            "Мой заказ {ORDER} қабылданды ма?",
        ],
        "en": [
            "Where is my order {ORDER}?",
            "What's the status of order {ORDER}?",
            "Has order {ORDER} been confirmed?",
            "Any update on order {ORDER}?",
        ],
    },
    "delivery_status": {
        "ru": [
            "Когда приедет заказ {ORDER}?",
            "Заказ {ORDER} уже отправили?",
            "Где сейчас посылка по заказу {ORDER}?",
            "Дайте трек-номер по заказу {ORDER}",
            "Курьер когда будет? Заказ {ORDER}",
        ],
        "kk": [
            "{ORDER} тапсырысым қашан келеді?",
            "{ORDER} заказ жіберілді ме?",
            "{ORDER} тапсырыстың трек-нөмірін беріңізші",
            "Курьер қашан келеді? Тапсырыс {ORDER}",
            "Сәлеметсіз бе, {ORDER} посылкам қайда жүр?",
        ],
        "mix": [
            "Заказ {ORDER} қашан келеді?",
            "{ORDER} жіберілді ме уже?",
            "Курьер когда келеді, заказ {ORDER}",
            "Трек номер беріңізші, заказ {ORDER}",
        ],
        "en": [
            "When will order {ORDER} arrive?",
            "Has order {ORDER} shipped yet?",
            "Can I get the tracking number for order {ORDER}?",
            "Where is the courier with order {ORDER}?",
        ],
    },
    "delivery_info": {
        "ru": [
            "Сколько стоит доставка {CITY_TO}?",
            "Доставляете {CITY_TO}?",
            "Сколько дней идёт доставка {CITY_TO}?",
            "Есть самовывоз {CITY_IN}?",
            "Доставка {CITY_TO} бесплатная?",
        ],
        "kk": [
            "{CITY_TO} жеткізу қанша тұрады?",
            "{CITY_TO} жеткізесіздер ме?",
            "{CITY_TO} неше күнде жетеді?",
            "{CITY_IN} өзім алып кетуге бола ма?",
            "{CITY_TO} жеткізу тегін бе?",
        ],
        "mix": [
            "Доставка {CITY_TO:kk} қанша?",
            "{CITY_TO:ru} доставка бар ма?",
            "{CITY_TO:kk} сколько дней идёт?",
            "Самовывоз {CITY_IN:ru} бар ма?",
        ],
        "en": [
            "How much is delivery {CITY_TO}?",
            "Do you ship {CITY_TO}?",
            "How long does delivery {CITY_TO} take?",
            "Can I pick up {CITY_IN}?",
        ],
    },
    "return_request": {
        "ru": [
            "Хочу вернуть {PRODUCT}, не подошли",
            "Как оформить возврат по заказу {ORDER}?",
            "Хочу вернуть заказ {ORDER}, верните деньги",
            "Можно вернуть кроссовки? Заказ {ORDER}",
            "Верните деньги за {PRODUCT}, они мне не нужны",
        ],
        "kk": [
            "{PRODUCT} қайтарғым келеді, сәйкес келмеді",
            "{ORDER} тапсырысты қайтаруға бола ма?",
            "Ақшамды қайтарыңызшы, тапсырыс {ORDER}",
            "Кроссовкаларды қайтарсам бола ма? Заказ {ORDER}",
        ],
        "mix": [
            "Возврат жасағым келеді, заказ {ORDER}",
            "{PRODUCT} қайтарайын деп едім, не подошли",
            "Деньги қайтарасыздар ма? Заказ {ORDER}",
        ],
        "en": [
            "I want to return {PRODUCT_LAT}, they don't fit",
            "How do I return order {ORDER}?",
            "Please refund order {ORDER}",
        ],
    },
    "exchange_request": {
        "ru": [
            "Хочу обменять {PRODUCT} на {SIZE} размер",
            "Можно поменять размер? Заказ {ORDER}, нужен {SIZE}",
            "Маломерят, хочу обменять на размер больше, заказ {ORDER}",
            "Поменяйте {PRODUCT_LAT} на {SIZE}-й",
        ],
        "kk": [
            "{PRODUCT} {SIZE} размерге ауыстырғым келеді",
            "Өлшемін ауыстыруға бола ма? Тапсырыс {ORDER}, {SIZE} керек",
            "Кішкене болып қалды, бір размер үлкеніне ауыстырайын, заказ {ORDER}",
        ],
        "mix": [
            "{PRODUCT} обмен жасауға бола ма, {SIZE} размерге?",
            "Заказ {ORDER}, размер ауыстыру керек, на {SIZE}",
        ],
        "en": [
            "I'd like to exchange {PRODUCT_LAT} for size {SIZE}",
            "Can I swap the size on order {ORDER}? I need {SIZE}",
        ],
    },
    "complaint": {
        "ru": [
            "Привезли не тот цвет, заказ {ORDER}",
            "Курьер опоздал на три часа, это безобразие",
            "Кроссовки пришли с браком, отклеилась подошва",
            "Заказ {ORDER} пришёл не того размера",
            "Очень недоволен обслуживанием",
        ],
        "kk": [
            "Басқа түсін әкеліпсіздер, тапсырыс {ORDER}",
            "Курьер үш сағатқа кешікті",
            "Кроссовка ақаумен келді, табаны ажырап кетті",
            "{ORDER} заказ басқа размермен келді",
        ],
        "mix": [
            "Привезли басқа түс, заказ {ORDER}",
            "Курьер кешікті, это вообще нормально?",
            "Брак келді, табаны отклеился",
        ],
        "en": [
            "You sent the wrong colour, order {ORDER}",
            "The sole came off after two days",
            "The courier was three hours late",
        ],
    },
    "change_order": {
        "ru": [
            "Поменяйте адрес доставки по заказу {ORDER}, теперь {CITY_TO}",
            "Можно перенести доставку заказа {ORDER} на {DDATE}?",
            "Отмените заказ {ORDER}",
            "Хочу изменить размер в заказе {ORDER} на {SIZE}",
        ],
        "kk": [
            "{ORDER} тапсырыстың мекенжайын өзгертіңізші, енді {CITY_TO}",
            "{ORDER} заказды {DDATE} ауыстыруға бола ма?",
            "{ORDER} тапсырысты болдырмаңызшы",
            "{ORDER} заказдағы өлшемді {SIZE} размерге ауыстырыңызшы",
        ],
        "mix": [
            "Заказ {ORDER} отмените, керек емес",
            "Перенесите доставку {ORDER} на {DDATE:ru}, үйде болмаймын",
            "{ORDER} заказ адресін өзгерту керек, доставка {CITY_TO:ru}",
        ],
        "en": [
            "Please cancel order {ORDER}",
            "Can you change the delivery address for order {ORDER}? Ship {CITY_TO} instead",
            "Can you reschedule order {ORDER} for {DDATE}?",
        ],
    },
    "talk_to_human": {
        "ru": [
            "Позовите менеджера",
            "Можно поговорить с живым человеком?",
            "Соедините с оператором",
            "Хочу пообщаться с человеком, не с ботом",
        ],
        "kk": [
            "Менеджерді шақырыңызшы",
            "Тірі адаммен сөйлессем бола ма?",
            "Операторға қосыңызшы",
            "Ботпен емес, адаммен сөйлескім келеді",
        ],
        "mix": [
            "Менеджер бар ма? Позовите",
            "Оператор керек, срочно",
            "Живой адаммен сөйлесейін",
        ],
        "en": [
            "Can I talk to a human?",
            "Connect me to an operator please",
            "I want to speak to a manager",
        ],
    },
    "out_of_scope": {
        "ru": [
            "Какая погода {CITY_IN}?",
            "Расскажи анекдот",
            "Сколько стоит айфон 16?",
            "Как приготовить бешбармак?",
            "Посоветуй фильм на вечер",
        ],
        "kk": [
            "{CITY_IN} ауа райы қандай?",
            "Анекдот айтып берші",
            "Бешбармақ қалай жасайды?",
            "Кешке қандай фильм көрейін?",
        ],
        "mix": [
            "{CITY_IN:kk} погода қандай?",
            "Анекдот расскажи, скучно ғой",
            "Фильм посоветуйте, кешке көретін",
        ],
        "en": [
            "What's the weather {CITY_IN}?",
            "Tell me a joke",
            "How do I cook plov?",
        ],
    },
}

# --- owner ---------------------------------------------------------------------------------
# (template, meta). meta: target UNITS|VALUE, granularity DAY|WEEK|MONTH (else from period),
# topic/channel for posts.

OWNER: dict[str, dict[str, list[tuple[str, dict[str, str]]]]] = {
    "sales_report": {
        "ru": [
            ("Сколько продали {DATE}?", {"target": "UNITS"}),
            ("Какая выручка {DATE}?", {"target": "VALUE"}),
            ("Покажи продажи {DATE} по дням", {"target": "UNITS", "granularity": "DAY"}),
            ("Сколько пар {PRODUCT_LAT} продали {DATE}?", {"target": "UNITS"}),
            ("Выручка по {PRODUCT_LAT} {DATE}?", {"target": "VALUE"}),
            ("Отчёт по продажам {DATE}", {"target": "UNITS"}),
            ("Сколько заработали {DATE}?", {"target": "VALUE"}),
            ("Продажи {DATE} по неделям покажи", {"target": "UNITS", "granularity": "WEEK"}),
        ],
        "kk": [
            ("{DATE} қанша сатылды?", {"target": "UNITS"}),
            ("{DATE} түсім қанша болды?", {"target": "VALUE"}),
            ("{DATE} сатылымды күндер бойынша көрсет", {"target": "UNITS", "granularity": "DAY"}),
            ("{DATE} {PRODUCT_LAT} неше жұп сатылды?", {"target": "UNITS"}),
            ("{DATE} {PRODUCT_LAT} бойынша түсім қанша?", {"target": "VALUE"}),
            ("{DATE} сату есебін көрсетші", {"target": "UNITS"}),
            ("{DATE} қанша ақша таптық?", {"target": "VALUE"}),
        ],
        "mix": [
            ("{DATE:kk} сколько продали?", {"target": "UNITS"}),
            ("Выручка {DATE:kk} қанша болды?", {"target": "VALUE"}),
            ("{DATE:ru} қанша сатылды?", {"target": "UNITS"}),
            ("{PRODUCT_LAT} {DATE:kk} сколько пар ушло?", {"target": "UNITS"}),
            ("Продажи {DATE:ru} көрсетші по дням", {"target": "UNITS", "granularity": "DAY"}),
        ],
        "en": [
            ("How many pairs did we sell {DATE}?", {"target": "UNITS"}),
            ("What was revenue {DATE}?", {"target": "VALUE"}),
            ("Show sales {DATE} by day", {"target": "UNITS", "granularity": "DAY"}),
            ("How many {PRODUCT_LAT} did we sell {DATE}?", {"target": "UNITS"}),
            ("Revenue for {PRODUCT_LAT} {DATE}?", {"target": "VALUE"}),
        ],
    },
    "sales_forecast": {
        "ru": [
            ("Сколько продадим {HORIZON}?", {"target": "UNITS"}),
            ("Сделай прогноз продаж {HORIZON}", {"target": "UNITS"}),
            ("Прогноз по {PRODUCT_LAT} {HORIZON}", {"target": "UNITS"}),
            ("Какую выручку ждать {HORIZON}?", {"target": "VALUE"}),
            ("Сколько пар {PRODUCT_LAT} уйдёт {HORIZON}?", {"target": "UNITS"}),
        ],
        "kk": [
            ("{HORIZON} қанша сатамыз?", {"target": "UNITS"}),
            ("{HORIZON} сатылым болжамын жаса", {"target": "UNITS"}),
            ("{PRODUCT_LAT} бойынша {HORIZON} болжам", {"target": "UNITS"}),
            ("{HORIZON} қанша түсім күтеміз?", {"target": "VALUE"}),
        ],
        "mix": [
            ("Прогноз {HORIZON:kk} жасап берші", {"target": "UNITS"}),
            ("{HORIZON:kk} сколько продадим?", {"target": "UNITS"}),
            ("{PRODUCT_LAT} {HORIZON:ru} прогноз керек", {"target": "UNITS"}),
        ],
        "en": [
            ("How many pairs will we sell {HORIZON}?", {"target": "UNITS"}),
            ("Forecast sales {HORIZON}", {"target": "UNITS"}),
            ("Forecast for {PRODUCT_LAT} {HORIZON}", {"target": "UNITS"}),
            ("What revenue should we expect {HORIZON}?", {"target": "VALUE"}),
        ],
    },
    "draft_post": {
        "ru": [
            ("Подготовь пост про новинки", {"topic": "new_arrivals"}),
            ("Напиши пост для инстаграма про {PRODUCT_LAT}", {"topic": "product", "channel": "instagram"}),
            ("Сделай анонс распродажи на Black Friday", {"topic": "promotion"}),
            ("Нужен пост в телеграм про поступление {PRODUCT_LAT}", {"topic": "restock", "channel": "telegram"}),
            ("Напиши сторис про скидки на {PRODUCT_LAT}", {"topic": "promotion", "channel": "instagram"}),
        ],
        "kk": [
            ("Жаңа тауарлар туралы пост дайында", {"topic": "new_arrivals"}),
            ("{PRODUCT_LAT} туралы инстаграмға пост жазып бер", {"topic": "product", "channel": "instagram"}),
            ("Black Friday жеңілдіктері туралы хабарландыру жаса", {"topic": "promotion"}),
            ("Телеграмға {PRODUCT_LAT} келгені туралы пост керек", {"topic": "restock", "channel": "telegram"}),
        ],
        "mix": [
            ("{PRODUCT_LAT} туралы пост напиши для инсты", {"topic": "product", "channel": "instagram"}),
            ("Новинки туралы пост дайындап бер", {"topic": "new_arrivals"}),
            ("Black Friday скидки туралы пост керек", {"topic": "promotion"}),
        ],
        "en": [
            ("Draft a post about new arrivals", {"topic": "new_arrivals"}),
            ("Write an Instagram post about {PRODUCT_LAT}", {"topic": "product", "channel": "instagram"}),
            ("Prepare a Telegram post announcing the {PRODUCT_LAT} restock", {"topic": "restock", "channel": "telegram"}),
        ],
    },
    "out_of_scope": {
        "ru": [
            ("Напомни купить хлеб", {}),
            ("Какой курс доллара сегодня?", {}),
            ("Напиши стих маме на день рождения", {}),
        ],
        "kk": [
            ("Нан сатып алуды есіме сал", {}),
            ("Бүгін доллар бағамы қандай?", {}),
            ("Анама туған күнге өлең жазып берші", {}),
        ],
        "mix": [
            ("Доллар курсы қандай сегодня?", {}),
            ("Стих жазып берші маме на день рождения", {}),
        ],
        "en": [
            ("What's the dollar exchange rate today?", {}),
            ("Write a birthday poem for my mom", {}),
        ],
    },
}

JOINERS: dict[str, list[str]] = {
    "ru": [" И ещё: ", ". Также ", ". И вопрос: ", "\n"],
    "kk": [" Және ", ". Тағы бір сұрақ: ", ". Сосын ", "\n"],
    "en": [" Also, ", ". And ", ". One more thing: ", "\n"],
    "mix": [" И ещё: ", ". Тағы бір сұрақ: ", ". Сосын ", "\n"],
}

GREETINGS: dict[str, list[str]] = {
    "ru": ["Здравствуйте! ", "Добрый день. ", "Привет) ", "Здрасте, "],
    "kk": ["Сәлеметсіз бе! ", "Сәлем, ", "Қайырлы күн! "],
    "en": ["Hi! ", "Hello, ", "Good afternoon. "],
    "mix": ["Сәлем, ", "Салам, ", "Здравствуйте, ", "Сәлеметсіз бе, "],
}
