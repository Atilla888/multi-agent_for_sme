---
title: "Neural Architectures for Named Entity Recognition"
aliases: ["Lample 2016"]
citekey: lample2016ner
authors: "Lample, Guillaume; Ballesteros, Miguel; Subramanian, Sandeep; Kawakami, Kazuya; Dyer, Chris"
year: 2016
venue: "Proceedings of NAACL-HLT"
url: https://aclanthology.org/N16-1030/
notebooklm: "NER и данные ru-kk"
status: конспект NotebookLM
verified: 2026-12-06
tags: [источник]
---

# Neural Architectures for Named Entity Recognition

**Lample, Guillaume; Ballesteros, Miguel; Subramanian, Sandeep; Kawakami, Kazuya; Dyer, Chris** (2016). *Proceedings of NAACL-HLT*. [https://aclanthology.org/N16-1030/](https://aclanthology.org/N16-1030/)

## Ключевая идея

BiLSTM-CRF для NER (NAACL 2016)

## Зачем нам

Архитектура нашего NER (раздел статьи: 2.4 NER, диалоговые данные, казахский и русский)

## Цитаты из NotebookLM

> CRF-слой моделирует соседние метки совместно, а не независимо: "Instead of modeling tagging decisions independently, we model them jointly".
>
> — блокнот «NER и данные ru-kk», вопрос: «Чем хорош BiLSTM-CRF?», 2026-12-07. Перед цитированием в статье сверить с PDF.

## Мои заметки

- 

## Связи

- Блокнот: [[03 Исследования/Блокноты NotebookLM#NER и данные ru-kk|NER и данные ru-kk]]
- Идеи: 

## BibTeX

```bibtex
@inproceedings{lample2016ner,
  title     = {Neural Architectures for Named Entity Recognition},
  author    = {Lample, Guillaume and Ballesteros, Miguel and Subramanian, Sandeep and Kawakami, Kazuya and Dyer, Chris},
  booktitle = {Proceedings of NAACL-HLT},
  year      = {2016},
  url       = {https://aclanthology.org/N16-1030/}
}
```
