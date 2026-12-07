!pagebreak
#* INTRODUCTION

**Relevance of the topic.** For many small retail shops, messengers and social networks have become the main channel of communication with customers. Through WhatsApp, Telegram and Instagram buyers ask whether a product is in stock, place orders, ask about delivery and returns. In Kazakhstan these messages are written in Russian, in Kazakh and often in a mixture of the two languages [@borisov2025kkru]. The owner of a small shop usually answers them personally or with one or two employees, so the automation of typical requests has direct economic value for the business [@sharma2024smechatbots]. At the same time the owner needs to understand how the business is going: which goods are selling and how much to order next week. A platform that answers customers already sees every order and can therefore answer such analytical questions as well.

Agents based on large language models (LLMs) can conduct a dialogue, plan steps and call external tools [@wang2023agentsurvey; @yao2023react]. Multi-agent systems, in which specialised agents divide roles and tasks, are the next step of this development [@guo2024massurvey; @wu2023autogen; @hong2024metagpt]. However, the benefit of multiple agents is not guaranteed: a single agent with a good instruction can match a discussion between several agents [@wang2024rethinking], the advantage of multi-agent systems shrinks as models become stronger [@gao2025singleormulti], and multi-agent systems often fail because of coordination and verification errors [@cemri2025mast].

For small businesses three practical constraints are added. First, most published results were obtained with large proprietary models that are paid per request and require customer data to be sent to a third party; narrow repetitive agentic tasks can instead be solved by small models that are cheaper and can be controlled by the business itself [@belcak2025slm]. Second, tool-calling and customer-support agents are evaluated mainly in English [@yao2024taubench; @wang2025ecombench], while Kazakh remains a language with limited resources [@koto2025sherkala]. Third, an erroneous tool call in a shop means a wrong order or reservation, so safety cannot depend on the quality of the model alone.

**Problem statement.** There is no open, affordable solution for SMEs that automates customer conversations in Russian and Kazakh, performs real business operations safely, gives the owner analytics in the same interface and does not depend on proprietary LLM APIs. It is also not known whether an adaptive multi-agent organisation actually improves the result of a small open model compared with a single agent and with rule-based routing.

**Aim of the project** is to develop and experimentally evaluate an intelligent multi-agent platform for customer interaction automation and business process analytics in SMEs, in which the key intelligent components are models trained by the team.

**Objectives:**

1. Analyse the subject area, existing multi-agent, routing, tool-calling and forecasting approaches, and identify the research gap.
2. Specify functional and non-functional requirements and design the architecture of the platform: data model, business tools, Business Brain and security.
3. Build a multilingual (Russian, Kazakh, English) annotated dataset of retail customer messages and a hand-written test set.
4. Develop and train the team's own models: an agent router with calibrated confidence and a named entity recogniser trained from scratch, a LoRA adapter for an open LLM, and a sales forecasting model.
5. Implement the platform and an orchestrator with three modes: SINGLE, STATIC and ADAPTIVE.
6. Conduct a controlled experiment comparing the three modes and evaluate each model against simple baselines.
7. Assess the economic effectiveness of the platform for a small retail business.

**Object of the project** is the process of customer interaction and business analytics in small and medium-sized retail enterprises.

**Subject of the project** is the models, algorithms and software architecture of adaptive multi-agent orchestration with own trained models and a safe tool execution layer.

**Research questions.** RQ1: with the same model and tools, does adaptive orchestration with a trained router give a higher task success rate (TSR) than a single agent and static routing? RQ2: how much does LoRA fine-tuning of a small open LLM on the team's dataset improve the choice of the tool and its arguments compared with the base model? RQ3: how do the results depend on the message language (Russian, Kazakh, mixed) and on the scenario difficulty?

**Research methods.** The project follows the design science research approach, in which an artefact is built and evaluated iteratively [@hevner2004dsr; @peffers2007dsrm], and the rules of controlled experimentation in software engineering [@wohlin2012experimentation]. Requirements engineering and UML 2.5 modelling are used for design; supervised learning, parameter-efficient fine-tuning and time-series backtesting are used for the models; paired statistical tests are used for the evaluation.

**Scientific novelty** of the project:

- a controlled comparison of single-agent, static and adaptive multi-agent orchestration on a small open model in a retail domain with state-changing tools and Russian–Kazakh messages;
- an adaptive orchestrator in which the choice of the agent, the clarification and the escalation are decided by a router trained from scratch with calibrated confidence, not by a proprietary LLM;
- a multilingual retail dataset with intent, entity, agent and tool-call annotation and a hand-written test set that does not overlap with the training data generator.

**Practical significance.** The platform allows a small shop to answer customers around the clock in its own messengers, to perform catalogue, stock and order operations under explicit permission and confirmation checks, to hand difficult cases to an employee with the full context, and to receive sales reports and demand forecasts. All models run on open weights, so customer data does not have to be sent to external LLM providers, which simplifies compliance with the Law of the Republic of Kazakhstan on personal data [@kzlaw2013personaldata].

**Team and contribution.** The project is carried out by a team of three students: Omirzak Erbarak, Kenebay Atilla and Aralbayev Bexultan.

**Structure of the presented part.** This part of the explanatory note (30 % of the diploma project) consists of the introduction, the theoretical section and the list of references. Subsection 1.1 analyses the problem; subsection 1.2 reviews the related research and formulates the research gap; subsection 1.3 presents the research methodology and the design of the experiment; subsection 1.4 describes the architecture of the platform and the own models; subsection 1.5 justifies the technology stack and the base language model; subsection 1.6 specifies the requirements and the UML models. The implementation, the experimental results and the economic effectiveness are presented in the next parts of the project.