!pagebreak
#* АҢДАТПА

Дипломдық жоба шағын және орта бөлшек сауда кәсіпорындарында клиенттермен өзара әрекетті автоматтандыруға және бизнес-талдауға арналған зияткерлік бейімделген көпагентті платформаны әзірлеуге арналған. WhatsApp және веб-чат арқылы келетін клиент өтініштерін сату (Sales) және қолдау (Support) агенттері өңдейді, ал иесіне арналған талдау көмекшісі (Analytics) қызметкер кабинетінде жұмыс істейді.

Платформаның зияткерлік өзегі команданың келесі кезеңде оқытылатын өз модельдеріне негізделіп жобаланды: нөлден оқытылған агенттер маршрутизаторы мен аталған нысандарды тану моделі (BiLSTM-CRF), өз орыс-қазақ-ағылшын деректер жиынында QLoRA әдісімен қосымша оқытылған ашық Qwen3.5-4B тілдік моделі және XGBoost негізіндегі сатылымды болжау моделі. Дерекқордағы кез келген әрекетті құқықтарды, бизнес-ережелерді және клиенттің растауын тексеретін детерминирленген орындаушы жүзеге асырады.

Зерттеу әдістемесі дизайн-ғылым тәсілі мен бақыланатын экспериментке негізделген: бірдей жағдайда үш оркестрлеу режимі (SINGLE, STATIC, ADAPTIVE) тапсырманы сәтті орындау үлесі (TSR) бойынша салыстырылады. Тестілік сценарийлер саны (220–300) қуат талдауы арқылы негізделді.

Дипломдық жобаның ұсынылған бөлігі (30 %) мыналарды қамтиды: суреттер — {{FIGS}}, кестелер — {{TABS}}, формулалар — {{EQS}}, дереккөздер — {{REFS}}.

**ТҮЙІН СӨЗДЕР:** КӨПАГЕНТТІ ЖҮЙЕ, ҮЛКЕН ТІЛДІК МОДЕЛЬ, БЕЙІМДЕЛГЕН ОРКЕСТРЛЕУ, НИЕТТІ ЖІКТЕУ, АТАЛҒАН НЫСАНДАРДЫ ТАНУ, LORA, САТЫЛЫМДЫ БОЛЖАУ, ШАҒЫН ЖӘНЕ ОРТА БИЗНЕС.

!pagebreak
#* ABSTRACT

This diploma project is dedicated to the development of an intelligent adaptive multi-agent platform for customer interaction automation and business analytics in small and medium-sized retail enterprises (SMEs). Customer messages from WhatsApp and the web chat are handled by a Sales agent and a Support agent, while an Analytics assistant serves the business owner in the staff dashboard.

The intelligent core of the platform is designed around the team's own models, to be trained in the next stage: an agent router with calibrated confidence and a BiLSTM-CRF named entity recogniser trained from scratch, the open language model Qwen3.5-4B fine-tuned with QLoRA on the team's Russian–Kazakh–English dataset, and an XGBoost sales forecasting model. Every action on the database is performed by a deterministic executor that checks permissions, business rules and customer confirmation, so that a model error cannot lead to an action outside the permissions of the agent's role.

The research methodology combines design science research with a controlled experiment. Three orchestration modes (SINGLE, STATIC and ADAPTIVE) are compared on the same scenarios by the task success rate (TSR) on 220–300 hand-written scenarios; the number of scenarios is justified by a power analysis for McNemar's test, and the analysis uses bootstrap confidence intervals and the Holm correction.

The presented part of the project contains the analysis of the subject area, the review of related research and the research gap, the research methodology, the architecture of the platform and its own models, the justification of the technology stack, the functional and non-functional requirements and the UML models. This 30 % part includes {{FIGS}} figures, {{TABS}} tables, {{EQS}} formulas and {{REFS}} references.

**KEYWORDS:** MULTI-AGENT SYSTEM, LARGE LANGUAGE MODEL, ADAPTIVE ORCHESTRATION, INTENT CLASSIFICATION, NAMED ENTITY RECOGNITION, LORA, SALES FORECASTING, SMALL AND MEDIUM-SIZED ENTERPRISES.

!pagebreak
#* АННОТАЦИЯ

Дипломный проект посвящён разработке интеллектуальной адаптивной мультиагентной платформы для автоматизации взаимодействия с клиентами и бизнес-аналитики на малых и средних предприятиях розничной торговли (МСБ). Обращения клиентов из WhatsApp и веб-чата обрабатывают агент продаж (Sales) и агент поддержки (Support), а ассистент аналитики (Analytics) работает для владельца в кабинете сотрудника.

Интеллектуальное ядро платформы спроектировано на основе собственных моделей команды, которые обучаются на следующем этапе: маршрутизатор агентов с калиброванной уверенностью и модель извлечения именованных сущностей BiLSTM-CRF, обученные с нуля, открытая языковая модель Qwen3.5-4B, дообученная методом QLoRA на собственном русско-казахско-английском датасете, и модель прогноза продаж на основе XGBoost. Любое действие с базой данных выполняет детерминированный исполнитель с проверкой прав, бизнес-правил и подтверждения клиента.

Методология исследования объединяет подход design science research и контролируемый эксперимент: три режима оркестрации (SINGLE, STATIC, ADAPTIVE) сравниваются в одинаковых условиях по доле успешно выполненных задач (TSR) на 220–300 сценариях, написанных вручную; число сценариев обосновано анализом мощности для критерия Макнемара.

Представленная часть дипломного проекта (30 %) включает: рисунков — {{FIGS}}, таблиц — {{TABS}}, формул — {{EQS}}, источников — {{REFS}}.

**КЛЮЧЕВЫЕ СЛОВА:** МУЛЬТИАГЕНТНАЯ СИСТЕМА, БОЛЬШАЯ ЯЗЫКОВАЯ МОДЕЛЬ, АДАПТИВНАЯ ОРКЕСТРАЦИЯ, КЛАССИФИКАЦИЯ НАМЕРЕНИЙ, ИЗВЛЕЧЕНИЕ ИМЕНОВАННЫХ СУЩНОСТЕЙ, LORA, ПРОГНОЗ ПРОДАЖ, МАЛЫЙ И СРЕДНИЙ БИЗНЕС.

!pagebreak
#* LIST OF ABBREVIATIONS

!table abbr||none|4,12
| API | – Application Programming Interface |
| BiLSTM-CRF | – Bidirectional Long Short-Term Memory network with a Conditional Random Field layer |
| BIO | – Begin–Inside–Outside tagging scheme |
| CRM | – Customer Relationship Management |
| ECE | – Expected Calibration Error |
| ER | – Entity–Relationship |
| FR / NFR | – Functional / Non-Functional Requirement |
| GPU | – Graphics Processing Unit |
| JSON | – JavaScript Object Notation |
| LLM | – Large Language Model |
| LoRA / QLoRA | – Low-Rank Adaptation / LoRA on a 4-bit quantised base model |
| MAE | – Mean Absolute Error |
| MASE | – Mean Absolute Scaled Error |
| NER | – Named Entity Recognition |
| OIDC | – OpenID Connect |
| PKCE | – Proof Key for Code Exchange |
| RAG | – Retrieval-Augmented Generation |
| RBAC | – Role-Based Access Control |
| RLS | – Row-Level Security (PostgreSQL) |
| RMSE | – Root Mean Squared Error |
| RQ | – Research Question |
| SME | – Small and Medium-sized Enterprise |
| TF-IDF | – Term Frequency – Inverse Document Frequency |
| TSR | – Task Success Rate |
| UML | – Unified Modeling Language |
