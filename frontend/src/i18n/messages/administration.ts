import { defineMessages } from "../define";

/**
 * Channels, Settings, Activity log and AI activity. There is no backend for channel connections,
 * the activity log or AI runs yet, so these screens say only what is true without one.
 */
export const administration = defineMessages({
  en: {
    titles: { channels: "Channels", settings: "Settings", activityLog: "Activity log", aiActivity: "AI activity" },
    comingSoon: {
      title: "Nothing here yet",
      description: "Soon you will see here the history of what the assistant and your staff did.",
    },
    integrations: {
      description: "Channels are the messengers where the assistant answers your customers.",
      channels: { TELEGRAM: "Telegram", WHATSAPP: "WhatsApp", INSTAGRAM: "Instagram", WEB: "Website chat" },
      onRequest: "Connected with a bot token. Write to platform support and we will connect it in 5 minutes.",
      soon: "Soon",
      soonNote: "We are working on connecting this channel.",
    },
    settings: {
      profile: { title: "Business profile", description: "The name your staff see in the workspace and customers see in chats.", name: "Business name", save: "Save name", saved: "Name saved", ownerOnly: "Only the owner can change the business name.", preview: "Demo mode: sign in to change the name.", errors: { stale: "Someone changed the name meanwhile. The latest name is shown; try again.", invalid: "Enter a name from 1 to 120 characters.", forbidden: "Only the owner can change the business name.", failed: "The name couldn't be saved. Try again later." } },
      region: {
        title: "Time and language",
        timeZone: "Time zone",
        timeZones: { almaty: "Almaty (UTC+5)" },
        language: "Interface language",
        languageHint: "You can change it at the bottom of the side menu.",
      },
    },
  },
  ru: {
    titles: { channels: "Каналы", settings: "Настройки", activityLog: "Журнал действий", aiActivity: "Действия ИИ" },
    comingSoon: {
      title: "Пока здесь пусто",
      description: "Скоро здесь появится история действий ассистента и сотрудников.",
    },
    integrations: {
      description: "Каналы — это мессенджеры, где ассистент отвечает вашим покупателям.",
      channels: { TELEGRAM: "Telegram", WHATSAPP: "WhatsApp", INSTAGRAM: "Instagram", WEB: "Чат на сайте" },
      onRequest: "Подключается по токену бота — напишите в поддержку платформы, и мы подключим его за 5 минут.",
      soon: "Скоро",
      soonNote: "Мы работаем над подключением этого канала.",
    },
    settings: {
      profile: { title: "Профиль бизнеса", description: "Название, которое сотрудники видят в рабочем пространстве, а клиенты — в чатах.", name: "Название бизнеса", save: "Сохранить название", saved: "Название сохранено", ownerOnly: "Менять название бизнеса может только владелец.", preview: "Демо-режим: войдите, чтобы изменить название.", errors: { stale: "Кто-то уже изменил название. Показано актуальное, попробуйте ещё раз.", invalid: "Введите название длиной от 1 до 120 символов.", forbidden: "Менять название бизнеса может только владелец.", failed: "Не удалось сохранить название. Попробуйте позже." } },
      region: {
        title: "Время и язык",
        timeZone: "Часовой пояс",
        timeZones: { almaty: "Алматы (UTC+5)" },
        language: "Язык интерфейса",
        languageHint: "Сменить язык можно внизу бокового меню.",
      },
    },
  },
  kk: {
    titles: { channels: "Арналар", settings: "Баптаулар", activityLog: "Әрекеттер журналы", aiActivity: "ЖИ әрекеттері" },
    comingSoon: {
      title: "Әзірге мұнда бос",
      description: "Жақында мұнда ассистент пен қызметкерлер әрекеттерінің тарихы пайда болады.",
    },
    integrations: {
      description: "Арналар — ассистент сатып алушыларыңызға жауап беретін мессенджерлер.",
      channels: { TELEGRAM: "Telegram", WHATSAPP: "WhatsApp", INSTAGRAM: "Instagram", WEB: "Сайттағы чат" },
      onRequest: "Бот токені арқылы қосылады — платформа қолдау қызметіне жазыңыз, біз оны 5 минутта қосамыз.",
      soon: "Жақында",
      soonNote: "Бұл арнаны қосу үстінде жұмыс істеп жатырмыз.",
    },
    settings: {
      profile: { title: "Бизнес профилі", description: "Қызметкерлер жұмыс кеңістігінде, ал клиенттер чаттарда көретін атау.", name: "Бизнес атауы", save: "Атауын сақтау", saved: "Атауы сақталды", ownerOnly: "Бизнес атауын тек иесі өзгерте алады.", preview: "Демо режим: атауын өзгерту үшін кіріңіз.", errors: { stale: "Атауды біреу өзгертіп қойды. Соңғы атауы көрсетілген, қайта көріңіз.", invalid: "1-ден 120 таңбаға дейінгі атау енгізіңіз.", forbidden: "Бизнес атауын тек иесі өзгерте алады.", failed: "Атауын сақтау мүмкін болмады. Кейінірек қайталаңыз." } },
      region: {
        title: "Уақыт және тіл",
        timeZone: "Уақыт белдеуі",
        timeZones: { almaty: "Алматы (UTC+5)" },
        language: "Интерфейс тілі",
        languageHint: "Тілді бүйірлік мәзірдің төменгі жағынан өзгертуге болады.",
      },
    },
  },
});
