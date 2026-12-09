# How the team writes the hand-written test set

The note (§1.3.3) requires an utterance-level test set of **300–500** customer and owner
messages, written by hand and **never used for training**. It measures the router (RQ1), the NER
and tool-call accuracy. The generated data in this folder is only for training and validation.
Scores on it are inflated because the models see the same templates. This guide covers the
utterance set only. The scenario set (230–300 dialogues for H2/H3) is a separate artefact.

## 1. Who writes, and what they must not see

- Writers **do not open** `templates.py`, `generate_messages.py`, `sample.jsonl` or
  `generated/`. Someone who has read the templates will copy their wording without noticing.
  Pick writers who have not worked on the generator, or have them write before they look at it.
- Write from the situation, not from a label. Imagine a real customer of a sneaker shop in
  Almaty writing in WhatsApp or Telegram, or the owner writing to their assistant. Use
  `data/sneaker_dataset` (products, prices, order numbers 100000–156388, cities, policies) so
  the reference tool calls can be checked against the database.
- Do not use real customer messages. Personal data law (note §1.3.3) applies.

## 2. What to cover (target 400 utterances)

| Slice | Share | Notes |
|---|---|---|
| Language | ru 35%, kk 25%, mix kk-ru 25%, en 15% | "mix" means switching inside the message, the way people really write (Latin brand names, Russian verbs, Kazakh particles) |
| Sender | customer ~75%, owner ~25% | The router input includes the role |
| Classes | each of Consultant, Support, Human, Analytics, SMM ≥ 40 | Human includes returns, exchanges, complaints, cancellations and order changes |
| Two tasks | ≥ 15% | e.g. a status question plus an availability question in one message |
| Ambiguous / hard | ≥ 10% | sizes vs quantities ("42" vs "2 пары"), a model name that is also a number ("530", "9060"), no order number given, sarcasm, a question about a product we do not sell |
| Out of scope | ≈ 5% | weather, jokes, exchange rates. The routing set is empty |
| Noise | as it comes | typos, no capitals, Kazakh written without ә/і/ң/ғ/ү/ұ/қ/ө/һ, emojis, voice-to-text style. Do not clean them up |

Add things the generator does not produce. For example: several products in one message; dates
like "до пятницы" or "к новому году"; addresses with street names; prices in the message;
Kazakh in Latin script; messages split over two lines; replies to an earlier message ("а 43?").

## 3. Annotation format

Use the same JSONL schema as the generated data (`schema.json`). For the test set:
`source: "handwritten-v1"`, `split: "test"`, `template_ids: ["handwritten"]`,
`machine_translated: false`. The extra split value means the test file is validated separately.
Each line needs:

- `routing`: the set of agents that should act (empty for out of scope).
- `entities`: character spans with types PRODUCT, QTY, ORDER_ID, CITY, DATE.
- `tool_calls`: the reference calls with real IDs from `data/sneaker_dataset`.
- `gold`: the facts the answer must contain, where they can be computed.

**Entity rules** (the same as the generator, so scores are comparable):

- PRODUCT is the model name as written, with the brand if present ("адидас самба",
  "NB 9060"). Colour and size are **not** part of the span.
- A bare size ("42", "42-го размера") is **not** QTY. QTY is a number of items, with the unit
  ("2 пары", "екі жұп", "2 шт").
- ORDER_ID is the number only, without "№"/"#". A full tracking reference
  ("COURIER-ALA-129274") is one ORDER_ID span.
- CITY is the city word as inflected ("Астану", "Астанаға"), without the preposition ("в", "to").
- DATE is the time expression without a leading preposition ("за [прошлую неделю]"). A range is
  one span ("[с 1 по 15 ноября]"). Kazakh case endings stay inside the span ("[өткен аптада]").

Annotate in a spreadsheet or Label Studio, then export to JSONL. Check every file against the
schema:

```bash
uv run --no-project --with jsonschema python -c "import json,jsonschema,sys; s=json.load(open('data/messages/schema.json')); s['properties']['split']['enum'].append('test'); v=jsonschema.Draft202012Validator(s); [v.validate(json.loads(l)) for l in open(sys.argv[1])]; print('ok')" test_set.jsonl
```

## 4. Near-duplicate check (required before freezing)

Every test utterance is compared with **all** training and validation data, generated and
external, using the Jaccard index of character 5-gram sets (lower case, Kazakh letters folded,
punctuation removed):

```bash
python data/messages/near_duplicates.py --test test_set.jsonl \
  --train data/messages/generated/train.jsonl data/messages/generated/val.jsonl \
  --threshold 0.5 --report near_duplicates.csv
```

- **≥ 0.8**: rewrite the utterance. It is effectively a copy.
- **0.5–0.8**: two people look at the pair in `near_duplicates.csv`. Rewrite it if the
  structure is the same and only the slot values differ (e.g. "Есть самбы 42 размера?" vs
  "Есть самбы 43 размера?"). Keep it if only a common short phrase matches.
- For reference: the generated validation split (template-disjoint) has **0 of 1,200** pairs
  ≥ 0.8 and **41 of 1,200** ≥ 0.5 against the training split.
- Report the number of rewrites and the final maximum similarity in the thesis.
- Run it again whenever training data changes, e.g. when Bitext translations are added.

## 5. Double annotation and agreement (20%)

1. Draw a random 20% of utterances (at least 80) with a fixed seed. Stratify by language.
2. A **second annotator** labels them independently: routing, entities and tool calls. They do
   not see the first annotator's labels.
3. Report Cohen's κ:
   - **Routing**: κ per class (Consultant, Support, Human, Analytics, SMM), each a binary
     yes/no per utterance, plus the mean. Multi-label sets have no single κ, so per-class
     binary κ is the standard choice.
   - **Entities**: κ on token-level BIO tags over all tokens of the subset. Also give the
     exact-span F1 between the two annotators, because κ on mostly-"O" tokens looks high.
   - **Tool calls**: % agreement on the tool name sequence (κ is not meaningful here).
4. Interpretation (Landis & Koch): κ ≥ 0.8 is good. If any class is **< 0.7**, the guideline is
   unclear. Fix this guide, re-annotate that class, and report both values.
5. Disagreements are resolved by discussion. A third person decides if needed. The resolved
   label goes into the test set.

Compute κ with `sklearn.metrics.cohen_kappa_score`.

## 6. Kazakh check by a native speaker

Every `kk` and `mix` utterance is read by a native Kazakh speaker who did not write it. They
check:

- that it reads as something a real person in Kazakhstan would write;
- the case endings on cities and dates;
- that the code-switching pattern is natural.

They fix the text, and the entity spans are then re-checked. Record their name and the date in
`test_set_meta.json`. The generated `kk`/`mix` training rows carry `needs_review: true` for the
same reason: their templates were written by a non-native author. A native speaker should also
review `templates.py` (148 Kazakh and mixed templates). That improves all 4,844 generated
kk/mix rows at once.

## 7. Freeze

- Put the file under `data/messages/test/` together with `test_set_meta.json`. The meta file
  records writers, annotators, κ values, the near-duplicate summary, the native-speaker check
  and the date.
- Once frozen, the test set is not edited. Errors found later go into an errata list, and the
  score is reported on both versions.
- Never train, tune thresholds or choose prompts on the test set. Use the generated validation
  split, or a separate hand-written dev set, for that.
