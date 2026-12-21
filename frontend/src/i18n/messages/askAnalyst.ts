import { defineMessages } from "../define";

/** The owner's chat with the Analytics agent on the Reports screen. */
export const askAnalyst = defineMessages({
  en: {
    title: "Ask the analyst",
    subtitle: "The Analytics agent answers from the shop's sales report and the forecast model. Owner only.",
    examplesLabel: "Example questions",
    examples: {
      december: "How many pairs did we sell in December 2025?",
      forecast: "What sales should we expect in the next 2 weeks?",
      compare: "Compare November and December by revenue",
    },
    label: "Your question",
    placeholder: "Ask about sales or the forecast…",
    send: "Ask",
    sending: "Thinking…",
    thinking: "The analyst is checking the data, usually 15–45 seconds…",
    failed: "The analyst could not answer. Try again or rephrase the question.",
    meta: "Tools: {tools} · {seconds} s · data through {day}",
    noTools: "none",
  },
  ru: {
    title: "Спросить аналитика",
    subtitle: "Агент Analytics отвечает по отчёту о продажах магазина и модели прогноза. Только для владельца.",
    examplesLabel: "Примеры вопросов",
    examples: {
      december: "Сколько пар продали в декабре 2025?",
      forecast: "Какие продажи ждать в ближайшие 2 недели?",
      compare: "Сравни ноябрь и декабрь по выручке",
    },
    label: "Ваш вопрос",
    placeholder: "Спросите о продажах или прогнозе…",
    send: "Спросить",
    sending: "Думаю…",
    thinking: "Аналитик проверяет данные, обычно 15–45 секунд…",
    failed: "Аналитик не смог ответить. Попробуйте ещё раз или переформулируйте вопрос.",
    meta: "Инструменты: {tools} · {seconds} с · данные по {day}",
    noTools: "нет",
  },
  kk: {
    title: "Талдаушыдан сұрау",
    subtitle: "Analytics агенті дүкеннің сату есебі мен болжам моделі бойынша жауап береді. Тек иесі үшін.",
    examplesLabel: "Сұрақ мысалдары",
    examples: {
      december: "2025 жылдың желтоқсанында қанша жұп саттық?",
      forecast: "Алдағы 2 аптада қандай сатылым күтуге болады?",
      compare: "Қараша мен желтоқсанды түсім бойынша салыстыр",
    },
    label: "Сұрағыңыз",
    placeholder: "Сатылым немесе болжам туралы сұраңыз…",
    send: "Сұрау",
    sending: "Ойлануда…",
    thinking: "Талдаушы деректерді тексеруде, әдетте 15–45 секунд…",
    failed: "Талдаушы жауап бере алмады. Қайталап көріңіз немесе сұрақты басқаша қойыңыз.",
    meta: "Құралдар: {tools} · {seconds} с · деректер {day} дейін",
    noTools: "жоқ",
  },
});
