!pagebreak
#* АҢДАТПА

Қазақстанда жұмыс істеп тұрған шағын және орта бизнес (ШОБ) субъектілерінің 69,1 %-ы жеке кәсіпкерлер (2025 жылғы 1 қыркүйектегі жағдай бойынша). Бұл жұмыста осындай кәсіпорындар үшін клиенттермен өзара әрекетті автоматтандыратын және бизнес-талдау жүргізетін зияткерлік бейімделген көпагентті платформа әзірленеді. Клиенттің (WhatsApp, веб-чат) және иесінің (қызметкер кабинеті) хабарламаларын оқытылған маршрутизатор мамандандырылған агенттерге бөледі: Consultant тауарды іздейді және растаудан кейін тапсырыс рәсімдейді, Support тапсырыс пен жеткізу туралы сұрақтарға жауап береді, Analytics иесіне есептер мен сатылым болжамын береді, SMM жазбалардың жобаларын дайындайды. Маршрутизатор жіберушінің рөлін ескереді, сондықтан клиент иесінің агенттеріне қол жеткізе алмайды.

Платформа команда өзі оқытатын немесе бейімдейтін төрт модельді пайдаланады: хабарламаны агенттерге бөліп, сенімділікті бағалайтын XLM-RoBERTa base көптілді энкодеріне негізделген маршрутизатор; хабарламадан тауарды, санды, тапсырыс нөмірін, қаланы және күнді шығаратын BiLSTM-CRF моделі; команданың орыс-қазақ-ағылшын диалогтарында QLoRA әдісімен бейімделген және барлық агенттерге ортақ ашық Qwen3.5-4B тілдік моделі; сатылымды болжайтын XGBoost моделі. Маршрутизатор сенімді болса, хабарламаны бір агентке береді, хабарламада екі тапсырма болса, оны екі агентке бөледі, ал сенімділік төмен болса, нақтылау сұрағын қояды немесе диалогты қызметкерге береді. Дерекқордағы кез келген әрекетті рөл құқықтарын, бизнес-ережелерді және клиенттің растауын тексеретін детерминирленген орындаушы жүзеге асырады.

Үш зерттеу сұрағы қойылды: XLM-RoBERTa base негізіндегі оқытылған маршрутизатор орыс, қазақ және ағылшын хабарламаларын промпт арқылы басқарылатын Qwen3.5-4B маршрутизаторы сияқты дәл бөле ала ма және қандай кідіріспен (RQ1); сенімділікке негізделген бейімделген маршруттау тұрақты маршруттаумен салыстырғанда тапсырманы сәтті орындау үлесін (TSR) арттыра ма (RQ2); маршрутизатордың артындағы мамандандырылған агенттер барлық құралдары бар бір агенттен жақсы жұмыс істей ме (RQ3). SINGLE, STATIC және ADAPTIVE конфигурациялары қолмен жазылған 230–300 сценарийде салыстырылады; сценарийлер саны Макнемар критерийі үшін қуат талдауымен негізделген.

Жұмыста пәндік саланы талдау, байланысты зерттеулерге шолу және ғылыми олқылық, зерттеу әдістемесі, платформа архитектурасы, технологиялық стекті негіздеу, талаптар және UML-модельдер берілген. Платформаның іске асырылған бөлігі және тесттердің нәтижелері сипатталған.

Түсіндірме жазба {{PAGES}} беттен тұрады, оның ішінде суреттер — {{FIGS}}, кестелер — {{TABS}}, формулалар — {{EQS}}, дереккөздер — {{REFS}}.

**ТҮЙІН СӨЗДЕР:** КӨПАГЕНТТІ ЖҮЙЕ, ҮЛКЕН ТІЛДІК МОДЕЛЬ, ХАБАРЛАМАЛАРДЫ МАРШРУТТАУ, СЕНІМДІЛІКТІ КАЛИБРЛЕУ, АТАЛҒАН НЫСАНДАРДЫ ТАНУ, LORA, САТЫЛЫМДЫ БОЛЖАУ, ШАҒЫН ЖӘНЕ ОРТА БИЗНЕС.

!pagebreak
#* ABSTRACT

In Kazakhstan, 69.1 % of operating small and medium-sized enterprises (SMEs) are individual entrepreneurs (as of 1 September 2025). This work develops an intelligent adaptive multi-agent platform that automates customer interaction and provides business analytics for such enterprises. A trained router distributes the messages of customers (WhatsApp, web chat) and of the owner (staff dashboard) among specialised agents: Consultant finds products and places orders after the customer's confirmation, Support answers questions about orders and delivery, Analytics gives the owner reports and the sales forecast, and SMM prepares drafts of posts. The router takes the sender's role into account, so a customer cannot reach the owner's agents.

