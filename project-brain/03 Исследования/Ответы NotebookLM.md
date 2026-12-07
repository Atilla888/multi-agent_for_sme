---
title: "Ответы NotebookLM"
updated: 2026-12-07
status: snapshot
tags: [notebooklm]
---

# Ответы NotebookLM

Журнал вопросов к тематическим блокнотам ([[03 Исследования/Блокноты NotebookLM]]). Краткие ответы уже перенесены в карточки источников. Цитаты дословные по ответу NotebookLM; перед использованием в статье сверять с PDF.

## Мультиагентная оркестрация

Q: Где авторы спорят о том, выгодна ли мультиагентная система по сравнению с одним агентом? Аргументы за и против с цитатами.
A (NotebookLM, 2026-12-07, сокращённо):
- Wang 2024 (ACL): проверяют, всегда ли мультиагентные дискуссии лучше одиночной модели. Без примеров в промпте (zero-shot) обсуждение агентов заметно точнее; с хорошим промптом и примерами (few-shot) одиночный агент достигает того же уровня.
- Gao 2025: с ростом базовых моделей разрыв MAS и SAS быстро сокращается (прирост падает примерно с 10% до 1–3%); на простых задачах MAS может проигрывать из-за overthinking. Сравнивают на o3, Gemini-2.5-Pro, GPT-4o.
- Kapoor 2024: простые одиночные базовые линии (повтор, эскалация, голосование) дают уровень SOTA-фреймворков при кратно меньшей стоимости; сложные архитектуры дороже на 1–2 порядка.
- Cemri 2025 (MAST): прирост MAS на реальных бенчмарках часто минимален; до 44% сбоев из-за недостатков дизайна системы (повтор шагов, срыв контекста), ~32% из-за рассинхронизации агентов.
- Li 2024: повторное сэмплирование и голосование одной модели масштабирует точность и часто эффективнее сложных кооперативных фреймворков.
- За MAS: распределение ролей (CAMEL, MetaGPT) позволяет декомпозировать сложные многошаговые задачи; кросс-верификация снижает галлюцинации.
- Против: каскадное распространение ошибок (ошибка одного агента или судьи искажает результат), узкие места и перегрузка контекста.
- NotebookLM указывает, что MAS тратит в 4–220 раз больше входных токенов (источник [5] Kapoor? сверить с PDF).

## Мультиагентная оркестрация

Q: Аргументы за малые модели в агентах; оценка агентов с учётом стоимости; барьеры МСБ для чат-ботов.
A (NotebookLM, 2026-12-07):
- Belcak 2025: узкие подзадачи агентов требуют низкой задержки и малых затрат, SLM подходят лучше. Цитата: "small language models are sufficiently powerful, inherently more suitable, and necessarily more economical". Агентные системы гетерогенны: "combining the precision and efficiency of SLMs with the generality of LLMs".
- Kapoor 2024: оценка через границу Парето точность–стоимость, чтобы точность не покупалась бесконечными повторами. "AI agent evaluations must be cost-controlled". Прикладная оценка должна учитывать деньги, а не параметры: "downstream evaluation should account for dollar costs".
- Hamada 2021: барьеры — необходимость менять бизнес-модель (35%), недоверие к решениям ИИ (33%), бюджет (30%). Цитата: "need to change existing business models, distrust in decisions... and financial constraints". (Проценты сверить с PDF: возможно, это вторичные данные.)
- Sharma 2024 (из WebFetch, не из NotebookLM: PDF Exeter не загрузился в блокнот): опрос 292 руководителей МСБ, TOE; выгода, навыки сотрудников, финансы и поддержка руководства повышают намерение внедрить чат-бот; сложность и стоимость понижают; давление конкурентов и клиентов незначимо.

## Маршрутизация и калибровка

Q: Принцип работы роутеров LLM; калибровка (ECE, temperature scaling); обнаружение ошибок и OOS по уверенности.
A (NotebookLM, 2026-12-07):
- Ong 2025 (RouteLLM): роутер направляет запрос к сильной или слабой модели. "dynamically select between a stronger and weaker LLM". Роутинг бывает до генерации (по сложности) или после (каскад, FrugalGPT).
- Varangot-Reille 2025: роутеры оптимизируют баланс качества и затрат (цена, задержка): "optimise the trade-off between performance and cost".
- Guo 2017: ECE — взвешенная разность точности и уверенности по интервалам: "partitioning predictions into M equally-spaced bins". Temperature scaling делит логиты на T>0 перед softmax: "temperature scaling does not affect the model's accuracy".
- Hendrycks 2017: "Correctly classified examples tend to have greater maximum softmax probabilities" — MSP как сигнал ошибки и OOD.
- Larson 2019: классификаторы намерений "struggle to identify out-of-scope queries"; OOS отсекают порогом вероятности или обучением на OOS-данных.

