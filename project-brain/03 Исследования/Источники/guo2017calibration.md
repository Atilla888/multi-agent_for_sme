---
title: "On Calibration of Modern Neural Networks"
aliases: ["Guo 2017"]
citekey: guo2017calibration
authors: "Guo, Chuan; Pleiss, Geoff; Sun, Yu; Weinberger, Kilian Q."
year: 2017
venue: "Proceedings of the 34th International Conference on Machine Learning (ICML), PMLR 70"
url: https://proceedings.mlr.press/v70/guo17a.html
notebooklm: "Маршрутизация и калибровка"
status: конспект NotebookLM
verified: 2026-12-06
tags: [источник]
---

# On Calibration of Modern Neural Networks

**Guo, Chuan; Pleiss, Geoff; Sun, Yu; Weinberger, Kilian Q.** (2017). *Proceedings of the 34th International Conference on Machine Learning (ICML), PMLR 70*. [https://proceedings.mlr.press/v70/guo17a.html](https://proceedings.mlr.press/v70/guo17a.html)

## Ключевая идея

Temperature scaling, ECE (ICML 2017)

## Зачем нам

Калибровка уверенности роутера, метрика ECE (раздел статьи: 2.2 Маршрутизация, намерения, калибровка)

Линия аргумента: Маршрутизатор с калиброванной уверенностью.

## Цитаты из NotebookLM

> ECE — взвешенная разность точности и уверенности, "partitioning predictions into M equally-spaced bins". Temperature scaling делит логиты на T > 0; "temperature scaling does not affect the model's accuracy".
>
> — блокнот «Маршрутизация и калибровка», вопрос: «Как измерить и исправить калибровку?», 2026-12-07. Перед цитированием в статье сверить с PDF.

## Мои заметки

- 

## Связи

- Блокнот: [[03 Исследования/Блокноты NotebookLM#Маршрутизация и калибровка|Маршрутизация и калибровка]]
- Идеи: 

## BibTeX

```bibtex
@inproceedings{guo2017calibration,
  title     = {On Calibration of Modern Neural Networks},
  author    = {Guo, Chuan and Pleiss, Geoff and Sun, Yu and Weinberger, Kilian Q.},
  booktitle = {Proceedings of the 34th International Conference on Machine Learning (ICML), PMLR 70},
  year      = {2017},
  url       = {https://proceedings.mlr.press/v70/guo17a.html}
}
```
