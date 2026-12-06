---
title: "Ключевые концепты ML"
updated: 2026-12-07
status: snapshot
tags: ["ml", "learning"]
---

# Ключевые концепты ML в проекте

Учебная заметка: что значат термины, которые встречаются в плане диплома и в [[03 Исследования/Датасеты и модели]], зачем каждый из них нужен проекту и где про него почитать или посмотреть. Ссылки проверены 7 декабря 2026. Видео в основном на английском, у YouTube можно включить автоперевод субтитров; русские материалы отмечены «RU».

## Маршрут изучения

Если читать по порядку, понадобится примерно 2–3 недели по вечерам.

1. **Неделя 1. Основа.** Разделы 1–4: как учится нейросеть, эмбеддинги, трансформер, дообучение.
2. **Неделя 2. Свои модели.** Разделы 5–7 и 12: классификатор интентов, NER, прогноз продаж. Это то, что вы обучаете сами.
3. **Неделя 3. LLM и агенты.** Разделы 8–11: SFT, LoRA, QLoRA, инструменты, RAG, мультиагентные системы.
4. **Перед защитой.** Разделы 13–14: синтетические данные, оценка и эксперименты.

Два сквозных курса, к которым стоит возвращаться:

- **RU** [Учебник по машинному обучению ШАД Яндекса](https://education.yandex.ru/handbook/ml) — основы ML на русском, от линейных моделей до нейросетей для последовательностей.
- [Hugging Face LLM Course](https://huggingface.co/learn/llm-course/chapter7/1?fw=pt) — бесплатный курс по трансформерам с кодом; у части глав есть русский перевод.
- [NLP Course For You (Лена Войта)](https://lena-voita.github.io/nlp_course) — лучший наглядный курс по NLP: эмбеддинги, seq2seq, attention, перенос обучения.

---

## 1. Как учится модель: данные, потери, метрики

**Простыми словами.** Модель — функция с параметрами. Обучение подбирает параметры так, чтобы ошибка (функция потерь) на обучающих примерах была минимальной. Чтобы проверить, что модель не просто запомнила примеры (переобучение), её оценивают на отложенной выборке, которую она не видела.

**Где в проекте.** Везде. Для классификатора и NER используем precision, recall и F1; для прогноза — MAE и WAPE. Обязательно делить данные на train, validation и test, а «золотой» тест не трогать до финальных замеров.

**Ресурсы.**
- [3Blue1Brown: плейлист Deep Learning](https://www.youtube.com/playlist?list=PLcCe-ymWq77ow42k4-ZrLzlM3F7Ha7smT) — визуальное объяснение нейросетей и градиентного спуска.
- [Google ML Crash Course: accuracy, precision, recall](https://developers.google.com/machine-learning/crash-course/classification/accuracy-precision-recall) — метрики классификации с интерактивными примерами.
- **RU** [Учебник ШАД: первые шаги](https://education.yandex.ru/handbook/ml/article/pervie-shagi).

## 2. Токенизация и эмбеддинги

**Простыми словами.** Текст режется на токены (куски слов), каждый токен превращается в вектор чисел — эмбеддинг. Похожие по смыслу тексты получают близкие векторы. Именно поэтому модель понимает, что «где мой заказ» и «заказ не пришёл» про одно и то же.

**Где в проекте.** Роутер интентов работает поверх эмбеддингов энкодера. RAG ищет документы по близости эмбеддингов в pgvector. Для казахского важно, чтобы токенизатор знал казахские слова: поэтому у ISSAI Qwen3.5-Kazakh расширен словарь.

**Ресурсы.**
- [The Illustrated Word2vec (Jay Alammar)](https://jalammar.github.io/illustrated-word2vec/) — с картинками, как слова становятся векторами.
- [NLP Course For You: Word Embeddings](https://lena-voita.github.io/nlp_course) — первая лекция курса.

## 3. Трансформер и attention

**Простыми словами.** Трансформер — архитектура, где каждый токен «смотрит» на все остальные (механизм внимания, attention) и решает, какие из них важны для его смысла. Бывают **энкодеры** (BERT, XLM-RoBERTa: читают весь текст сразу, хороши для классификации и NER) и **декодеры** (GPT, Qwen: генерируют текст по одному токену).

**Где в проекте.** Роутер и NER — энкодеры (`xlm-roberta-base`, `multilingual-e5-base`). Агенты Sales/Support — декодер Qwen с LoRA.

**Ресурсы.**
- [3Blue1Brown: Transformers, the tech behind LLMs](https://www.youtube.com/watch?v=wjZofJX0v4M) и [Attention in transformers, step-by-step](https://www.youtube.com/watch?v=eMlx5fFNoYc) — лучшее визуальное объяснение.
- [StatQuest: Transformer Neural Networks, Clearly Explained](https://www.youtube.com/watch?v=zxQyTK8quyY) — медленно и по шагам.
- [The Illustrated Transformer](https://jalammar.github.io/illustrated-transformer/) и [The Illustrated BERT](https://jalammar.github.io/illustrated-bert/) — статьи с картинками.
- [Andrej Karpathy: Let's build GPT from scratch](https://www.youtube.com/watch?v=kCc8FmEb1nY) — пишем GPT своими руками за 2 часа; **RU** есть [перевод](https://www.youtube.com/watch?v=dMOptWCA5QM). Полезно для раздела диплома «с нуля».
- Статья-первоисточник: [Attention Is All You Need](https://arxiv.org/abs/1706.03762).

## 4. Перенос обучения и дообучение (fine-tuning)

**Простыми словами.** Модель сначала обучают на огромном корпусе (предобучение), а потом дообучают на маленьком наборе под свою задачу. Это дёшево и даёт хорошее качество даже на нескольких тысячах примеров.

**Где в проекте.** Все наши модели, кроме бейзлайнов «с нуля», — это дообучение. Для защиты важно показать разницу: бейзлайн с нуля (TF-IDF, BiLSTM) против дообученного трансформера.

**Ресурсы.**
- [A Visual Guide to Using BERT for the First Time](https://jalammar.github.io/a-visual-guide-to-using-bert-for-the-first-time/) — классификация текста на BERT по шагам.
- **RU** [Маленький и быстрый BERT для русского языка (Хабр)](https://habr.com/ru/articles/562064/) — автор `rubert-tiny` рассказывает, как модель обучена и как её дообучать.

## 5. Классификация интентов и роутер агентов

**Простыми словами.** Интент — намерение клиента: «купить», «вернуть товар», «где заказ», «жалоба». Классификатор получает сообщение и выдаёт интент. Роутер по интенту решает, какой агент отвечает: Sales, Support или Analytics. Отдельный класс «не по теме» (out-of-scope) нужен, чтобы бот не отвечал на всё подряд.

**Где в проекте.** Модель 1 из плана. Именно роутер — сердце сравнения «single vs static multi vs adaptive multi» в [[03 Исследования/Сравнение архитектур]].

**Ресурсы.**
- [Hugging Face: Text classification](https://huggingface.co/docs/transformers/tasks/sequence_classification) — готовый рецепт кода.
- [Fine-Tune BERT for ANY Text Classification Task (видео)](https://www.youtube.com/watch?v=EAIil0wD-1A).
- **RU** [Как мы улучшаем выделение интентов в наших продуктах (Just AI, Хабр)](https://habr.com/ru/companies/just_ai/articles/720932/).
- **RU** [Как Beeline KZ дорабатывал чат-бота «Дану» (Хабр)](https://habr.com/ru/companies/beelinekz/articles/691996/) — казахстанский пример бота поддержки на RU/KZ.
- **RU** [Рейтинг русскоязычных энкодеров предложений (Хабр)](https://habr.com/ru/articles/669674/) — какой энкодер взять.

## 6. NER: извлечение сущностей

**Простыми словами.** NER (Named Entity Recognition) находит в тексте нужные куски и помечает их тип: «Хочу **2** (QUANTITY) **пачки кофе Jacobs** (PRODUCT), заказ **№45821** (ORDER_ID)». Технически это классификация каждого токена. Разметка обычно в схеме **BIO**: B — начало сущности, I — продолжение, O — не сущность. Качество меряют F1 по сущностям библиотекой `seqeval`.

**Где в проекте.** Модель 2. Агент получает из NER готовые параметры для инструментов (найти товар, создать заказ, проверить статус). Тот же NER маскирует персональные данные перед обучением (требование закона РК).

**Ресурсы.**
- [Hugging Face LLM Course: Token classification](https://huggingface.co/learn/llm-course/chapter7/2?fw=pt) — полный пример обучения NER с BIO и seqeval.
- [Hugging Face docs: Token classification](https://huggingface.co/docs/transformers/tasks/token_classification) — короткий рецепт.
- [Named Entity Recognition with Hugging Face (видео)](https://www.youtube.com/watch?v=r-yR8-7dlvQ).
- **RU** [Как я дообучал NER-модели для маскирования (Хабр)](https://habr.com/ru/articles/1108138/).
- **RU** [Как мы распознавали бренды в покупках (ЛАНИТ, Хабр)](https://habr.com/ru/company/lanit/blog/708414) — NER товаров и брендов, очень близко к нашей задаче.
- **RU** [Сравнение RuModernBERT и multilingual-e5-base для NER на русском (Хабр)](https://habr.com/ru/articles/1006998/).

## 7. Генеративная LLM и SFT (instruction tuning)

**Простыми словами.** Базовая LLM умеет продолжать текст. Чтобы она вела диалог и следовала инструкциям, её дообучают на парах «запрос → правильный ответ» — это SFT (supervised fine-tuning). Диалог подаётся в модель через **chat template**: специальную разметку ролей system/user/assistant.

**Где в проекте.** Модель 4: Qwen3.5-4B дообучаем на смеси доменных диалогов, русских и казахских инструкций (см. [[03 Исследования/Датасеты и модели]]).

**Ресурсы.**
- [Andrej Karpathy: Intro to Large Language Models](https://www.youtube.com/watch?v=zjkBMFhNj_g) — часовой обзор, как устроены и обучаются LLM.
- [Hugging Face LLM Course: Supervised Fine-Tuning](https://huggingface.co/learn/llm-course/chapter11/3).
- [TRL: SFT Trainer](https://huggingface.co/docs/trl/sft_trainer) и [форматы датасетов](https://huggingface.co/docs/trl/dataset_formats) — как готовить данные.
- **RU** [Как дообучить LLM. Рассказываю шаг за шагом (Хабр)](https://habr.com/ru/articles/1044422/).
- **RU** [Большие языковые модели: от предобучения до обучения на инструкциях (Хабр)](https://habr.com/ru/articles/830670/).

## 8. LoRA

**Простыми словами.** Полное дообучение 4-миллиардной модели требует много памяти: нужно хранить градиенты для всех весов. LoRA (Low-Rank Adaptation) замораживает исходные веса и добавляет к нужным слоям две маленькие матрицы A и B. Обучаются только они, а это меньше 1 % параметров. Итог — небольшой файл-адаптер (десятки МБ), который «надевается» на базовую модель. Главные параметры: ранг `r` (размер матриц), `alpha` (масштаб), `target_modules` (к каким слоям добавляем).

**Где в проекте.** Основной способ сделать LLM «своей» на бесплатной Kaggle T4. Помните: экзаменаторам ещё нужно подтвердить, что LoRA считается собственной работой. Сильный аргумент — собственный датасет и сравнение «до/после» на вашей метрике.

**Ресурсы.**
- [Umar Jamil: LoRA explained visually + PyTorch code from scratch](https://www.youtube.com/watch?v=PXWYUTMt-AU) — объяснение с реализацией с нуля.
- [What is LoRA? Low-Rank Adaptation EXPLAINED (AI Coffee Break)](https://www.youtube.com/watch?v=KEv-F5UkhxU) и [текстовая версия](https://aicoffeebreakwl.substack.com/p/lora-explained-low-rank-adaptation).
- [Sebastian Raschka: Practical Tips for Finetuning LLMs Using LoRA](https://magazine.sebastianraschka.com/p/practical-tips-for-finetuning-llms) — что реально влияет на качество (ранг, alpha, эпохи).
- [Unsloth: LoRA Hyperparameters Guide](https://unsloth.ai/docs/get-started/fine-tuning-llms-guide/lora-hyperparameters-guide).
- **RU** [Как дообучать огромные модели с минимальными затратами? LoRA (Хабр)](https://habr.com/ru/articles/781988/).
- Статья-первоисточник: [LoRA: Low-Rank Adaptation of Large Language Models](https://arxiv.org/abs/2106.09685).

## 9. Квантизация и QLoRA

**Простыми словами.** Квантизация хранит веса не в 16 битах, а в 8 или 4, поэтому модель занимает в 2–4 раза меньше памяти. QLoRA = базовая модель в 4 битах (формат NF4) + обучаемые LoRA-адаптеры в 16 битах. Так модель на 7–8B помещается в 16 ГБ видеопамяти T4.

**Где в проекте.** Если 4B мало, Qwen3-8B или T-lite обучаем через QLoRA на Kaggle. Для 9B-моделей Qwen3.5 Unsloth не советует 4-bit, их лучше обучать на RunPod.

**Ресурсы.**
- [Understanding 4bit Quantization: QLoRA explained (w/ Colab)](https://www.youtube.com/watch?v=TPcXVJ1VSRI).
- [QLoRA paper explained](https://www.youtube.com/watch?v=6l8GZDPbFn8).
- [Hugging Face: Making LLMs even more accessible with bitsandbytes, 4-bit quantization and QLoRA](https://huggingface.co/blog/4bit-transformers-bitsandbytes).
- **RU** [Оптимизация LLM: LoRA и QLoRA (OTUS, Хабр)](https://habr.com/ru/companies/otus/articles/935286/).
- Статья-первоисточник: [QLoRA: Efficient Finetuning of Quantized LLMs](https://arxiv.org/abs/2305.14314).

## 10. Обучение на Kaggle: Unsloth, PEFT, TRL

**Простыми словами.** PEFT — библиотека Hugging Face с LoRA и родственниками. TRL — тренеры для SFT и RL. Unsloth — надстройка, которая ускоряет обучение примерно вдвое и экономит память; у неё есть готовые ноутбуки для Kaggle. Сессия Kaggle длится до 12 часов, квота около 30 GPU-часов в неделю: сохраняйте чекпоинты и адаптеры в Kaggle Datasets или на Hugging Face Hub.

**Ресурсы.**
- [Unsloth: Fine-tuning LLMs Guide](https://unsloth.ai/docs/get-started/fine-tuning-llms-guide) — пошагово для новичков.
- [TRL: PEFT integration](https://huggingface.co/docs/trl/en/peft_integration).
- [Kaggle: Efficient GPU Usage Tips](https://www.kaggle.com/docs/efficient-gpu-usage) и [документация по ноутбукам](https://www.kaggle.com/docs/notebooks).
- **RU** [Оптимизируем дообучение LLM: теория + гайд (Хабр)](https://habr.com/ru/articles/860892/).

## 11. Агенты, инструменты и мультиагентные системы

**Простыми словами.** Агент — LLM, которая не только отвечает текстом, но и вызывает инструменты (функции): «найти товар», «создать заказ». Модель выдаёт структурированный вызов (tool calling), код его выполняет и возвращает результат модели. Мультиагентная система делит работу между специализированными агентами. **Static multi** — маршрут жёстко задан правилами, **adaptive multi** — маршрут выбирает роутер или супервизор по ситуации.

**Где в проекте.** Агенты Sales/Support/Analytics и 10 бизнес-инструментов (см. [[02 Система/Агенты и инструменты]]). Главный исследовательский вопрос — сравнение трёх архитектур.

**Ресурсы.**
- [Anthropic: Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) — понятная классификация паттернов: роутинг, оркестратор-исполнители, когда агенты вообще не нужны. Хорошая опора для теоретической главы.
- [Hugging Face: Tool use](https://huggingface.co/docs/transformers/chat_extras) — как модели передают инструменты через chat template; нужно для SFT на tool-calling.
- [LangGraph: Multi-Agent Workflows](https://www.langchain.com/blog/langgraph-multi-agent-workflows) и [Benchmarking Multi-Agent Architectures](https://www.langchain.com/blog/benchmarking-multi-agent-architectures) — почти наш исследовательский вопрос.
- [Build a Supervisor Multi-agent Architecture with LangGraph (видео)](https://www.youtube.com/watch?v=KAwiykWkQ5Q).

## 12. RAG и векторный поиск

**Простыми словами.** RAG (Retrieval-Augmented Generation): перед ответом система ищет релевантные куски документов (каталог, правила возврата) по близости эмбеддингов и подставляет их в запрос модели. Модель отвечает по фактам магазина, а не выдумывает.

**Где в проекте.** Business Brain и модуль RAG (M06–M07), векторы хранятся в Postgres через pgvector. См. [[02 Система/Business Brain и RAG]].

**Ресурсы.**
- [IBM Technology: What is Retrieval-Augmented Generation?](https://www.youtube.com/watch?v=T-D1OfcDW1M) — 6 минут, суть.
- [The Illustrated Retrieval Transformer](https://jalammar.github.io/illustrated-retrieval-transformer/).
- Статья-первоисточник: [Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks](https://arxiv.org/abs/2005.11401).

## 13. Прогноз продаж: временные ряды

**Простыми словами.** Временной ряд — продажи товара по дням или неделям. В нём есть тренд, сезонность (выходные, праздники) и шум. Подходы по возрастанию сложности:
- **Бейзлайны:** «как неделю назад» (seasonal naive), экспоненциальное сглаживание, ARIMA.
- **Градиентный бустинг** (LightGBM, CatBoost) на признаках: лаги, скользящие средние, день недели, праздники РК. Обычно самый сильный и дешёвый вариант.
- **Нейросети для рядов** (N-HiTS, TFT из библиотеки neuralforecast).
- **Foundation-модели** (Chronos-2, TimesFM) — предобучены на миллионах рядов и прогнозируют без обучения (zero-shot). Хороши для малого бизнеса с короткой историей.

Метрики: MAE, WAPE (ошибка в процентах от общего объёма; лучше MAPE, когда бывают нулевые продажи).

**Где в проекте.** Модель 3, этап M13, агент Analytics.

**Ресурсы.**
- [Forecasting: Principles and Practice (3rd ed)](https://otexts.com/fpp3/) — бесплатная классическая книга; есть [версия на Python](https://otexts.com/fpppy/).
- [StatQuest: Gradient Boost Part 1](https://www.youtube.com/watch?v=3CC4N4z3GJc) — как работает бустинг.
- [neuralforecast: Quickstart](https://nixtlaverse.nixtla.io/neuralforecast/docs/getting-started/quickstart.html).
- [Amazon Science: Adapting language model architectures for time series forecasting](https://www.amazon.science/blog/adapting-language-model-architectures-for-time-series-forecasting) — как устроен Chronos; [Chronos-2 на Hugging Face](https://huggingface.co/amazon/chronos-2).

## 14. Синтетические данные, «золотой» тест и честные эксперименты

**Простыми словами.** Готовых данных под RU/KZ-ритейл почти нет, поэтому часть обучающих примеров генерируем: шаблоны со словарями товаров, перефраз большой моделью, машинный перевод на казахский. Риск — модель выучит особенности генератора. Поэтому:
- Тест («золотой» набор из 300–500 реальных или вручную написанных сообщений, включая казахский и смешанную речь) никогда не попадает в обучение.
- Каждая модель сравнивается с бейзлайном с нуля и с вариантом без синтетики (абляция).
- Для каждого числа в дипломе указываются дата, данные и среда.

**Ресурсы.**
- **RU** [Стирая языковые границы для NLP-датасетов (Хабр)](https://habr.com/ru/articles/935820/) — перевод датасетов для обучения на другом языке.
- **RU** [Дообучать LLM или дать ей документы: сначала выясните, что сломалось (Хабр)](https://habr.com/ru/articles/1107846/) — когда нужен fine-tuning, а когда RAG.

---

## Мини-глоссарий

| Термин | Коротко |
|---|---|
| Эпоха | Один полный проход по обучающим данным |
| Learning rate | Размер шага при обновлении весов |
| Переобучение | Модель запомнила train и плохо работает на новых данных |
| F1 | Среднее гармоническое precision и recall |
| BIO | Разметка токенов для NER: начало, продолжение, вне сущности |
| SFT | Дообучение LLM на парах «инструкция → ответ» |
| LoRA | Обучение маленьких добавочных матриц вместо всех весов |
| QLoRA | LoRA поверх модели, сжатой до 4 бит |
| NF4 | 4-битный формат весов из QLoRA |
| Chat template | Разметка ролей диалога для конкретной LLM |
| Tool calling | Модель выдаёт структурированный вызов функции |
| RAG | Поиск документов + генерация ответа по ним |
| Zero-shot | Модель решает задачу без обучения на ней |
| WAPE | Сумма абсолютных ошибок / сумма фактических продаж |
| Абляция | Эксперимент, где убирают одну часть и смотрят, как падает качество |
