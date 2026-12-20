import { defineMessages } from "../define";

/** Sign-in page, staff loading and the staff-context error. */
export const auth = defineMessages({
  en: {
    productName: "Shop Assistant",
    metaDescription: "An AI assistant that answers your shop’s customers, with your orders, stock and sales in one place.",
    signIn: "Sign in",
    useCompanyAccount: "Sign in with the account you were given.",
    notConfigured: { title: "Sign-in is not set up yet", description: "Ask your administrator to finish setting up sign-in for this workspace." },
    failed: { title: "Sign-in didn't work", description: "We couldn't reach the sign-in service. Please try again in a moment." },
    sessionExpired: { title: "Please sign in again", description: "Your session ended." },
    passwordNote: "Forgot your password? Use “Forgot password” on the next screen.",
    staffUnavailable: { title: "Staff context is unavailable", description: "Verified business access is required. No prior-tenant records are shown." },
    loading: { section: "Loading authorized staff data", label: "Loading the authorized business view" },
  },
  ru: {
    productName: "Ассистент магазина",
    metaDescription: "ИИ-ассистент отвечает покупателям вашего магазина, а заказы, остатки и продажи — в одном месте.",
    signIn: "Войти",
    useCompanyAccount: "Войдите с аккаунтом, который вам выдали.",
    notConfigured: { title: "Вход ещё не настроен", description: "Попросите администратора завершить настройку входа для этого рабочего пространства." },
    failed: { title: "Не удалось войти", description: "Служба входа недоступна. Попробуйте ещё раз чуть позже." },
    sessionExpired: { title: "Войдите снова", description: "Ваш сеанс завершён." },
    passwordNote: "Забыли пароль? На следующем экране нажмите «Забыли пароль?».",
    staffUnavailable: { title: "Рабочие данные недоступны", description: "Нужен подтверждённый доступ к бизнесу. Данные других бизнесов не показываются." },
    loading: { section: "Загрузка рабочих данных", label: "Загружаем данные вашего бизнеса" },
  },
  kk: {
    productName: "Дүкен көмекшісі",
    metaDescription: "ЖИ-көмекші дүкеніңіздің сатып алушыларына жауап береді, ал тапсырыстар, қалдықтар мен сатылымдар — бір жерде.",
    signIn: "Кіру",
    useCompanyAccount: "Сізге берілген аккаунтпен кіріңіз.",
    notConfigured: { title: "Кіру әлі бапталмаған", description: "Әкімшіден осы жұмыс кеңістігі үшін кіруді баптауды аяқтауын сұраңыз." },
    failed: { title: "Кіру сәтсіз аяқталды", description: "Кіру қызметіне қосылу мүмкін болмады. Сәлден кейін қайталап көріңіз." },
    sessionExpired: { title: "Қайта кіріңіз", description: "Сеансыңыз аяқталды." },
    passwordNote: "Құпиясөзді ұмыттыңыз ба? Келесі экранда «Құпиясөзді ұмыттыңыз ба?» батырмасын басыңыз.",
    staffUnavailable: { title: "Жұмыс деректері қолжетімсіз", description: "Бизнеске расталған қолжетімділік қажет. Басқа бизнестердің деректері көрсетілмейді." },
    loading: { section: "Жұмыс деректері жүктелуде", label: "Бизнесіңіздің деректері жүктелуде" },
  },
});
