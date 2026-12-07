!pagebreak
#* ABSTRACT

The explanatory note contains {{PAGES}} pages, {{FIGS}} figures, {{TABS}} tables, {{EQS}} formulas, {{REFS}} sources and {{APPS}} appendices.

**Keywords:** MULTI-AGENT SYSTEM, LARGE LANGUAGE MODEL, ADAPTIVE ORCHESTRATION, INTENT CLASSIFICATION, NAMED ENTITY RECOGNITION, LORA, SALES FORECASTING, SMALL AND MEDIUM-SIZED ENTERPRISES, CUSTOMER INTERACTION AUTOMATION.

**Object of the project:** customer interaction and business process analytics in small and medium-sized retail enterprises that serve customers through messengers and social networks in Russian, Kazakh and mixed language.

**Aim of the project:** to develop and experimentally evaluate an intelligent multi-agent platform in which customer requests are handled by Sales, Support and Analytics agents under an adaptive orchestrator built on the team's own trained models, while every business action is executed by a deterministic, permission-checked tool executor.

**Methods:** design science research, requirements engineering, object-oriented and UML modelling, supervised training of neural networks from scratch (intent router, BiLSTM-CRF entity recogniser), parameter-efficient fine-tuning (QLoRA) of an open language model, gradient-boosted sales forecasting with rolling-origin backtesting, and a controlled paired experiment with bootstrap confidence intervals, McNemar's test and Holm correction.

**Results:** the platform core is implemented and covered by automated tests: a multi-tenant data model with row-level security, ten validated business tools, the Business Brain context service with document retrieval, the agent runtime, a staff dashboard and a WhatsApp demonstration channel. The own models, the three orchestration modes and the dataset are designed; their training and the comparative experiment are scheduled for February–April 2027. [[PH: Add the main experimental results (TSR of SINGLE, STATIC and ADAPTIVE with confidence intervals, LoRA gain, forecast MASE) after the experiments.]]

**Novelty:** a controlled comparison of single-agent, static and adaptive multi-agent orchestration on a small open model in a retail domain with state-changing tools and Russian–Kazakh messages; an adaptive orchestrator whose routing and escalation decisions are made by a calibrated router trained from scratch rather than by a proprietary LLM.

**Practical significance:** the platform lets a small shop answer customers 24/7 in its own messengers, perform safe catalogue and order operations, and give the owner sales reports and demand forecasts without sending customer data to third-party LLM providers.

!pagebreak
#* АННОТАЦИЯ

Пояснительная записка содержит {{PAGES}} с., {{FIGS}} рис., {{TABS}} табл., {{EQS}} формул, {{REFS}} источников и {{APPS}} приложения.

**Ключевые слова:** МУЛЬТИАГЕНТНАЯ СИСТЕМА, БОЛЬШАЯ ЯЗЫКОВАЯ МОДЕЛЬ, АДАПТИВНАЯ ОРКЕСТРАЦИЯ, КЛАССИФИКАЦИЯ НАМЕРЕНИЙ, ИЗВЛЕЧЕНИЕ ИМЕНОВАННЫХ СУЩНОСТЕЙ, LORA, ПРОГНОЗ ПРОДАЖ, МАЛЫЙ И СРЕДНИЙ БИЗНЕС.

Дипломный проект посвящён разработке интеллектуальной мультиагентной платформы для автоматизации взаимодействия с клиентами и аналитики бизнес-процессов на малых и средних предприятиях розничной торговли. Обращения клиентов из WhatsApp, Telegram, Instagram и веб-чата обрабатывают агенты продаж, поддержки и аналитики. Ими управляет адаптивный оркестратор, построенный на собственных моделях команды: маршрутизаторе намерений и извлекателе сущностей, обученных с нуля, открытой языковой модели Qwen3, дообученной методом LoRA на собственном русско-казахско-английском датасете, и модели прогноза продаж на основе XGBoost. Любое действие с базой данных выполняет отдельный исполнитель с проверкой прав, бизнес-правил и подтверждения клиента. Реализовано ядро платформы: многоарендная модель данных с изоляцией на уровне строк, десять бизнес-инструментов, сервис контекста Business Brain с поиском по документам, среда выполнения агентов, кабинет сотрудника и демонстрационный канал WhatsApp. Обучение моделей и сравнительный эксперимент трёх режимов оркестрации (SINGLE, STATIC, ADAPTIVE) запланированы на февраль–апрель 2027 года. [[PH: Дополнить основными результатами эксперимента.]]

