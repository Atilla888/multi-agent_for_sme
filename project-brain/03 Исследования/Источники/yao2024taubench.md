---
title: "$\tau$-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains"
aliases: ["Yao 2024"]
citekey: yao2024taubench
authors: "Yao, Shunyu; Shinn, Noah; Razavi, Pedram; Narasimhan, Karthik"
year: 2024
venue: "arXiv preprint arXiv:2406.12045"
url: https://arxiv.org/abs/2406.12045
pdf: https://arxiv.org/pdf/2406.12045
notebooklm: "Вызов инструментов и LoRA"
status: конспект NotebookLM
verified: 2026-12-06
tags: [источник]
---

# $\tau$-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains

**Yao, Shunyu; Shinn, Noah; Razavi, Pedram; Narasimhan, Karthik** (2024). *arXiv preprint arXiv:2406.12045*. [https://arxiv.org/abs/2406.12045](https://arxiv.org/abs/2406.12045) · [PDF](https://arxiv.org/pdf/2406.12045)

## Ключевая идея

Агент + симулированный пользователь + правила, оценка по состоянию базы

## Зачем нам

Прообраз нашей метрики TSR и эталонов (раздел статьи: 2.3 Вызов инструментов малыми моделями и дообучение)

Линия аргумента: Оценивать нужно по конечному состоянию и честно.

## Цитаты из NotebookLM

> Оценка "compares the database state at the end of a conversation with the annotated goal state". Метрика pass^k — "chance that all k i.i.d. task trials are successful". В τ-retail у GPT-4o pass^1 около 61%, pass^8 ниже 25%.
>
> — блокнот «Вызов инструментов и LoRA», вопрос: «Как оценивают агентов с инструментами?», 2026-12-07. Перед цитированием в статье сверить с PDF.

## Мои заметки

- 

## Связи

- Блокнот: [[03 Исследования/Блокноты NotebookLM#Вызов инструментов и LoRA|Вызов инструментов и LoRA]]
- Идеи: 

## BibTeX

```bibtex
@article{yao2024taubench,
  title   = {$\tau$-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains},
  author  = {Yao, Shunyu and Shinn, Noah and Razavi, Pedram and Narasimhan, Karthik},
  journal = {arXiv preprint arXiv:2406.12045},
  year    = {2024},
  url     = {https://arxiv.org/abs/2406.12045}
}
```
