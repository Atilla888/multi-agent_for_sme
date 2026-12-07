!pagebreak
#* CONCLUSION

The diploma project addresses the automation of customer interaction and business process analytics in small and medium-sized retail enterprises that serve customers in messengers in Russian and Kazakh.

The following results have been obtained:

1. The subject area and related work were analysed. It was shown that the benefit of multi-agent organisation is not guaranteed, that published comparisons rely on large proprietary models and English data, and that no open dataset exists for Kazakh retail intents and retail entities. This defines the research gap addressed by the project.
2. Functional and non-functional requirements were specified, and the architecture of the platform was designed: a multi-tenant data model with row-level security, a closed registry of ten validated business tools, the Business Brain context service with retrieval, and the principle "the agent proposes, the executor executes".
3. The multilingual dataset with intent, entity, agent and tool-call annotation and the hand-written test set were designed.
4. The team's own models were designed: an agent router with calibrated confidence and a BiLSTM-CRF entity recogniser trained from scratch, a QLoRA adapter for the open Qwen3.5-4B model, and an XGBoost sales forecast with backtesting; each model has a baseline and metrics.
5. The platform core was implemented and covered by automated tests: data, security, tools, Business Brain, agent runtime, staff dashboard and a WhatsApp demonstration channel. The orchestrator with three modes was designed.
6. The methodology of the controlled experiment comparing SINGLE, STATIC and ADAPTIVE orchestration was defined, including scenarios with reference final states, metrics and paired statistical tests.
7. The method of assessing the economic effectiveness for a small retail business was defined; its indicators depend on the share of automatically resolved requests measured in the experiment.

[[PH: Answers to RQ1–RQ3 and the degree to which the aim has been achieved, after the experiments.]]

Directions for further work are the use of real customer messages collected with consent, extension to other retail domains, comparison with large models as an upper bound, and resuming a case automatically after a human decision.

!pagebreak
#* LIST OF REFERENCES

{{REFERENCES}}

!pagebreak
#A APPENDIX A|(informative)|Format of the agent decision
The agent returns every decision as one JSON object. The executor validates it against the schema before any action. Example of a decision of the Sales agent for the message "Есть ли зелёный чай 100 г? Нужно 2 пачки, доставка в Алматы":

!code
{
  "decision": "call_tool",
  "agent": "sales",
  "confidence": 0.91,
  "reason_code": "AVAILABILITY_CHECK",
  "tool": {
    "name": "check_inventory",
    "arguments": { "product_query": "green tea 100 g", "quantity": 2 }
  },
  "reply_to_customer": null
}
!endcode

Allowed values of the field decision: answer, call_tool, clarify, handoff, escalate, finish. For the decision handoff the field target_agent is required; for escalate the field escalation_reason is required. Write tools (create_order, reserve_inventory) are executed only after the customer's explicit confirmation, which the executor checks independently of the model.

!pagebreak
#A APPENDIX B|(mandatory)|Distribution of work in the team
[[PH: Draft based on the team's earlier distribution of tasks. The team must confirm it and add the owners of the dataset and of the LoRA fine-tuning; the table must match the commit history.]]

!table contrib|Contribution of the team members|grid|4,12
| Student | Area of responsibility |
| Omirzak Erbarak | Orchestrator and its three modes; adaptive routing policy (intent and confidence); integration of business tools; experiment harness and statistical analysis |
| Kenebay Atilla | Business Brain and retrieval; data model and row-level security; channel layer (WhatsApp, Telegram, Instagram, web chat) and security (Keycloak, RBAC, audit); staff dashboard |
| Aralbayev Bexultan | Analytics agent and sales reports; sales forecasting model and backtest; human escalation; evaluation scenarios |

!pagebreak
#A APPENDIX C|(informative)|Project schedule
!fig diag:gantt_en.png|16.5|Project schedule, December 2026 – May 2027 (weeks from 7 December 2026)|gantt

!table plan|Stages of the project|grid|1,7,2,6
| No. | Stage | Hours | Main result |
| 0 | Agreement with examiners, roles, accounts | 6 | Confirmed scope of own work |
| 1 | Dataset and hand-written test set | 45 | Annotated corpus, test set, data card |
| 2 | Router and NER | 45 | Trained models, comparison with baselines |
| 3 | LLM with LoRA | 50 | Adapter, evaluation, inference server |
| 4 | Own orchestrator | 55 | SINGLE, STATIC, ADAPTIVE modes |
| 5 | Experiments | 50 | Results tables and statistics |
| 6 | Sales forecast and interface | 60 | Forecast service, live dashboard screens |
| 6b | Social channels | 40 | Telegram, WhatsApp and Instagram on own models |
| 7 | Explanatory note | 170 | Final text formatted according to GOST |
| 8 | Defence | 25 | Slides, demo video, rehearsal |
