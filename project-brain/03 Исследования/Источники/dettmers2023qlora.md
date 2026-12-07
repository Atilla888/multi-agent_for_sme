---
title: "QLoRA: Efficient Finetuning of Quantized LLMs"
aliases: ["Dettmers 2023"]
citekey: dettmers2023qlora
authors: "Dettmers, Tim; Pagnoni, Artidoro; Holtzman, Ari; Zettlemoyer, Luke"
year: 2023
venue: "Advances in Neural Information Processing Systems (NeurIPS)"
url: https://arxiv.org/abs/2305.14314
pdf: https://arxiv.org/pdf/2305.14314
notebooklm: "Вызов инструментов и LoRA"
status: конспект NotebookLM
verified: 2026-12-06
tags: [источник]
---

# QLoRA: Efficient Finetuning of Quantized LLMs

**Dettmers, Tim; Pagnoni, Artidoro; Holtzman, Ari; Zettlemoyer, Luke** (2023). *Advances in Neural Information Processing Systems (NeurIPS)*. [https://arxiv.org/abs/2305.14314](https://arxiv.org/abs/2305.14314) · [PDF](https://arxiv.org/pdf/2305.14314)

## Ключевая идея

QLoRA, 4-битная квантизация (NeurIPS 2023)

## Зачем нам

Дообучение на T4 в Kaggle (раздел статьи: 2.3 Вызов инструментов малыми моделями и дообучение)

## Цитаты из NotebookLM

> 4-битная базовая модель позволяет "finetune a 65B parameter model on a single 48GB GPU". Важны NF4, double quantization, paged optimizers; "using LoRA on all transformer layers is critical".
>
> — блокнот «Вызов инструментов и LoRA», вопрос: «Детали дообучения на одной GPU», 2026-12-07. Перед цитированием в статье сверить с PDF.

## Мои заметки

- 

## Связи

- Блокнот: [[03 Исследования/Блокноты NotebookLM#Вызов инструментов и LoRA|Вызов инструментов и LoRA]]
- Идеи: 

## BibTeX

```bibtex
@inproceedings{dettmers2023qlora,
  title     = {{QLoRA}: Efficient Finetuning of Quantized {LLMs}},
  author    = {Dettmers, Tim and Pagnoni, Artidoro and Holtzman, Ari and Zettlemoyer, Luke},
  booktitle = {Advances in Neural Information Processing Systems (NeurIPS)},
  year      = {2023},
  url       = {https://arxiv.org/abs/2305.14314}
}
```
