# Handover: continue the experiment work (2026-12-09)

Paste the prompt at the bottom into Claude Code on the second account, inside a fresh clone of `Atilla888/multi-agent_for_sme`.

## Where things stand

- **Current diploma text:** the 53-page note `project-brain/04 Работа/Защита/Пояснительная записка (EN).pdf` on `experiment/base`. The older drafts on `claude/project-thread-magit3` and `План диплома.md` are outdated.
- **Treat the design as open.** The agent set, router classes and the tool registry (10 tools + planned `draft_post`) were inherited from earlier code. They are not fixed.
- **Goal now:** test the hypotheses (RQ2 ADAPTIVE vs STATIC, RQ3 STATIC vs SINGLE, on TSR) with the Claude API as a development stand-in, using about $100 of credits. Don't wait for the team's own models (XLM-RoBERTa router, Qwen3.5-4B + QLoRA). Everything goes through the provider and router interfaces, so those models can replace Claude later.
- **Customers can write from any messenger**, not only WhatsApp.
- **Commit rule:** never add `Co-Authored-By` or other Claude attribution lines to commits or PRs.

## Branches (all pushed, none merged)

| Branch | What it holds | Unit tests |
|---|---|---|
| `experiment/base` | `main` + the demo branch merged; storage is Cloudflare R2 (`S3_*` env vars), the agent role is Consultant | 116 pass |
| `claude/bench-claude-954183` | Orchestrator (SINGLE/STATIC/ADAPTIVE, swappable router, Claude as the interim router), scenario runner, TSR scoring (formula 1.1), USD cap, 30 pilot scenarios | 155 pass |
| `claude/dataset-d2e7f4` | `make demo-data` (sneaker store, 56k orders, with a row-count check); `make messages` (10,000 labelled ru/kk/en/mix messages); `data/messages/SOURCES.md`, `TEST_SET_GUIDE.md` | 116 + 11 pass |
| `claude/onec-integration-6b043a` | `platform_backend/integrations/onec`: CommerceML + OData import, idempotent sync, order export; `docs/integrations/1C.md`. Not checked against a real 1C database | 165 pass |
| `claude/intelligent-hopper-750343` | Messenger adapter layer: WhatsApp and Telegram on one interface, Instagram Direct, a config-only generic adapter (Viber example), `docs/ADDING_A_MESSENGER.md`. Not tested live | 144 pass |

**Merge note:** the 1C branch and the messenger branch both add migration `0008` with `down_revision` `0007`. Renumber one of them when merging. Both branches also touch `api/app.py`, `repositories/postgres.py` and `tests/integration/test_schema.py`.

## Next steps, in order

1. **Credentials.** The pilot never ran because the machine had none. Run `ant auth login`, or export `ANTHROPIC_API_KEY`, in your own terminal. Don't paste a key into chat.
2. **Model choice** for the pilot (30 scenarios × 3 modes; cap $40): Opus 5.5 ≈ $26, Sonnet 5.5 ≈ $13, Haiku 5.5 ≈ $0.65. The choice is the user's. Run the one-scenario smoke test first (cap $2), then the pilot with `--yes`. The commands are in the bench branch.
3. **Fix the gaps that skew TSR**, ideally before the pilot:
   - No tool finds an order by its number or lists a customer's orders, so scenarios put internal UUIDs in customer text.
   - Product search is plain English text matching ("White 42" finds nothing).
   - The confirmation prompt and the receipt after a write are fixed English text.
   - The router's probabilities are stated by Claude, not calibrated.
   - The live inbox doesn't use the orchestrator yet; it records every run as SINGLE.
4. **Merge** the four branches into `experiment/base`, with the migration renumbering above. Ask the user before merging into `main`.
5. **Team tasks:**
   - A native speaker reviews the 4,844 kk/mix messages.
   - The team writes the hand-written test set and the 230–300 main scenarios, following `TEST_SET_GUIDE.md`.
6. **Weak document search in Russian.** RAG uses an English-only embedding model, so swap in a multilingual one.

## Prompt for the second account

```
Read docs/HANDOVER.md on branch experiment/base of this repo and continue from "Next steps".
I'm the project owner. Act as coordinator: split independent work into parallel sessions/agents,
verify their results yourself before reporting. Ask me before any paid API run over $2, before
merging into main, and before pushing. Never add Claude attribution lines to commits.
```
