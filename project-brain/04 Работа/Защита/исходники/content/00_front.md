!pagebreak
#* АҢДАТПА

Шағын және орта бизнес кәсіпорындары (ШОБ) клиент өтініштерінің басым бөлігін мессенджерлер арқылы алады, бірақ оларға тәулік бойы жауап беретін қызметкерлер ұстауға немесе клиент деректерін үшінші тарапқа жіберетін ақылы LLM-сервистерді пайдалануға мүмкіндігі шектеулі. Бұл жұмыста осындай кәсіпорындар үшін клиенттермен өзара әрекетті автоматтандыратын және бизнес-талдау жүргізетін зияткерлік бейімделген көпагентті платформа әзірленеді. WhatsApp және веб-чат арқылы келген өтініштерді кеңесші агент өңдейді: ол сұрақтарға жауап береді және клиент растағаннан кейін тапсырыс рәсімдейді, ал күрделі жағдайлар қызметкерге беріледі. Иесіне арналған Analytics агенті сатылым есептерін, болжамды және сұраныс сигналдарын ұсынады, SMM агенті осы сигналдар негізінде жазбалар мен акциялардың жобаларын дайындайды. Агенттер ортақ деректер арқылы байланысқан.

Платформаның зияткерлік өзегі команданың өз модельдеріне негізделіп жобаланды: хабарламаның ниетін сенімділігі калибрленген түрде анықтайтын маршрутизатор, аталған нысандарды тану моделі (BiLSTM-CRF), өз орыс-қазақ-ағылшын деректер жиынында QLoRA әдісімен бейімделетін ашық Qwen3.5-4B тілдік моделі және XGBoost негізіндегі сатылымды болжау моделі. Маршрутизатор әр хабарлама үшін диалогты модель немесе адам өңдейтінін және модельге қандай құралдар берілетінін шешеді. Дерекқордағы кез келген әрекетті рөл құқықтарын, бизнес-ережелерді және клиенттің растауын тексеретін детерминирленген орындаушы жүзеге асырады.

Маршрутизатор мен қосымша оқытудың үлесін бөлек өлшеу үшін бақыланатын эксперимент анықталды: маршрутизаторсыз базалық модель, маршрутизатор мен базалық модель және маршрутизатор мен қосымша оқытылған модель қолмен жазылған 200–300 сценарийде тапсырманы сәтті орындау үлесі (TSR) бойынша салыстырылады. Сценарийлер саны Макнемар критерийі үшін қуат талдауымен негізделген. Маршрутизатор жеке классификатор ретінде TF-IDF негізіндегі логистикалық регрессиямен және мысалсыз режимдегі Qwen моделімен салыстырылады.

Жұмыста пәндік саланы талдау, байланысты зерттеулерге шолу және ғылыми олқылық, зерттеу әдістемесі, платформа архитектурасы, технологиялық стекті негіздеу, талаптар және UML-модельдер берілген. Платформаның іске асырылған бөлігі, тесттердің нәтижелері және эксперимент стендінің дайындығы сипатталған.

Түсіндірме жазба {{PAGES}} беттен тұрады, оның ішінде суреттер — {{FIGS}}, кестелер — {{TABS}}, формулалар — {{EQS}}, дереккөздер — {{REFS}}.

**ТҮЙІН СӨЗДЕР:** КӨПАГЕНТТІ ЖҮЙЕ, ҮЛКЕН ТІЛДІК МОДЕЛЬ, НИЕТТІ ЖІКТЕУ, СЕНІМДІЛІКТІ КАЛИБРЛЕУ, АТАЛҒАН НЫСАНДАРДЫ ТАНУ, LORA, САТЫЛЫМДЫ БОЛЖАУ, ШАҒЫН ЖӘНЕ ОРТА БИЗНЕС.

!pagebreak
#* ABSTRACT

Small and medium-sized enterprises (SMEs) receive most customer requests through messengers, yet they can rarely afford staff who answer around the clock or paid LLM services that send customer data to third parties. This work develops an intelligent adaptive multi-agent platform that automates customer interaction and provides business analytics for such enterprises. Messages from WhatsApp and a web chat are handled by a consultant agent that answers questions and places orders after the customer's confirmation, while difficult cases are handed to an employee. For the owner, an Analytics agent provides sales reports, forecasts and demand signals collected from the conversations, and an SMM agent turns these signals into drafts of posts and promotions. The agents are coordinated through shared data.

The intelligent core of the platform is designed around the team's own models: an intent router with calibrated confidence, a BiLSTM-CRF named entity recogniser, the open language model Qwen3.5-4B adapted with QLoRA on the team's Russian–Kazakh–English dataset, and an XGBoost sales forecasting model. For every customer message the router decides whether the model or a person handles the conversation and which tools the model receives. Every database action is performed by a deterministic executor that checks role permissions, business rules and customer confirmation, so that a model error cannot lead to an action outside the agent's permissions.

