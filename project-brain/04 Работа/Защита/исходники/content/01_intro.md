!pagebreak
#* INTRODUCTION

**Relevance of the topic.** For many small and medium-sized businesses, messengers and social networks have become the main channel of communication with customers. Through WhatsApp, Telegram and Instagram buyers ask whether a product is in stock, place orders, ask about delivery and returns. In Kazakhstan these messages are written in Russian, in Kazakh and in a mixture of the two, since Kazakh–Russian code-switching is common [@borisov2025kkru]. The owner of a small business usually answers them personally or with one or two employees, so the automation of typical requests has direct economic value for the business [@sharma2024smechatbots]. At the same time the owner needs to understand how the business is going: which goods are selling and how much to order next week. A platform that answers customers stores the orders placed through it and can therefore answer such analytical questions as well.

Agents based on large language models (LLMs) can conduct a dialogue, plan steps and call external tools [@wang2023agentsurvey; @yao2023react]. Multi-agent systems, in which specialised agents divide roles and tasks, are the next step of this development [@wu2023autogen; @hong2024metagpt]. However, the benefit of multiple agents is not guaranteed: a single agent with a good instruction can match a discussion between several agents [@wang2024rethinking], the advantage of multi-agent systems shrinks as models become stronger [@gao2025singleormulti], and multi-agent systems often fail because of coordination and verification errors [@cemri2025mast].

For small businesses three practical constraints are added. First, most published results were obtained with large proprietary models that are paid per request and require customer data to be sent to a third party; a small open model that the business can host itself avoids both problems, but its ability to serve as an agent has to be shown. Second, tool-calling and customer-support agents are evaluated mainly in English and Chinese, not in Russian or Kazakh [@yao2024taubench; @wang2025ecombench]. Third, an erroneous tool call in a business means a wrong order or reservation, so safety cannot depend on the quality of the model alone.

**Problem statement.** In the reviewed literature and open-source projects we found no solution for SMEs that automates customer conversations in Russian and Kazakh, performs real business operations safely, gives the owner analytics in the same interface and does not depend on proprietary LLM APIs. It is also not known whether an adaptive multi-agent organisation actually improves the result of a small open model compared with a single agent and with rule-based routing.

**The aim of the project** is to develop and experimentally evaluate an intelligent multi-agent platform for customer interaction automation and business process analytics in SMEs, in which the key intelligent components are models trained by the team.

**Objectives:**

1. Analyse the subject area, existing multi-agent, routing, tool-calling and forecasting approaches, and identify the research gap.
2. Specify functional and non-functional requirements and design the architecture of the platform: data model, business tools, Business Brain and security.
3. Build a multilingual (Russian, Kazakh, English) annotated dataset of customer messages and a hand-written test set.
4. Develop and train the team's own models: an agent router with calibrated confidence and a named entity recogniser trained from scratch, a LoRA adapter for an open LLM, and a sales forecasting model.
5. Implement the platform and an orchestrator with three modes: SINGLE, STATIC and ADAPTIVE.
6. Conduct a controlled experiment comparing the three modes and evaluate each model against simple baselines.
7. Assess the economic effectiveness of the platform for a small business.

**The object of the project** is the process of customer interaction and business analytics in small and medium-sized enterprises.

**The subject of the project** comprises the models, algorithms and software architecture of adaptive multi-agent orchestration with the team's own trained models and a safe tool execution layer.

**Research questions.** RQ1: does the orchestration mode (SINGLE, STATIC, ADAPTIVE) affect the task success rate (TSR) when the model, the adapter, the tools and the scenarios are fixed? RQ2: does LoRA fine-tuning of a small open LLM on the team's dataset increase the accuracy of the tool and argument choice compared with the base model? RQ3 (exploratory): how do the results depend on the message language (Russian, Kazakh, mixed) and on the scenario difficulty?

**Research methods.** The project follows the design science research approach, in which an artefact is built and evaluated iteratively [@hevner2004dsr; @peffers2007dsrm], and the rules of controlled experimentation in software engineering [@wohlin2012experimentation]. Requirements engineering and UML 2.5 modelling are used for design; supervised learning, parameter-efficient fine-tuning and time-series backtesting are used for the models; paired statistical tests are used for the evaluation.

**Scientific novelty** of the project:

- the design of a paired, pre-specified comparison of single-agent, rule-routed and classifier-routed multi-agent orchestration of the same small open LLM on customer-service tasks with state-changing tools and Russian, Kazakh and code-switched messages, with success defined by the final database state, the absence of forbidden actions, the expected outcome and the facts in the reply;
- the use of a temperature-calibrated router trained from scratch as the source of the route, clarify and escalate decisions in an LLM multi-agent system, evaluated against keyword rules and against a single agent;
- a Russian–Kazakh customer-service dialogue dataset with intent, entity, agent and tool-call annotation and a test set written independently of the data generator.

**Practical significance.** The platform allows a small business to answer customers around the clock in its own messengers, to perform catalogue, stock and order operations under explicit permission and confirmation checks, to hand difficult cases to an employee with the full context, and to receive sales reports and demand forecasts. Because all models have open weights, they can be deployed on infrastructure chosen by the business, so customer messages need not be sent to external LLM providers, which simplifies compliance with the Law of the Republic of Kazakhstan on personal data [@kzlaw2013personaldata].

**Team and contribution.** The project is carried out by a team of three students: Omirzak Erbarak, Kenebay Atilla and Aralbayev Bexultan.

**Structure of the work.** The explanatory note consists of the introduction, the theoretical section, the section on the implementation of the platform and the preparation of the experiment, and the list of references. Subsection 1.1 analyses the problem; subsection 1.2 reviews the related research and formulates the research gap; subsection 1.3 presents the research methodology and the design of the experiment; subsection 1.4 describes the architecture of the platform and the team's own models; subsection 1.5 justifies the technology stack and the base language model; subsection 1.6 specifies the requirements and the UML models. Section 2 describes the implemented platform: the organisation of the code (2.1), the data layer and tenant isolation (2.2), the tool executor (2.3), the agent runtime (2.4), the Business Brain and document retrieval (2.5), the channels and the staff dashboard (2.6), the testing (2.7) and the preparation of the experiment (2.8).