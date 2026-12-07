!pagebreak
#* АҢДАТПА

Шағын және орта бөлшек сауда кәсіпорындары (ШОБ) клиент өтініштерінің басым бөлігін мессенджерлер арқылы алады, бірақ оларға тәулік бойы жауап беретін қызметкерлер ұстауға немесе клиент деректерін үшінші тарапқа жіберетін ақылы LLM-сервистерді пайдалануға мүмкіндігі шектеулі. Бұл жұмыста осындай кәсіпорындар үшін клиенттермен өзара әрекетті автоматтандыратын және бизнес-талдау жүргізетін зияткерлік бейімделген көпагентті платформа әзірленеді. WhatsApp және веб-чат арқылы келген өтініштерді тапсырыстарды өзгерте алатын сату агенті (Sales) мен тек оқу құқығы бар қолдау агенті (Support) өңдейді, олардың құзыретінен тыс сұраулар қызметкерге беріледі, ал иесіне арналған талдау көмекшісі (Analytics) қызметкер кабинетінде жұмыс істейді.

Платформаның зияткерлік өзегі команданың өз модельдеріне негізделіп жобаланды: нөлден оқытылатын, сенімділігі калибрленген агенттер маршрутизаторы мен аталған нысандарды тану моделі (BiLSTM-CRF), орыс-қазақ-ағылшын бөлшек сауда деректер жиынында QLoRA әдісімен бейімделетін ашық Qwen3.5-4B тілдік моделі және XGBoost негізіндегі сатылымды болжау моделі. Дерекқордағы кез келген әрекетті рөл құқықтарын, бизнес-ережелерді және клиенттің растауын тексеретін детерминирленген орындаушы жүзеге асырады, сондықтан модель қатесі агент құқығынан тыс әрекетке әкелмейді.

Бейімделген оркестрлеудің пайдасын тексеру үшін дизайн-ғылым парадигмасы аясында бақыланатын эксперимент анықталды: бірдей модель мен құралдарды пайдаланатын үш оркестрлеу режимі (SINGLE, STATIC, ADAPTIVE) қолмен жазылған 220–300 сценарийде тапсырманы сәтті орындау үлесі (TSR) бойынша салыстырылады. Сценарийлер саны Макнемар критерийі үшін қуат талдауымен негізделген; айырмашылықтар Холм түзетуімен нақты Макнемар критерийі арқылы тексеріліп, бутстрэп сенім аралықтарымен беріледі.

Жұмыста пәндік саланы талдау, байланысты зерттеулерге шолу және ғылыми олқылық, зерттеу әдістемесі, платформа мен оның модельдерінің архитектурасы, технологиялық стекті негіздеу, талаптар және UML-модельдер берілген. Платформаның іске асырылған бөлігі сипатталған: арендаторларды деректер қоры деңгейінде оқшаулау, он құрал мен сенімді орындаушы, агенттердің шектелген орындалу циклі, Business Brain, WhatsApp арнасы және қызметкер кабинеті; тесттердің нәтижелері және эксперимент стендінің дайындығы келтірілген.

Түсіндірме жазба {{PAGES}} беттен тұрады, оның ішінде суреттер — {{FIGS}}, кестелер — {{TABS}}, формулалар — {{EQS}}, дереккөздер — {{REFS}}.

**ТҮЙІН СӨЗДЕР:** КӨПАГЕНТТІ ЖҮЙЕ, ҮЛКЕН ТІЛДІК МОДЕЛЬ, БЕЙІМДЕЛГЕН ОРКЕСТРЛЕУ, НИЕТТІ ЖІКТЕУ, АТАЛҒАН НЫСАНДАРДЫ ТАНУ, LORA, САТЫЛЫМДЫ БОЛЖАУ, ШАҒЫН ЖӘНЕ ОРТА БИЗНЕС.

!pagebreak
#* ABSTRACT

Small and medium-sized retail enterprises (SMEs) receive most customer requests through messengers, yet they can rarely afford staff who answer around the clock or paid LLM services that send customer data to third parties. This work develops an intelligent adaptive multi-agent platform that automates customer interaction and provides business analytics for such enterprises. Messages from WhatsApp and a web chat are handled by a Sales agent, which may change orders, and a read-only Support agent; requests outside their competence are escalated to an employee, and a separate Analytics assistant serves the owner in the staff dashboard.

The intelligent core of the platform is designed around the team's own models: an agent router with calibrated confidence and a BiLSTM-CRF named entity recogniser trained from scratch, the open language model Qwen3.5-4B adapted with QLoRA on a Russian–Kazakh–English retail dataset, and an XGBoost sales forecasting model. Every database action is performed by a deterministic executor that checks role permissions, business rules and customer confirmation, so that a model error cannot lead to an action outside the permissions of the agent's role.

To test whether adaptive orchestration is beneficial, a controlled experiment is defined within the design science research paradigm: three orchestration modes (SINGLE, STATIC and ADAPTIVE) that use the same model and tools are compared by the task success rate (TSR) on 220–300 hand-written scenarios. The number of scenarios is justified by a power analysis for McNemar's test; differences are tested with the exact McNemar test and the Holm correction and reported with bootstrap confidence intervals.

The work presents the analysis of the subject area, the review of related research and the research gap, the research methodology, the architecture of the platform and its models, the justification of the technology stack, and the requirements with the UML models. It then describes the implemented part of the platform: tenant isolation at the database level, the ten tools and the trusted executor, the bounded agent runtime, the Business Brain, the WhatsApp channel and the staff dashboard, together with the results of the test suite and the readiness of the experimental bench.