The platform uses four models trained or fine-tuned by the team: a router based on the multilingual encoder XLM-RoBERTa base that assigns a message to agents and estimates its confidence; a BiLSTM-CRF model that extracts products, quantities, order numbers, cities and dates; the open language model Qwen3.5-4B, fine-tuned with QLoRA on the team's Russian–Kazakh–English dialogues and shared by all agents; and an XGBoost model that forecasts sales. When the router is confident, it sends a message to one agent; when a message contains two tasks, it splits it between two agents; when the confidence is low, it asks a clarifying question or hands the conversation to an employee. Every database action is performed by a deterministic executor that checks role permissions, business rules and customer confirmation, so that a model error cannot lead to an action outside the agent's permissions.

Three research questions are posed: whether the trained XLM-RoBERTa base router distributes Russian, Kazakh and English messages as accurately as Qwen3.5-4B used as a router with a prompt, and with what latency (RQ1); whether confidence-based adaptive routing increases the task success rate (TSR) compared with static routing (RQ2); and whether specialised agents behind the router perform better than one agent with all tools (RQ3). The configurations SINGLE, STATIC and ADAPTIVE are compared on 230–300 hand-written scenarios, a number justified by a power analysis for McNemar's test.

The work presents the analysis of the subject area, the review of related research and the research gap, the research methodology, the architecture of the platform, the justification of the technology stack, and the requirements with the UML models. It then describes the implemented part of the platform and the results of the test suite.

The explanatory note contains {{PAGES}} pages, {{FIGS}} figures, {{TABS}} tables, {{EQS}} formulas and {{REFS}} references.

**KEYWORDS:** MULTI-AGENT SYSTEM, LARGE LANGUAGE MODEL, MESSAGE ROUTING, CONFIDENCE CALIBRATION, NAMED ENTITY RECOGNITION, LORA, SALES FORECASTING, SMALL AND MEDIUM-SIZED ENTERPRISES.

!pagebreak
#* АННОТАЦИЯ

В Казахстане 69,1 % действующих субъектов малого и среднего бизнеса (МСБ) составляют индивидуальные предприниматели (на 1 сентября 2025 года). В работе разрабатывается интеллектуальная адаптивная мультиагентная платформа, которая автоматизирует взаимодействие с клиентами и обеспечивает бизнес-аналитику для таких предприятий. Обученный маршрутизатор распределяет сообщения клиентов (WhatsApp, веб-чат) и владельца (кабинет сотрудника) между специализированными агентами: Consultant подбирает товар и после подтверждения клиента оформляет заказ, Support отвечает на вопросы о заказах и доставке, Analytics даёт владельцу отчёты и прогноз продаж, SMM готовит черновики постов. Маршрутизатор учитывает роль отправителя, поэтому клиент не может обратиться к агентам владельца.

Платформа использует четыре модели, которые команда обучает или дообучает сама: маршрутизатор на основе многоязычного энкодера XLM-RoBERTa base, который определяет агента для сообщения и оценивает уверенность; модель BiLSTM-CRF, которая извлекает из сообщения товар, количество, номер заказа, город и дату; открытую языковую модель Qwen3.5-4B, дообученную методом QLoRA на собственных русско-казахско-английских диалогах и общую для всех агентов; модель прогноза продаж XGBoost. Если маршрутизатор уверен, он передаёт сообщение одному агенту; если в сообщении две задачи, делит его между двумя агентами; при низкой уверенности задаёт уточняющий вопрос или передаёт диалог сотруднику. Любое действие с базой данных выполняет детерминированный исполнитель, проверяющий права роли, бизнес-правила и подтверждение клиента.

Поставлены три исследовательских вопроса: распределяет ли обученный маршрутизатор на основе XLM-RoBERTa base сообщения на русском, казахском и английском так же точно, как Qwen3.5-4B в роли маршрутизатора с промптом, и с какой задержкой (RQ1); повышает ли адаптивная маршрутизация по уверенности долю успешно выполненных задач (TSR) по сравнению со статической (RQ2); работают ли специализированные агенты за маршрутизатором лучше, чем один агент со всеми инструментами (RQ3). Конфигурации SINGLE, STATIC и ADAPTIVE сравниваются на 230–300 сценариях, написанных вручную; их число обосновано анализом мощности для критерия Макнемара.

В работе представлены анализ предметной области, обзор связанных исследований и научный пробел, методология исследования, архитектура платформы, обоснование технологического стека, требования и UML-модели. Далее описаны реализованная часть платформы и результаты тестов.

Пояснительная записка содержит {{PAGES}} страниц, рисунков — {{FIGS}}, таблиц — {{TABS}}, формул — {{EQS}}, источников — {{REFS}}.

**КЛЮЧЕВЫЕ СЛОВА:** МУЛЬТИАГЕНТНАЯ СИСТЕМА, БОЛЬШАЯ ЯЗЫКОВАЯ МОДЕЛЬ, МАРШРУТИЗАЦИЯ СООБЩЕНИЙ, КАЛИБРОВКА УВЕРЕННОСТИ, ИЗВЛЕЧЕНИЕ ИМЕНОВАННЫХ СУЩНОСТЕЙ, LORA, ПРОГНОЗ ПРОДАЖ, МАЛЫЙ И СРЕДНИЙ БИЗНЕС.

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
