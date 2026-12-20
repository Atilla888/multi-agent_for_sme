import { defineMessages } from "../define";

/**
 * Needs attention: conversations where the assistant stopped and a person should answer the
 * customer. `reasons`, `yesterday` and `order` are also used by the Overview preview.
 */
export const escalations = defineMessages({
  en: {
    title: "Needs review",
    listLabel: "Conversations that need a person",
    unnamed: "Customer",
    noMessages: "No messages yet",
    reply: "Reply to customer",
    when: { today: "today at {time}", yesterday: "yesterday at {time}", date: "{date}, {time}" },
    channels: { TELEGRAM: "Telegram", WHATSAPP: "WhatsApp", INSTAGRAM: "Instagram", WEB: "Website chat" },
    empty: {
      title: "Nothing needs your attention right now",
      description: "Conversations where the assistant needs a person's help show up here.",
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
    when: { today: "сегодня в {time}", yesterday: "вчера в {time}", date: "{date}, {time}" },
    channels: { TELEGRAM: "Telegram", WHATSAPP: "WhatsApp", INSTAGRAM: "Instagram", WEB: "Чат на сайте" },
    empty: {
      title: "Пока ничего не требует вашего внимания",
      description: "Сюда попадают диалоги, где ассистенту нужна помощь человека.",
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
    when: { today: "бүгін {time}", yesterday: "кеше {time}", date: "{date}, {time}" },
    channels: { TELEGRAM: "Telegram", WHATSAPP: "WhatsApp", INSTAGRAM: "Instagram", WEB: "Сайттағы чат" },
    empty: {
      title: "Әзірге назарыңызды қажет ететін ештеңе жоқ",
      description: "Мұнда ассистентке адамның көмегі керек болған диалогтар түседі.",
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
