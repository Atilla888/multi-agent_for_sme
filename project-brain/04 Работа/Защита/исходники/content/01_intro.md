!pagebreak
#* INTRODUCTION

**Relevance of the topic.** Small and medium-sized enterprises (SMEs) in Kazakhstan are mostly very small businesses: on 1 September 2025, 69.1 % of the 2.17 million operating SMEs were individual entrepreneurs [@stat2025sme]. Their customers ask about the availability of products, place orders, and ask about delivery, payment and returns; in e-commerce such requests fall into a limited set of recurring categories [@bitext_retail]. Bilingualism is characteristic of Kazakhstan, and switching between Kazakh and Russian is a common feature of communication between bilingual speakers [@borisov2025kkru]. Small enterprises also use analytical software much less than large ones [@eurostat2026ebusiness], although the owner needs sales reports and forecasts.

Agents based on large language models (LLMs) can conduct a dialogue, plan steps and call external tools, that is, functions of the business system such as a search in the catalogue or the creation of an order [@yao2023react]. Multi-agent systems divide such work among specialised agents and need a component that decides which agent receives a message [@wu2023autogen]. In AutoGen, for example, the next speaker can be selected by an LLM [@wu2023autogen], which requires a call of a language model for every message before any work is done. In addition, splitting the work among several agents does not by itself guarantee a better result: a single agent with a good instruction can match several agents [@wang2024rethinking], the advantage of multi-agent systems shrinks as models become stronger [@gao2025singleormulti], and multi-agent systems often fail because of coordination errors [@cemri2025mast]. Benchmarks with business tools show that even GPT-4o succeeds on fewer than half of the τ-bench tasks [@yao2024taubench] and reaches 10–20 % on the pass^3 metric of ECom-Bench [@wang2025ecombench]. This project studies a small open model with 4 billion parameters that a business can host itself.

**Problem statement.** For an SME, a multi-agent platform is useful only if messages reach the right agent cheaply and reliably in Russian, Kazakh and English, and if the system recognises the messages that it cannot route with confidence. It is not known whether a small trained router can replace an LLM as the router of such a platform, whether using its confidence to split, clarify or hand off a message increases the share of correctly solved tasks, and whether specialised agents behind the router solve tasks better than one agent with all tools.

**The aim of the project** is to develop an intelligent adaptive multi-agent platform for customer interaction automation and business analytics in SMEs, in which a trained router distributes the messages of customers and of the owner among specialised agents, and to evaluate experimentally the router and the effect of adaptive routing and of agent specialisation.

**Objectives:**

1. Analyse the existing approaches to LLM agents, multi-agent orchestration, request routing and sales forecasting, and identify the research gap.
2. Specify the requirements and design the architecture of the platform: the router, the specialised agents and their tools, the data model and the security layer.
3. Build a Russian–Kazakh–English annotated dataset of customer and owner messages and hand-written test sets.
4. Train the team's own models: the router based on XLM-RoBERTa base with calibrated confidence, the BiLSTM-CRF entity recogniser, the QLoRA adapter of Qwen3.5-4B shared by the agents and the XGBoost sales forecasting model.
5. Implement the platform: the Consultant, Support, Analytics and SMM agents, the handoff to a person and the tool execution layer.
6. Conduct the experiments that answer the research questions RQ1–RQ3.
7. Assess the economic effectiveness of the platform for a small business.

**The object of the project** is the process of customer interaction and business analytics in small and medium-sized enterprises.

**The subject of the project** is the routing of messages among specialised LLM agents by a small trained model with calibrated confidence, and the organisation of the agents behind it.

**Research questions.**

- **RQ1.** Can a router fine-tuned from the multilingual encoder XLM-RoBERTa base distribute messages in Russian, Kazakh and English among the agents as accurately as Qwen3.5-4B used as a router with a prompt, and with what latency? The router is compared with the prompted model without examples (zero-shot) and with several examples (few-shot) by accuracy, Macro-F1, calibration error and latency.
- **RQ2.** Does adaptive routing, which uses the router's confidence, increase the task success rate (TSR) compared with static routing, which always sends a message to the single most probable agent?
- **RQ3.** Do specialised agents behind the router solve tasks better than one agent that has all tools? The comparison uses TSR and tool-call accuracy.

The three questions correspond to three configurations of the platform: SINGLE (one agent with all tools), STATIC (router, always the most probable agent) and ADAPTIVE (router with the confidence rule).

**Research methods.** The project follows the design science research approach, in which an artefact is built and evaluated [@hevner2004dsr; @peffers2007dsrm], and the rules of controlled experimentation in software engineering [@wohlin2012experimentation]. Requirements engineering and UML 2.5 modelling are used for design; supervised learning, parameter-efficient fine-tuning and time-series backtesting for the models; paired statistical tests for the evaluation.

**Scientific novelty** of the project:

- a comparison of a trained XLM-RoBERTa base router with a prompted LLM router of the same platform in accuracy, calibration and latency on Russian, Kazakh and English messages of customers and of a business owner;
- a confidence-based routing rule that sends a message to one agent, splits a message with two tasks between two agents, asks a clarifying question or hands the conversation to a person, and its paired evaluation against static routing;
- a paired evaluation of specialised agents behind the router against a single agent with all tools on state-changing business tasks with a small open model;
- a Russian–Kazakh–English dataset of customer and owner messages with routing, entity and tool-call annotation and test sets written independently of the data generator.

**Practical significance.** The platform allows a small business to answer customers around the clock in its own messengers, to perform catalogue, stock and order operations under explicit permission and confirmation checks, to hand difficult cases to an employee with the full context, and to give the owner sales reports, forecasts and drafts of social-media posts. All models have open weights and can run on infrastructure chosen by the business, so customer messages are not sent to external LLM providers, which simplifies compliance with the Law of the Republic of Kazakhstan on personal data [@kzlaw2013personaldata].

**Team and contribution.** The project is carried out by a team of three students: Omirzak Erbarak, Kenebay Atilla and Aralbayev Bexultan.

**Structure of the work.** The explanatory note consists of the introduction, the theoretical section, the section on the implementation of the platform and the preparation of the experiment, and the list of references. Subsection 1.1 analyses the problem; subsection 1.2 reviews the related research and formulates the research gap; subsection 1.3 presents the research methodology and the design of the experiment; subsection 1.4 describes the architecture of the platform, its agents and the team's own models; subsection 1.5 justifies the technology stack and the base language model; subsection 1.6 specifies the requirements and the UML models. Section 2 describes the implemented platform: the organisation of the code (2.1), the data layer and tenant isolation (2.2), the tool executor (2.3), the agent runtime (2.4), the Business Brain and document retrieval (2.5), the channels and the staff dashboard (2.6), the testing (2.7) and the preparation of the experiment (2.8).
