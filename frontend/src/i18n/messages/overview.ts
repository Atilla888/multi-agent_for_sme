import { defineMessages } from "../define";

/** Home: setup steps, what needs the owner, a sales snapshot and the latest orders. */
export const overview = defineMessages({
  en: {
    title: "Home",
    setup: {
      title: "Getting started",
      ready: "Your assistant is set up and answering customers.",
      products: { title: "Upload your products and stock", done: "{products} products, {inStock} in stock", action: "Upload a table" },
      rules: { title: "Answer customers’ common questions", done: "{answered} of {questions} answered", action: "Answer the questions" },
      channel: { title: "Connect a messenger", done: "A messenger is connected", todo: "Telegram, WhatsApp or Instagram — so the assistant starts answering", action: "Connect" },
    },
    attention: { title: "Needs your attention", empty: "Nothing needs your attention right now.", conversations: "Conversations", orders: "Orders", open: "Open the list", allOrders: "{count, plural, one {Open the order} other {All # orders}}", number: "No. {number}", noText: "No message text", customer: "Customer" },
    sales: { title: "Sales", period: "{from} – {to}", revenue: "Revenue", units: "Items sold", open: "Open reports", empty: "No sales yet. Upload a sales history to see charts." },
    orders: { title: "Latest orders", viewAll: "All orders", empty: "No orders yet.", noCustomer: "Customer not named" },
    status: { CREATED: "New", CONFIRMED: "Confirmed", NEEDS_ATTENTION: "Needs a person", CANCELLED: "Cancelled" },
    unavailable: { title: "We couldn’t load your shop’s data", description: "Nothing has been lost. Refresh the page in a minute." },
  },
  ru: {
    title: "Главная",
    setup: {
      title: "С чего начать",
      ready: "Ассистент настроен и отвечает покупателям.",
      products: { title: "Загрузите товары и наличие", done: "{products} товаров, {inStock} в наличии", action: "Загрузить таблицу" },
      rules: { title: "Ответьте на частые вопросы покупателей", done: "Отвечено {answered} из {questions}", action: "Ответить на вопросы" },
      channel: { title: "Подключите мессенджер", done: "Мессенджер подключён", todo: "Telegram, WhatsApp или Instagram — чтобы ассистент начал отвечать", action: "Подключить" },
    },
    attention: { title: "Требует внимания", empty: "Сейчас ничего не требует вашего внимания.", conversations: "Диалоги", orders: "Заказы", open: "Открыть список", allOrders: "{count, plural, one {Все # заказ} few {Все # заказа} many {Все # заказов} other {Все # заказа}}", number: "№ {number}", noText: "Без текста", customer: "Покупатель" },
    sales: { title: "Продажи", period: "{from} – {to}", revenue: "Выручка", units: "Продано, шт.", open: "Открыть отчёты", empty: "Продаж пока нет. Загрузите историю продаж, чтобы увидеть графики." },
    orders: { title: "Последние заказы", viewAll: "Все заказы", empty: "Заказов пока нет.", noCustomer: "Покупатель не указан" },
    status: { CREATED: "Новый", CONFIRMED: "Подтверждён", NEEDS_ATTENTION: "Нужен сотрудник", CANCELLED: "Отменён" },
    unavailable: { title: "Не удалось загрузить данные магазина", description: "Ничего не потерялось. Обновите страницу через минуту." },
  },
  kk: {
    title: "Басты бет",
    setup: {
      title: "Неден бастау керек",
      ready: "Көмекші бапталған және сатып алушыларға жауап беріп жатыр.",
      products: { title: "Тауарлар мен қалдықтарды жүктеңіз", done: "{products} тауар, {inStock} қоймада бар", action: "Кестені жүктеу" },
      rules: { title: "Сатып алушылардың жиі сұрақтарына жауап беріңіз", done: "{questions} сұрақтың {answered} жауабы бар", action: "Сұрақтарға жауап беру" },
      channel: { title: "Мессенджерді қосыңыз", done: "Мессенджер қосылған", todo: "Telegram, WhatsApp немесе Instagram — көмекші жауап бере бастауы үшін", action: "Қосу" },
    },
    attention: { title: "Назар аударуды қажет етеді", empty: "Қазір назарыңызды қажет ететін ештеңе жоқ.", conversations: "Диалогтар", orders: "Тапсырыстар", open: "Тізімді ашу", allOrders: "{count, plural, other {Барлық # тапсырыс}}", number: "№ {number}", noText: "Мәтінсіз", customer: "Сатып алушы" },
    sales: { title: "Сатылым", period: "{from} – {to}", revenue: "Түсім", units: "Сатылды, дана", open: "Есептерді ашу", empty: "Әзірге сатылым жоқ. Графиктерді көру үшін сату тарихын жүктеңіз." },
    orders: { title: "Соңғы тапсырыстар", viewAll: "Барлық тапсырыстар", empty: "Әзірге тапсырыс жоқ.", noCustomer: "Сатып алушы көрсетілмеген" },
    status: { CREATED: "Жаңа", CONFIRMED: "Расталды", NEEDS_ATTENTION: "Қызметкер керек", CANCELLED: "Бас тартылды" },
    unavailable: { title: "Дүкен деректерін жүктеу мүмкін болмады", description: "Ештеңе жоғалған жоқ. Бір минуттан соң бетті жаңартыңыз." },
  },
});