## Вызов инструментов и LoRA

Q: Сбор данных для вызова инструментов; оценка агентов (состояние базы, pass^k), результаты в ритейле; LoRA/QLoRA на одной GPU.
A (NotebookLM, 2026-12-07):
- Schick 2023 (Toolformer): модель сама сэмплирует вызовы API и оставляет полезные: "self-supervised loss to determine which API calls help predict future tokens".
- Patil 2024 (Gorilla): данные по описаниям API через self-instruct: "self-instruct paradigm to generate real-world use cases". Qin 2024 (ToolLLM): инструкции "constructed automatically using ChatGPT".
- Yao 2024 (τ-bench): "compares the database state at the end of a conversation with the annotated goal state". pass^k — "chance that all k i.i.d. task trials are successful". В τ-retail у GPT-4o pass^1 ≈ 61%, pass^8 < 25%.
- Wang 2025 (ECom-Bench): "models like GPT-4o achieve only a 10–20% pass^3".
- Hu 2022 (LoRA): "injects trainable rank decomposition matrices", без задержки на инференсе (адаптер сливается с весами).
- Dettmers 2023 (QLoRA): 4-битная базовая модель; "finetune a 65B parameter model on a single 48GB GPU". Важны NF4, double quantization, paged optimizers; "using LoRA on all transformer layers is critical".
- BFCL (patil2025bfcl): PDF PMLR не загрузился в блокнот.

## NER и данные ru-kk

Q: Открытые данные NER/намерений ru и kk; BiLSTM-CRF; малоресурсность казахского и смешение с русским; MultiWOZ/SGD vs Bitext.
A (NotebookLM, 2026-12-07):
- Loukachevitch 2021 (NEREL): русский NER, ~56 тыс. сущностей, 29 классов, Wikinews: "contains 56K annotated named entities".
- Yeshpanov 2022 (KazNERD): казахский NER, 112 702 предложения, 25 классов, ТВ-новости: "112,702 sentences and 136,333 annotations". Казахский — "digitally low-resourced language".
- FitzGerald 2023 (MASSIVE): ~19,5 тыс. фраз на язык, 60 намерений, 18 доменов, есть ru-RU: "spanning 51 languages, 18 domains". (Казахского в MASSIVE нет — сверить.)
- Huang 2015: BiLSTM "use both past and future input features". Lample 2016: CRF моделирует соседние метки совместно: "modeling tagging decisions independently, we model them jointly" (в статье: вместо независимого решения).
- Borisov 2025: "spontaneous and continuous switching between the Kazakh and Russian" в речи и соцсетях.
- Budzianowski 2018 (MultiWOZ): многоходовые диалоги "spanning over multiple domains". Rastogi 2020 (SGD): предсказания по динамическому набору схем сервисов.
- Bitext: одноходовые синтетические пары инструкция/ответ для одной вертикали: "hybrid synthetic dataset".
- Yeshpanov 2024 (KazSAnDRA): 180 064 казахских отзыва с оценками 1–5 (из WebFetch ACL Anthology).

## Прогноз продаж и статистика

Q: MASE vs MAPE и расчёт против сезонно-наивного; XGBoost для табличных данных; тест для парного сравнения успех/неуспех, поправка Холма, советы Dror.
A (NotebookLM, 2026-12-07):
- Hyndman 2006: MAPE "infinite or undefined if Yt = 0"; MASE — "scaling the error based on the in-sample MAE" наивного прогноза. Для сезонного варианта знаменатель — среднее |Y_t − Y_{t−m}| на обучающей выборке, t = m+1..n.
- Chen 2016: "novel sparsity-aware algorithm for sparse data" — направление по умолчанию для пропусков; регуляризация, колоночная подвыборка; "scalable end-to-end tree boosting system".
- Dror 2018: для парных бинарных исходов — критерий Мак-Немара, "appropriate for binary classification tasks"; подбирать тест по распределению метрики; корректировать p-значения при множественных сравнениях.
- Holm 1979: контролирует FWER, мощнее Бонферрони. (Цитаты про McNemar/Holm в блокноте взяты из Википедии: для статьи не цитировать, ссылаться на первоисточник.)
- M5 (makridakis2022m5): страница ScienceDirect не загрузилась в блокнот.