!pagebreak
#* АҢДАТПА

[[PH: Kazakh version: draft translation, to be checked by a native speaker before submission.]]

Түсіндірме жазба {{PAGES}} беттен, {{FIGS}} суреттен, {{TABS}} кестеден, {{EQS}} формуладан, {{REFS}} дереккөзден және {{APPS}} қосымшадан тұрады.

**Түйін сөздер:** КӨПАГЕНТТІ ЖҮЙЕ, ҮЛКЕН ТІЛДІК МОДЕЛЬ, БЕЙІМДЕЛГЕН ОРКЕСТРЛЕУ, НИЕТТІ ЖІКТЕУ, АТАЛҒАН НЫСАНДАРДЫ ТАНУ, LORA, САТЫЛЫМДЫ БОЛЖАУ, ШАҒЫН ЖӘНЕ ОРТА БИЗНЕС.

Дипломдық жоба шағын және орта бөлшек сауда кәсіпорындарында клиенттермен өзара әрекетті автоматтандыруға және бизнес-процестерді талдауға арналған зияткерлік көпагентті платформаны әзірлеуге арналған. WhatsApp, Telegram, Instagram және веб-чат арқылы келетін клиент өтініштерін сату, қолдау және талдау агенттері өңдейді. Оларды команданың өз модельдеріне негізделген бейімделген оркестратор басқарады: нөлден оқытылған ниет маршрутизаторы мен нысандарды анықтау моделі, өз орыс-қазақ-ағылшын деректер жиынында LoRA әдісімен қосымша оқытылған ашық Qwen3 тілдік моделі және XGBoost негізіндегі сатылымды болжау моделі. Дерекқордағы кез келген әрекетті құқықтарды, бизнес-ережелерді және клиенттің растауын тексеретін жеке орындаушы жүзеге асырады. Платформаның өзегі іске асырылды. Модельдерді оқыту және үш оркестрлеу режимін (SINGLE, STATIC, ADAPTIVE) салыстыру эксперименті 2027 жылдың ақпан–сәуір айларына жоспарланған.

!pagebreak
#* NORMATIVE REFERENCES

This explanatory note uses references to the following standards:

- GOST 7.32-2017 System of standards on information, librarianship and publishing. Research report. Structure and rules of presentation.
- GOST 7.1-2003 System of standards on information, librarianship and publishing. Bibliographic record. Bibliographic description. General requirements and rules.
- GOST 7.0.5-2008 System of standards on information, librarianship and publishing. Bibliographic reference. General requirements and rules of making.
- GOST 2.105-95 Unified system for design documentation. General requirements for textual documents.
- GOST 19.701-90 Unified system for program documentation. Schemes of algorithms, programs, data and systems. Conventional signs and rules of execution.
- ISO/IEC 25010:2023 Systems and software engineering. Systems and software Quality Requirements and Evaluation (SQuaRE). Product quality model.
- ISO/IEC/IEEE 29148:2018 Systems and software engineering. Life cycle processes. Requirements engineering.

!pagebreak
#* TERMS, DEFINITIONS AND ABBREVIATIONS

The following terms and abbreviations are used in this explanatory note:

!table abbr||none|5,11
| Term | Definition |
| Agent | A software component that receives a goal and context, decides on the next step with a language model and proposes tool calls within a fixed role |
| Business Brain | The platform's context service that assembles structured facts, retrieved documents, conversation state, rules and permissions for an agent |
| Executor | The deterministic service that validates and performs tool calls proposed by agents |
| Orchestrator | The component that decides which agent handles a message and whether to clarify, hand off or escalate |
| Router | The team's own classifier that predicts the responsible agent and a calibrated confidence for a customer message |
| ECE | Expected calibration error |
| HITL | Human in the loop: transfer of a conversation to a human operator |
| LLM | Large language model |
| LoRA / QLoRA | Low-rank adaptation / LoRA on a 4-bit quantised base model |
| MASE | Mean absolute scaled error |
| NER | Named entity recognition |
| OIDC | OpenID Connect |
| RAG | Retrieval-augmented generation |
| RBAC | Role-based access control |
| RLS | Row-level security (PostgreSQL) |
| SME | Small and medium-sized enterprise |
| TSR | Task success rate: share of scenarios solved correctly without forbidden actions |
| SINGLE, STATIC, ADAPTIVE | The three orchestration modes compared in the experiment |
