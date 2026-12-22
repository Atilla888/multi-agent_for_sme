import { defineMessages } from "../define";

/**
 * Needs attention: conversations where the assistant stopped and a person should answer the
 * customer, and orders waiting for a decision. `reasons`, `yesterday` and `order` are also used by the Overview preview.
 */
export const escalations = defineMessages({
  en: {
    title: "Needs review",
    listLabel: "Conversations that need a person",
    unnamed: "Customer",
    noMessages: "No messages yet",
    reply: "Reply to customer",
    conversations: "Conversations",
    orders: "Orders",
    orderNumber: "Order No. {number}",
    orderDate: "Order of {date}",
    openOrder: "Open order",
    allOrders: "{count, plural, one {Open the order} other {All # orders}}",
    when: { today: "today at {time}", yesterday: "yesterday at {time}", date: "{date}, {time}" },
    channels: { TELEGRAM: "Telegram", WHATSAPP: "WhatsApp", INSTAGRAM: "Instagram", WEB: "Website chat" },
    empty: {
      title: "Nothing needs your attention right now",
      description: "Conversations where the assistant needs a person's help, and orders to confirm or cancel, show up here.",
    },
    unavailable: { title: "The list could not be loaded", description: "Refresh the page in a minute." },
    yesterday: "Yesterday",
    order: "Order {orderId}",
    reasons: {
      reservationDecision: "Stock reservation needs a decision",
      orderChangeBlocked: "Order change is not allowed",
      stockNotReserved: "Stock could not be reserved",
    },
  },
  ru: {
    title: "Требует внимания",
    listLabel: "Диалоги, где нужен человек",
    unnamed: "Покупатель",
    noMessages: "Сообщений пока нет",
    reply: "Ответить клиенту",
    conversations: "Диалоги",
    orders: "Заказы",
    orderNumber: "Заказ № {number}",
    orderDate: "Заказ от {date}",
    openOrder: "Открыть заказ",
    allOrders: "{count, plural, one {Все # заказ} few {Все # заказа} many {Все # заказов} other {Все # заказа}}",
    when: { today: "сегодня в {time}", yesterday: "вчера в {time}", date: "{date}, {time}" },
    channels: { TELEGRAM: "Telegram", WHATSAPP: "WhatsApp", INSTAGRAM: "Instagram", WEB: "Чат на сайте" },
    empty: {
      title: "Пока ничего не требует вашего внимания",
      description: "Сюда попадают диалоги, где ассистенту нужна помощь человека, и заказы, которые нужно подтвердить или отменить.",
    },
    unavailable: { title: "Не удалось загрузить список", description: "Обновите страницу через минуту." },
    yesterday: "Вчера",
    order: "Заказ {orderId}",
    reasons: {
      reservationDecision: "Нужно решение по резерву товара",
      orderChangeBlocked: "Изменение заказа запрещено",
      stockNotReserved: "Не удалось зарезервировать товар",
    },
  },
  kk: {
    title: "Қарау керек",
    listLabel: "Адам керек диалогтар",
    unnamed: "Сатып алушы",
    noMessages: "Әзірге хабарлама жоқ",
    reply: "Клиентке жауап беру",
    conversations: "Диалогтар",
    orders: "Тапсырыстар",
    orderNumber: "№ {number} тапсырыс",
    orderDate: "{date} тапсырысы",
    openOrder: "Тапсырысты ашу",
    allOrders: "{count, plural, other {Барлық # тапсырыс}}",
    when: { today: "бүгін {time}", yesterday: "кеше {time}", date: "{date}, {time}" },
    channels: { TELEGRAM: "Telegram", WHATSAPP: "WhatsApp", INSTAGRAM: "Instagram", WEB: "Сайттағы чат" },
    empty: {
      title: "Әзірге назарыңызды қажет ететін ештеңе жоқ",
      description: "Мұнда ассистентке адамның көмегі керек диалогтар және растау не бас тарту керек тапсырыстар түседі.",
    },
    unavailable: { title: "Тізімді жүктеу мүмкін болмады", description: "Бір минуттан кейін бетті жаңартыңыз." },
    yesterday: "Кеше",
    order: "Тапсырыс {orderId}",
    reasons: {
      reservationDecision: "Тауар резерві бойынша шешім керек",
      orderChangeBlocked: "Тапсырысты өзгертуге тыйым салынған",
      stockNotReserved: "Тауарды резервтеу мүмкін болмады",
    },
  },
});
