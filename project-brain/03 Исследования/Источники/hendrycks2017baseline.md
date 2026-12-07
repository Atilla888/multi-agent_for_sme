---
title: "A Baseline for Detecting Misclassified and Out-of-Distribution Examples in Neural Networks"
aliases: ["Hendrycks 2017"]
citekey: hendrycks2017baseline
authors: "Hendrycks, Dan; Gimpel, Kevin"
year: 2017
venue: "International Conference on Learning Representations (ICLR)"
url: https://arxiv.org/abs/1610.02136
pdf: https://arxiv.org/pdf/1610.02136
notebooklm: "Маршрутизация и калибровка"
status: конспект NotebookLM
verified: 2026-12-06
tags: [источник]
---

# A Baseline for Detecting Misclassified and Out-of-Distribution Examples in Neural Networks

**Hendrycks, Dan; Gimpel, Kevin** (2017). *International Conference on Learning Representations (ICLR)*. [https://arxiv.org/abs/1610.02136](https://arxiv.org/abs/1610.02136) · [PDF](https://arxiv.org/pdf/1610.02136)

## Ключевая идея

Максимальная softmax-вероятность для обнаружения ошибок (ICLR 2017)

## Зачем нам

Порог уверенности для уточнения и эскалации (раздел статьи: 2.2 Маршрутизация, намерения, калибровка)

Линия аргумента: Маршрутизатор с калиброванной уверенностью.

## Цитаты из NotebookLM

> "Correctly classified examples tend to have greater maximum softmax probabilities" — MSP служит простым сигналом ошибки и выхода за распределение.
>
> — блокнот «Маршрутизация и калибровка», вопрос: «Как обнаруживать ошибки по уверенности?», 2026-12-07. Перед цитированием в статье сверить с PDF.

## Мои заметки

- 

## Связи

- Блокнот: [[03 Исследования/Блокноты NotebookLM#Маршрутизация и калибровка|Маршрутизация и калибровка]]
- Идеи: 

## BibTeX

```bibtex
@inproceedings{hendrycks2017baseline,
  title     = {A Baseline for Detecting Misclassified and Out-of-Distribution Examples in Neural Networks},
  author    = {Hendrycks, Dan and Gimpel, Kevin},
  booktitle = {International Conference on Learning Representations (ICLR)},
  year      = {2017},
  url       = {https://arxiv.org/abs/1610.02136}
}
```