To measure the contribution of the router and of fine-tuning separately, a controlled experiment is defined within the design science research paradigm: the base model without the router, the router with the base model, and the router with the fine-tuned model are compared by the task success rate (TSR) on 200–300 hand-written scenarios. The number of scenarios is justified by a power analysis for McNemar's test. The router is also evaluated as a classifier against TF-IDF with logistic regression and against the base model used as a zero-shot classifier.

The work presents the analysis of the subject area, the review of related research and the research gap, the research methodology, the architecture of the platform, the justification of the technology stack, and the requirements with the UML models. It then describes the implemented part of the platform, the results of the test suite and the readiness of the experimental bench.

The explanatory note contains {{PAGES}} pages, {{FIGS}} figures, {{TABS}} tables, {{EQS}} formulas and {{REFS}} references.

**KEYWORDS:** MULTI-AGENT SYSTEM, LARGE LANGUAGE MODEL, INTENT CLASSIFICATION, CONFIDENCE CALIBRATION, NAMED ENTITY RECOGNITION, LORA, SALES FORECASTING, SMALL AND MEDIUM-SIZED ENTERPRISES.

!pagebreak
#* АННОТАЦИЯ

Малые и средние предприятия (МСБ) получают большую часть обращений клиентов через мессенджеры, но редко могут позволить себе сотрудников, отвечающих круглосуточно, или платные LLM-сервисы, передающие данные клиентов третьим лицам. В работе разрабатывается интеллектуальная адаптивная мультиагентная платформа, которая автоматизирует взаимодействие с клиентами и обеспечивает бизнес-аналитику для таких предприятий. Обращения из WhatsApp и веб-чата обрабатывает агент-консультант: он отвечает на вопросы и после подтверждения клиента оформляет заказ, а сложные случаи передаются сотруднику. Для владельца агент Analytics предоставляет отчёты о продажах, прогноз и сигналы спроса, собранные из диалогов, а агент SMM на их основе готовит черновики постов и акций. Агенты связаны через общие данные.

Интеллектуальное ядро платформы спроектировано на основе собственных моделей команды: маршрутизатора намерений с калиброванной уверенностью, модели извлечения именованных сущностей BiLSTM-CRF, открытой языковой модели Qwen3.5-4B, адаптируемой методом QLoRA на собственном русско-казахско-английском датасете, и модели прогноза продаж на основе XGBoost. Для каждого сообщения клиента маршрутизатор решает, обрабатывает ли диалог модель или человек и какие инструменты получает модель. Любое действие с базой данных выполняет детерминированный исполнитель, проверяющий права роли, бизнес-правила и подтверждение клиента.

Чтобы отдельно измерить вклад маршрутизатора и дообучения, в парадигме design science research определён контролируемый эксперимент: базовая модель без маршрутизатора, маршрутизатор с базовой моделью и маршрутизатор с дообученной моделью сравниваются по доле успешно выполненных задач (TSR) на 200–300 сценариях, написанных вручную. Число сценариев обосновано анализом мощности для критерия Макнемара. Маршрутизатор отдельно оценивается как классификатор в сравнении с логистической регрессией на TF-IDF и с базовой моделью в режиме zero-shot.

В работе представлены анализ предметной области, обзор связанных исследований и научный пробел, методология исследования, архитектура платформы, обоснование технологического стека, требования и UML-модели. Далее описаны реализованная часть платформы, результаты тестов и готовность экспериментального стенда.

Пояснительная записка содержит {{PAGES}} страниц, рисунков — {{FIGS}}, таблиц — {{TABS}}, формул — {{EQS}}, источников — {{REFS}}.

**КЛЮЧЕВЫЕ СЛОВА:** МУЛЬТИАГЕНТНАЯ СИСТЕМА, БОЛЬШАЯ ЯЗЫКОВАЯ МОДЕЛЬ, КЛАССИФИКАЦИЯ НАМЕРЕНИЙ, КАЛИБРОВКА УВЕРЕННОСТИ, ИЗВЛЕЧЕНИЕ ИМЕНОВАННЫХ СУЩНОСТЕЙ, LORA, ПРОГНОЗ ПРОДАЖ, МАЛЫЙ И СРЕДНИЙ БИЗНЕС.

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
| LR | – Logistic Regression |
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
| SMM | – Social Media Marketing |
| TF-IDF | – Term Frequency – Inverse Document Frequency |
| TSR | – Task Success Rate |
| UML | – Unified Modeling Language |
| UUID | – Universally Unique Identifier |
