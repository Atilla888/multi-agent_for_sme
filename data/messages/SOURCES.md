# Open sources for the message dataset

Checked on 2026-12-09 against the primary page of each dataset (Hugging Face card or API licence
field, GitHub LICENSE/NOTICE, or the paper). Nothing below is downloaded or stored in this
repository yet. **Check the licence again before you download a source**: cards change, and
several ISSAI datasets are gated (you accept terms on Hugging Face).

The generated set in this folder (`generate_messages.py`) uses **none** of these sources. It is
built only from the synthetic sneaker store (`data/sneaker_dataset`), so it carries no external
licence obligations. The table says where each source fits once the team adds it.

| Source | Licence (verified at) | Size, languages | Labels | Use in this project | Restrictions |
|---|---|---|---|---|---|
| [Bitext Retail eCommerce LLM Chatbot](https://huggingface.co/datasets/bitext/Bitext-retail-ecommerce-llm-chatbot-training-dataset) | CDLA-Sharing-1.0 (HF card) | 44,884 pairs, 46 intents; **en only** | intent, category, instruction/response | Closest intent match (track_order, availability, return_product, refund_status, delivery_time, payment_methods). Map intents to our classes, translate to ru/kk, add as paraphrase seeds | Share-alike on the **data**: translated or modified Bitext rows that we publish stay CDLA-Sharing-1.0 with attribution and a change notice. Trained models are "Results" and are not bound (§3.5). Keep Bitext-derived rows in a separate file from our own data |
| [Bitext Customer Support LLM Chatbot](https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset) | CDLA-Sharing-1.0 (HF card and API) | 26,872 pairs, 27 intents; en only | intent, category, slot placeholders | Generic support phrasing (complaints, contact a human, cancel order) for Human and Support | Same as above |
| [Amazon MASSIVE 1.1](https://huggingface.co/datasets/AmazonScience/massive) ([GitHub](https://github.com/alexa/massive)) | CC-BY-4.0 data, Apache-2.0 code (NOTICE.md and HF card) | 16,521 utterances per locale; **ru-RU yes, no kk-KZ** | 60 intents, 55 slot types (date, time, place_name) | Russian DATE/place slots for NER pre-training; voice-assistant intents as out-of-scope negatives | Attribution |
| [CLINC150 / clinc_oos](https://github.com/clinc/oos-eval) ([HF](https://huggingface.co/datasets/clinc/clinc_oos)) | CC-BY-3.0 (LICENSE file in repo; the GitHub API shows NOASSERTION, the file is CC BY 3.0 Unported) | 150 intents + `oos` class; en | intent | Out-of-scope negatives and evaluation of the OOS threshold, after translation | Attribution |
| [KazNERD](https://github.com/IS2AI/KazNERD) ([HF](https://huggingface.co/datasets/issai/kaznerd)) | CC-BY-4.0 (GitHub licence, paper, HF API) | 112,702 sentences, TV news; kk | 25 IOB2 classes incl. GPE, DATE, PRODUCT, QUANTITY, CARDINAL | Kazakh NER pre-training. Map GPE→CITY, DATE→DATE, QUANTITY/CARDINAL→QTY, PRODUCT→PRODUCT; drop the rest to O | Attribution. HF copy gated; GitHub copy is not |
| [NEREL](https://github.com/nerel-ds/NEREL) | **Not verified: no licence** in the repo, on the HF mirror or in the paper (arXiv 2108.13112; the paper text is CC BY 4.0, the data has no licence) | 56K nested entities; ru | 29 types incl. CITY, DATE, PRODUCT, NUMBER | Best Russian match for CITY/DATE/PRODUCT | With no licence the default is all rights reserved. Research use in the diploma is arguable; **write to the authors before redistribution or commercial use**, and do not commit it |
| [KazSAnDRA](https://huggingface.co/datasets/issai/kazsandra) ([GitHub](https://github.com/IS2AI/KazSAnDRA)) | CC-BY-4.0 (HF card) | 180,064 reviews from app stores, maps, marketplaces; kk with real kk-ru mixing and Latin/Cyrillic mixes | sentiment, 1-5 score | The best available pool of **real** code-switched Kazakh user text: language-ID and robustness checks for the router, style reference for the `mix` templates | Attribution. Gated on HF |
| [KazParC](https://huggingface.co/datasets/issai/kazparc) ([GitHub](https://github.com/IS2AI/KazParC)) | CC-BY-4.0 per the paper (arXiv 2403.19399); the card and repo state none | 372,164 human-translated sentences kk/en/ru/tr (+ 1.8M machine-translated "SynC") | parallel text | MT for en→kk seeds (the Tilmash model is also CC-BY-4.0), or a quality reference for our own translations | Attribution. **SynC licence not verified** (Google Translate output): do not use SynC. Gated |
| [KazQAD](https://github.com/IS2AI/KazQAD) | CC-BY-SA-4.0 (GitHub licence and paper) | ~6K questions, 800K kk Wikipedia passages | extractive QA | Kazakh retrieval/QA check for the RAG part, not for routing | **Share-alike** |
| [Aya Collection](https://huggingface.co/datasets/CohereLabs/aya_collection) | Apache-2.0 (HF card) | 4.1M Kazakh rows, mostly machine-translated | instruction/response | Kazakh instruction data for the Qwen adapter, if general kk ability turns out weak | Machine-translated quality. The human-written Aya *Dataset* and xP3 have **no kk** |
| [kazakh-customer-support-qa](https://huggingface.co/datasets/mangi-llm/kazakh-customer-support-qa) | CC-BY-4.0 (HF card) | 406 public rows (card claims ~10K, not released); kk | Q/A with intent, `{{SLOT}}` placeholders; banking, telecom, retail | Few-shot Kazakh support phrasing to compare our kk templates against | Small community set (2026), unknown quality |

## What is missing

- **No Kazakh intent dataset at usable scale.** MASSIVE has no kk-KZ. Kazakh router data has to
  come from our generator, from translation (KazParC/Tilmash or Claude), and from the hand-written
  test set.
- **Code-switched kk-ru customer messages barely exist.** The only research set found (Borisov et
  al., NAACL SRW 2025, arXiv 2503.20007, 618 social-media sentences) has no published release or
  licence, so it is treated as unavailable. KazSAnDRA is the practical source of real mixed text.
  Aqbileq (ACL 2026, kk/ru bias benchmark) could not be checked (HF API error).
- Not found: a KazNLI dataset (no HF or GitHub copy).

## Rules for adding an external source

1. Record the licence, the URL where it was checked and the date in this file before the first
   download. Unverified licence = do not commit the data.
2. Keep external rows in their own file with a `source` field (`bitext-retail`, `massive-ru`, ...),
   never mixed into the generated files, so share-alike data can be released separately.
3. Machine-translated rows get `machine_translated: true` and `needs_review: true`; the note
   (§1.3.3) requires a team member to check every translated utterance that enters training.
4. Never put external data into the hand-written test set (see `TEST_SET_GUIDE.md`).