The explanatory note contains {{PAGES}} pages, {{FIGS}} figures, {{TABS}} tables, {{EQS}} formulas and {{REFS}} references.

**KEYWORDS:** MULTI-AGENT SYSTEM, LARGE LANGUAGE MODEL, ADAPTIVE ORCHESTRATION, INTENT CLASSIFICATION, NAMED ENTITY RECOGNITION, LORA, SALES FORECASTING, SMALL AND MEDIUM-SIZED ENTERPRISES.

!pagebreak
#* АННОТАЦИЯ

Малые и средние предприятия розничной торговли (МСБ) получают большую часть обращений клиентов через мессенджеры, но редко могут позволить себе сотрудников, отвечающих круглосуточно, или платные LLM-сервисы, передающие данные клиентов третьим лицам. В работе разрабатывается интеллектуальная адаптивная мультиагентная платформа, которая автоматизирует взаимодействие с клиентами и обеспечивает бизнес-аналитику для таких предприятий. Обращения из WhatsApp и веб-чата обрабатывают агент продаж (Sales), которому разрешено изменять заказы, и агент поддержки (Support) с правами только на чтение; запросы вне их компетенции передаются сотруднику, а отдельный ассистент аналитики (Analytics) работает для владельца в кабинете сотрудника.

Интеллектуальное ядро платформы спроектировано на основе собственных моделей команды: маршрутизатора агентов с калиброванной уверенностью и модели извлечения именованных сущностей BiLSTM-CRF, обучаемых с нуля, открытой языковой модели Qwen3.5-4B, адаптируемой методом QLoRA на русско-казахско-английском датасете розничной торговли, и модели прогноза продаж на основе XGBoost. Любое действие с базой данных выполняет детерминированный исполнитель, проверяющий права роли, бизнес-правила и подтверждение клиента, поэтому ошибка модели не может привести к действию за пределами прав агента.

Чтобы проверить, даёт ли адаптивная оркестрация выигрыш, в парадигме design science research определён контролируемый эксперимент: три режима оркестрации (SINGLE, STATIC, ADAPTIVE), использующие одну модель и одни инструменты, сравниваются по доле успешно выполненных задач (TSR) на 220–300 сценариях, написанных вручную. Число сценариев обосновано анализом мощности для критерия Макнемара; различия проверяются точным критерием Макнемара с поправкой Холма и приводятся с бутстрэп-доверительными интервалами.

В работе представлены анализ предметной области, обзор связанных исследований и научный пробел, методология исследования, архитектура платформы и её моделей, обоснование технологического стека, требования и UML-модели. Далее описана реализованная часть платформы: изоляция арендаторов на уровне базы данных, десять инструментов и доверенный исполнитель, ограниченный цикл работы агентов, Business Brain, канал WhatsApp и кабинет сотрудника, а также результаты тестов и готовность экспериментального стенда.

Пояснительная записка содержит {{PAGES}} страниц, рисунков — {{FIGS}}, таблиц — {{TABS}}, формул — {{EQS}}, источников — {{REFS}}.

**КЛЮЧЕВЫЕ СЛОВА:** МУЛЬТИАГЕНТНАЯ СИСТЕМА, БОЛЬШАЯ ЯЗЫКОВАЯ МОДЕЛЬ, АДАПТИВНАЯ ОРКЕСТРАЦИЯ, КЛАССИФИКАЦИЯ НАМЕРЕНИЙ, ИЗВЛЕЧЕНИЕ ИМЕНОВАННЫХ СУЩНОСТЕЙ, LORA, ПРОГНОЗ ПРОДАЖ, МАЛЫЙ И СРЕДНИЙ БИЗНЕС.

!pagebreak
#* LIST OF ABBREVIATIONS

!table abbr||none|4,12
| API | – Application Programming Interface |
| BiLSTM-CRF | – Bidirectional Long Short-Term Memory network with a Conditional Random Field layer |
| BIO | – Begin–Inside–Outside tagging scheme |
| CI | – Confidence Interval |
| CPU | – Central Processing Unit |
| CRM | – Customer Relationship Management |
| ECE | – Expected Calibration Error |
| ER | – Entity–Relationship |
| FR / NFR | – Functional / Non-Functional Requirement |
| GPU | – Graphics Processing Unit |
| HMAC | – Hash-based Message Authentication Code |
| JSON | – JavaScript Object Notation |
| LLM | – Large Language Model |
| LoRA / QLoRA | – Low-Rank Adaptation / LoRA on a 4-bit quantised base model |
| MAE | – Mean Absolute Error |
| MASE | – Mean Absolute Scaled Error |
| NER | – Named Entity Recognition |
| OIDC | – OpenID Connect |
| ONNX | – Open Neural Network Exchange |
| PKCE | – Proof Key for Code Exchange |
| RAG | – Retrieval-Augmented Generation |
| RBAC | – Role-Based Access Control |
| RLS | – Row-Level Security (PostgreSQL) |
| RMSE | – Root Mean Squared Error |
| RQ | – Research Question |
| SHA | – Secure Hash Algorithm |
| SME | – Small and Medium-sized Enterprise |
| TF-IDF | – Term Frequency – Inverse Document Frequency |
| TSR | – Task Success Rate |
| UML | – Unified Modeling Language |
| UUID | – Universally Unique Identifier |
