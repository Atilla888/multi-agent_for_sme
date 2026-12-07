---
title: "LoRA: Low-Rank Adaptation of Large Language Models"
aliases: ["Hu 2022"]
citekey: hu2022lora
authors: "Hu, Edward J.; Shen, Yelong; Wallis, Phillip; Allen-Zhu, Zeyuan; Li, Yuanzhi; Wang, Shean; Wang, Lu; Chen, Weizhu"
year: 2022
venue: "International Conference on Learning Representations (ICLR)"
url: https://arxiv.org/abs/2106.09685
pdf: https://arxiv.org/pdf/2106.09685
notebooklm: "Вызов инструментов и LoRA"
status: конспект NotebookLM
verified: 2026-12-06
tags: [источник]
---

# LoRA: Low-Rank Adaptation of Large Language Models

**Hu, Edward J.; Shen, Yelong; Wallis, Phillip; Allen-Zhu, Zeyuan; Li, Yuanzhi; Wang, Shean; Wang, Lu; Chen, Weizhu** (2022). *International Conference on Learning Representations (ICLR)*. [https://arxiv.org/abs/2106.09685](https://arxiv.org/abs/2106.09685) · [PDF](https://arxiv.org/pdf/2106.09685)

## Ключевая идея

LoRA (ICLR 2022)

## Зачем нам

Метод дообучения (раздел статьи: 2.3 Вызов инструментов малыми моделями и дообучение)

## Цитаты из NotebookLM

> LoRA "injects trainable rank decomposition matrices" в слои трансформера при замороженных весах; после слияния адаптера задержка инференса не растёт.
>
> — блокнот «Вызов инструментов и LoRA», вопрос: «Что даёт LoRA?», 2026-12-07. Перед цитированием в статье сверить с PDF.

## Мои заметки

- 

## Связи

- Блокнот: [[03 Исследования/Блокноты NotebookLM#Вызов инструментов и LoRA|Вызов инструментов и LoRA]]
- Идеи: 

## BibTeX

```bibtex
@inproceedings{hu2022lora,
  title     = {{LoRA}: Low-Rank Adaptation of Large Language Models},
  author    = {Hu, Edward J. and Shen, Yelong and Wallis, Phillip and Allen-Zhu, Zeyuan and Li, Yuanzhi and Wang, Shean and Wang, Lu and Chen, Weizhu},
  booktitle = {International Conference on Learning Representations (ICLR)},
  year      = {2022},
  url       = {https://arxiv.org/abs/2106.09685}
}
```
