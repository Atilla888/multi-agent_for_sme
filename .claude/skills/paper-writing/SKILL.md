---
name: paper-writing
description: Use when drafting, revising, reviewing or checking the diploma's scientific paper (adaptive vs single vs static multi-agent for SME retail). Follows the PaperOrchestra workflow adapted in project-brain.
---

# Writing the diploma paper

The paper's files live in `project-brain/04 Работа/Статья/`. Read these first:

- `Процесс написания.md`: the workflow (adapted from google-research/paper-orchestra).
- `Структура статьи.md`: the outline (sections, literature clusters, figure plan).
- `idea.md`: the only source for what the method is.
- `experimental_log.md`: the only source for numbers.

Write project-brain notes in Russian. The paper's own language depends on the chosen venue; check `Структура статьи.md`.

## Roles (one pass per role, never mixed in one pass)

1. **Outline:** update `Структура статьи.md` from `idea.md`, the log and the venue rules. Every dataset, model, metric, optimizer and statistical test gets a citation hint.
2. **Literature:** search OpenAlex, Semantic Scholar and arXiv per cluster. Verify each paper (title, authors, year, DOI or arXiv id) against a real record before adding it to `references.bib`. Unverified papers are not cited. Never claim to beat a paper that the experiments did not compare against. Papers newer than the experiment start are concurrent work.
3. **Figures:** plots come from scripts reading the log or result CSVs, committed to the repo. Captions describe only what the figure shows.
4. **Sections:** method from `idea.md`, results from `experimental_log.md`. Copy numbers; never estimate, round differently or invent them. If a number is missing, leave a visible `TODO(log)` marker.
5. **Reviewer:** score the draft 1-10 on the AgentReview rubric (soundness, novelty, clarity, evidence) with strengths, weaknesses and questions.
6. **Revision:** address the review. If the reviewer's score drops, revert to the previous version. At most 3 cycles. Requests for new experiments go to a list for the team, not into the text. Keep the Limitations section honest and explicit (synthetic data, one domain, small model, Kazakh quality).

## Hard rules

- No number without a row in `experimental_log.md`.
- No citation without verification.
- The thesis forbids presenting an LLM API wrapper as the authors' own work: describe the trained models (router, NER, LoRA) as the contribution, and any external API only as an optional upper-bound baseline.
- No Claude Co-Authored-By lines or other Claude signatures in commits or PRs in this repo.
