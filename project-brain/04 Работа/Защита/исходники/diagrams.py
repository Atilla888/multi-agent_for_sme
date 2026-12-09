"""Generate HTML diagrams (EN + RU) for the explanatory note and the slides."""
import sys, pathlib

OUT = pathlib.Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Liberation Sans',Arial,sans-serif;background:#fff;color:#1f2937}
.diagram{display:inline-block;padding:18px 22px;background:#fff}
.row{display:flex;align-items:center;gap:10px}
.col{display:flex;flex-direction:column;gap:10px}
.box{border:2px solid #64748b;border-radius:8px;padding:8px 12px;background:#f8fafc;text-align:center;font-size:15px;line-height:1.25}
.box b{display:block;font-size:16px}
.box small{display:block;font-size:12.5px;color:#475569;margin-top:2px}
.own{border-color:#1d4ed8;background:#dbeafe}
.own b{color:#1e3a8a}
.safe{border-color:#15803d;background:#dcfce7}
.warn{border-color:#b45309;background:#fef3c7}
.red{border-color:#9b1c1c;background:#fde8e8}
.data{border-color:#475569;background:#e2e8f0;border-radius:14px}
.arrow{font-size:26px;color:#475569;line-height:1}
.varrow{font-size:24px;color:#475569;text-align:center;line-height:1}
.group{border:2px dashed #94a3b8;border-radius:10px;padding:10px;position:relative}
.glabel{font-size:12.5px;font-weight:bold;color:#475569;text-transform:uppercase;letter-spacing:.5px;margin-bottom:6px;text-align:left}
.legend{display:flex;gap:18px;font-size:13px;margin-top:12px;color:#334155;align-items:center}
.sw{display:inline-block;width:16px;height:12px;border:2px solid;border-radius:3px;margin-right:5px;vertical-align:-1px}
.title{font-size:17px;font-weight:bold;margin-bottom:10px;text-align:center}
table.g{border-collapse:collapse;font-size:13.5px}
table.g td,table.g th{border:1px solid #cbd5e1;padding:4px 6px;height:28px}
table.g th{background:#f1f5f9;font-weight:bold}
.bar{background:#1d4ed8;border-radius:4px;height:16px}
.bar.o{background:#64748b}.bar.r{background:#9b1c1c}.bar.g{background:#15803d}
"""

T = {
 'en': dict(
  ch="Customer channels", chs="WhatsApp · Web chat",
  api="API gateway", apis="FastAPI · Keycloak OIDC · RBAC",
  ner="NER", ners="BiLSTM-CRF, trained from scratch",
  router="Router", routers="role-aware; agent(s) + calibrated confidence: one agent / split / clarify / hand off",
  agents="Specialised agents", agentss="Sales · Support · Analytics · SMM<br>Qwen3.5-4B + own LoRA → JSON decision",
  exe="Tool executor", exes="validated tools · permissions · confirmation",
  db="PostgreSQL + RLS", dbs="catalogue, stock, orders",
  brain="Business Brain + RAG", brains="pgvector, documents in R2",
  fc="Sales forecast", fcs="XGBoost, own model",
  human="Human operator", humans="handoff with context",
  staff="Staff dashboard", staffs="Next.js · owner requests · inbox",
  lown="Own trained models", lsafe="Deterministic safety layer", lreuse="Existing platform components",
  low="Human class or low confidence",
  single="SINGLE", singles="one agent sees all 8 customer tools",
  static="STATIC", statics="keyword rules choose the agent once",
  adaptive="ADAPTIVE", adaptives="trained router + clarify / hand off / escalate",
  msg="Message (customer or owner)", llm="Same LLM", tools="Same executor and tools",
  rules="Rules / regex", same="Identical scenarios, data, tools and budgets → TSR, tool accuracy, escalation accuracy",
  conf="Calibrated router confidence p̂", route="Route to agent", clar="Ask a clarifying question (≤ m times)", esc="Escalate to operator",
  src="Catalogue, orders, policies", gen="Dialogue generator", gens="templates · paraphrases · typos · RU/KZ mix",
  open_="Open datasets", opens="Bitext, MASSIVE-ru, CLINC150 OOS, KazNERD, NEREL",
  corpus="Annotated corpus", corpuss="intent · entities · tool call", split="train / validation",
  test="Hand-written test set", tests="300–500 utterances, native-speaker check, never used in training",
  cfg1="C1 · base model", cfg1s="Qwen sees all customer tools and decides itself", cfg2="C2 · router + base model", cfg2s="handoff or tools of the predicted intent", cfg3="C3 · router + fine-tuned model", cfg3s="as C2, with the own LoRA adapter", nor="NER only, no router", basem="Qwen3.5-4B (base)", ftm="Qwen3.5-4B + LoRA", allt="all customer tools", subt="tools of the intent", samec="Same scenarios, prompt policy, executor, NER context and budgets → TSR, tool accuracy, handoff correctness, errors, latency", hand="Hand off to a person", handc="p̂ < τ or class ∈ {Complaint, Human}", model="Model with the tools of the class", modelc="p̂ ≥ τ, class ∈ {Order, Product info, Order status}", conv="Customer conversations", convs="consultant agent · WhatsApp, web chat", sig="Demand signals", sigs="intents · repeated questions · requests for missing products (aggregates, no personal data)", ana="Analytics agent", anas="trends, sales report, forecast", smm="SMM agent", smms="drafts of posts and promotions", own2="Owner", own2s="reviews and decides what to publish",
  sgl="SINGLE", sgls="one agent, all tools of the sender", stt="STATIC", stts="router → always the top-1 agent", ada="ADAPTIVE", adas="router + confidence rule", norouter="no router", one="One agent with one instruction", ones="all tools of the sender", top1="NER + router: top-1 agent", rul="NER + router + confidence rule", ruls="one agent · split · clarify · hand off", spec="Specialised agent", specs="its instruction and tools", spec2="Specialised agent(s)", samecfg="Same agent model (Qwen3.5-4B + LoRA), tools, executor, NER context, scenarios and budgets → TSR, tool accuracy, handoff correctness, errors, latency", rconf="Calibrated router confidence p̂ₖ (classes not permitted for the sender removed)", r_h="Hand off to a person", r_hs="Human class with p̂ ≥ τ<br><i>«I want to return an item»</i>", r_1="One agent", r_1s="one class with p̂ ≥ τ<br><i>«Where is my order 1234?» → Support</i>", r_2="Split between two agents", r_2s="two classes with p̂ ≥ τ<br><i>«Size 42 sneakers? And where is my order?» → Sales + Support</i>", r_c="Ask one clarifying question", r_cs="no class ≥ τ, max p̂ ≥ τ_low<br><i>«well… the wrong thing came»</i>", r_l="Hand off (customer) / rephrase (owner)", r_ls="max p̂ < τ_low or still unclear",
  m1="Router", m2="NER", m3="LoRA SFT", m4="Evaluation scenarios",
  prop="Agent proposes", props="JSON decision: tool + arguments + confidence",
  c1="Schema check", c2="Role may use tool?", c3="Argument validation", c4="Business rules & state", c5="Customer confirmation (writes)", c6="Idempotent transaction under RLS",
  ok="Effect + audit record", rej="Safe refusal / escalation",
  hist="Order history", feat="Features", feats="lags, rolling means, weekday, holidays, price, promo",
  xgb="XGBoost model", bt="Rolling-origin backtest", bts="vs naive and seasonal naive · MAE, RMSE, MASE",
  tool="forecast_sales tool", tools2="Analytics agent answers the owner",
  stage="Stage", weeks=["Dec","Jan","Feb","Mar","Apr","May"],
  stages=[("0 Agreement with examiners",0,1,'o'),("1 Dataset and hand-written test set",0,4,'b'),("2 Router, NER, RQ1",3,7,'b'),("3 LLM + LoRA",4,9,'b'),("4 Router and agents",6,11,'b'),("5 RQ2–RQ3 experiments (protocol by 1 Mar)",10,15,'r'),("6 Forecast and UI",4,18,'b'),("6b SMM agent and draft_post",7,16,'o'),("7 Explanatory note",2,22,'g'),("8 Defence preparation",20,24,'r')],
  own_t="Own contribution", reuse_t="Reused / open components",
  owns=["Dialogue dataset RU/KZ/EN + hand-written test set","Router (fine-tuned multilingual encoder) + calibration","NER (BiLSTM-CRF) trained from scratch","LoRA adapter for Qwen3.5 on own tool-calling data","Sales forecast model (XGBoost) + backtest","Consultant, Support, Analytics and SMM agents behind the router","Controlled experiment and statistics"],
  reuses=["Qwen3.5-4B base weights (Apache-2.0)","PostgreSQL, pgvector, Keycloak, Cloudflare R2","FastAPI, Next.js, React","bge-small embeddings for RAG","Open datasets (Bitext, MASSIVE, KazNERD…)"],
 ),
 'ru': dict(
  ch="Каналы клиентов", chs="WhatsApp · веб-чат",
  api="API-шлюз", apis="FastAPI · Keycloak OIDC · RBAC",
  ner="NER", ners="BiLSTM-CRF, обучена с нуля",
  router="Маршрутизатор", routers="учитывает роль; агент(ы) + калиброванная уверенность: один агент / разделить / уточнить / человек",
  agents="Специализированные агенты", agentss="Sales · Support · Analytics · SMM<br>Qwen3.5-4B + свой LoRA → решение в JSON",
  exe="Исполнитель", exes="инструменты · права · подтверждение",
  db="PostgreSQL + RLS", dbs="каталог, склад, заказы",
  brain="Business Brain + RAG", brains="pgvector, документы в R2",
  fc="Прогноз продаж", fcs="XGBoost, своя модель",
  human="Оператор", humans="передача с контекстом",
  staff="Кабинет сотрудника", staffs="Next.js · запросы владельца · входящие",
  lown="Свои обученные модели", lsafe="Детерминированный слой безопасности", lreuse="Готовые компоненты платформы",
  low="класс Human или низкая уверенность",
  single="SINGLE", singles="один агент видит все 8 клиентских инструментов",
  static="STATIC", statics="правила выбирают агента один раз",
  adaptive="ADAPTIVE", adaptives="обученный маршрутизатор + уточнение / смена агента / эскалация",
  msg="Сообщение клиента или владельца", llm="Та же LLM", tools="Тот же исполнитель и инструменты",
  rules="Правила / regex", same="Одинаковые сценарии, данные, инструменты и бюджеты → TSR, точность инструментов, эскалаций",
  conf="Калиброванная уверенность p̂", route="Направить агенту", clar="Уточнить вопрос (≤ m раз)", esc="Передать оператору",
  src="Каталог, заказы, правила", gen="Генератор диалогов", gens="шаблоны · перефразы · опечатки · RU/KZ",
  open_="Открытые датасеты", opens="Bitext, MASSIVE-ru, CLINC150, KazNERD, NEREL",
  corpus="Размеченный корпус", corpuss="намерение · сущности · вызов", split="train / validation",
  test="Ручной тестовый набор", tests="300–500 реплик, проверка носителем, в обучении не участвует",
  cfg1="C1 · базовая модель", cfg1s="Qwen видит все клиентские инструменты и решает сама", cfg2="C2 · маршрутизатор + базовая модель", cfg2s="передача человеку или инструменты намерения", cfg3="C3 · маршрутизатор + дообученная модель", cfg3s="как C2, со своим LoRA-адаптером", nor="только NER, без маршрутизатора", basem="Qwen3.5-4B (базовая)", ftm="Qwen3.5-4B + LoRA", allt="все клиентские инструменты", subt="инструменты намерения", samec="Одинаковые сценарии, политика промпта, исполнитель, NER и бюджеты → TSR, точность инструментов, передачи, ошибки, задержка", hand="Передать человеку", handc="p̂ < τ или класс ∈ {Жалоба, Человек}", model="Модель с инструментами класса", modelc="p̂ ≥ τ, класс ∈ {Заказ, Информация о товаре, Статус заказа}", conv="Диалоги с клиентами", convs="агент-консультант · WhatsApp, веб-чат", sig="Сигналы спроса", sigs="намерения · частые вопросы · запросы отсутствующих товаров (агрегаты, без персональных данных)", ana="Агент Analytics", anas="тренды, отчёт о продажах, прогноз", smm="Агент SMM", smms="черновики постов и акций", own2="Владелец", own2s="проверяет и решает, что публиковать",
  sgl="SINGLE", sgls="один агент, все инструменты отправителя", stt="STATIC", stts="маршрутизатор → всегда самый вероятный агент", ada="ADAPTIVE", adas="маршрутизатор + правило уверенности", norouter="без маршрутизатора", one="Один агент с одной инструкцией", ones="все инструменты отправителя", top1="NER + маршрутизатор: один лучший агент", rul="NER + маршрутизатор + правило уверенности", ruls="один агент · разделить · уточнить · человек", spec="Специализированный агент", specs="своя инструкция и инструменты", spec2="Специализированный(е) агент(ы)", samecfg="Одна модель агентов (Qwen3.5-4B + LoRA), инструменты, исполнитель, NER, сценарии и бюджеты → TSR, точность инструментов, передачи, ошибки, задержка", rconf="Калиброванная уверенность маршрутизатора p̂ₖ (недоступные отправителю классы исключены)", r_h="Передать человеку", r_hs="класс Human с p̂ ≥ τ<br><i>«Хочу вернуть товар»</i>", r_1="Один агент", r_1s="один класс с p̂ ≥ τ<br><i>«Где мой заказ 1234?» → Support</i>", r_2="Разделить между двумя агентами", r_2s="два класса с p̂ ≥ τ<br><i>«Есть кроссовки 42? И где мой заказ?» → Sales + Support</i>", r_c="Задать один уточняющий вопрос", r_cs="нет класса ≥ τ, max p̂ ≥ τ_low<br><i>«ну это… короче не то пришло»</i>", r_l="Человек (клиент) / переформулировать (владелец)", r_ls="max p̂ < τ_low или неясно после уточнения",
  m1="Маршрутизатор", m2="NER", m3="LoRA SFT", m4="Сценарии оценки",
  prop="Агент предлагает", props="JSON: инструмент + аргументы + уверенность",
  c1="Проверка схемы", c2="Роли разрешён инструмент?", c3="Валидация аргументов", c4="Бизнес-правила и состояние", c5="Подтверждение клиента", c6="Идемпотентная транзакция с RLS",
  ok="Действие + запись в аудит", rej="Безопасный отказ / эскалация",
  hist="История заказов", feat="Признаки", feats="лаги, скользящие средние, день недели, праздники, цена",
  xgb="Модель XGBoost", bt="Бэктест скользящим окном", bts="против наивного и сезонно-наивного · MAE, RMSE, MASE",
  tool="Инструмент forecast_sales", tools2="агент Analytics отвечает владельцу",
  stage="Этап", weeks=["дек","янв","фев","мар","апр","май"],
  stages=[("0 Согласование с экзаменаторами",0,1,'o'),("1 Датасет и ручной тест",0,4,'b'),("2 Маршрутизатор, NER, RQ1",3,7,'b'),("3 LLM + LoRA",4,9,'b'),("4 Маршрутизатор и агенты",6,11,'b'),("5 Эксперименты RQ2–RQ3 (протокол к 1 марта)",10,15,'r'),("6 Прогноз и интерфейс",4,18,'b'),("6б Агент SMM и draft_post",7,16,'o'),("7 Пояснительная записка",2,22,'g'),("8 Подготовка к защите",20,24,'r')],
  own_t="Собственная разработка", reuse_t="Готовые / открытые компоненты",
  owns=["Датасет диалогов RU/KZ/EN + ручной тест","Маршрутизатор (дообученный многоязычный энкодер) + калибровка","NER (BiLSTM-CRF) с нуля","LoRA-адаптер Qwen3.5 на своих вызовах инструментов","Модель прогноза продаж (XGBoost) + бэктест","Агенты Consultant, Support, Analytics, SMM за маршрутизатором","Контролируемый эксперимент и статистика"],
  reuses=["Базовые веса Qwen3.5-4B (Apache-2.0)","PostgreSQL, pgvector, Keycloak, Cloudflare R2","FastAPI, Next.js, React","Эмбеддинги bge-small для RAG","Открытые датасеты (Bitext, MASSIVE, KazNERD…)"],
 ),
}

def box(t, s='', cls='', w=None):
    st = f' style="width:{w}px"' if w else ''
    return f'<div class="box {cls}"{st}><b>{t}</b>{f"<small>{s}</small>" if s else ""}</div>'

A = '<div class="arrow">→</div>'
V = '<div class="varrow">↓</div>'

def legend(L):
    return (f'<div class="legend"><span><span class="sw" style="border-color:#1d4ed8;background:#dbeafe"></span>{L["lown"]}</span>'
            f'<span><span class="sw" style="border-color:#15803d;background:#dcfce7"></span>{L["lsafe"]}</span>'
            f'<span><span class="sw" style="border-color:#64748b;background:#f8fafc"></span>{L["lreuse"]}</span></div>')

def grid(rows, cols):
    cells = ''.join(f'<div style="display:flex;justify-content:center;align-items:center">{c}</div>' for r in rows for c in r)
    return f'<div style="display:grid;grid-template-columns:{cols};gap:6px 6px;align-items:center">{cells}</div>'

def d_arch(L):
    top = '<div class="row">' + box(L['ch'], L['chs'], w=170) + A + box(L['api'], L['apis'], w=150) + A + \
          box(L['ner'], L['ners'], 'own', 140) + A + box(L['router'], L['routers'], 'own', 160) + A + \
          box(L['agents'], L['agentss'], 'own', 190) + A + box(L['exe'], L['exes'], 'safe', 170) + '</div>'
    # second row aligned under pieces
    bottom = ('<div class="row" style="margin-top:6px;align-items:flex-start">'
              '<div style="width:170px">' + V + box(L['staff'], L['staffs']) + '</div>'
              '<div style="width:22px"></div><div style="width:150px"></div><div style="width:22px"></div><div style="width:140px"></div><div style="width:22px"></div>'
              '<div style="width:160px"><div class="varrow" style="font-size:13px;color:#b45309">↓ ' + L['low'] + '</div>' + box(L['human'], L['humans'], 'warn') + '</div>'
              '<div style="width:22px"></div>'
              '<div style="width:190px"><div class="varrow">↑</div>' + box(L['brain'], L['brains'], 'data') + '</div>'
              '<div style="width:22px"></div>'
              '<div style="width:170px" class="col"><div class="varrow">↓</div>' + box(L['db'], L['dbs'], 'data') + box(L['fc'], L['fcs'], 'own') + '</div>'
              '</div>')
    return '<div class="diagram" id="arch">' + top + bottom + legend(L) + '</div>'

def d_modes(L):
    def colm(name, desc, inner, cls=''):
        return (f'<div class="group" style="width:300px"><div class="glabel">{name}</div><div class="col" style="align-items:center">'
                + box(L['msg'], '', '', 240) + V + inner + V + box(L['llm'], '', '', 240) + V + box(L['tools'], '', 'safe', 240) +
                f'<div style="font-size:13px;color:#475569;margin-top:4px">{desc}</div></div></div>')
    s = colm(L['single'], L['singles'], box('—', 'no routing' if L is T['en'] else 'без маршрутизации', '', 240))
    st = colm(L['static'], L['statics'], box(L['rules'], 'Sales | Support', '', 240))
    ad = colm(L['adaptive'], L['adaptives'], box(L['ner'] + ' + ' + L['router'], 'Sales | Support | Human', 'own', 240))
    return ('<div class="diagram" id="modes"><div class="row" style="align-items:stretch;gap:16px">' + s + st + ad + '</div>'
            f'<div style="margin-top:10px;font-size:14px;text-align:center;font-weight:bold">{L["same"]}</div></div>')

def d_policy(L):
    bar = ('<div style="display:flex;width:760px;height:30px;border-radius:6px;overflow:hidden;border:2px solid #475569">'
           '<div style="flex:3;background:#fde8e8"></div><div style="flex:3;background:#fef3c7"></div><div style="flex:4;background:#dbeafe"></div></div>'
           '<div style="display:flex;width:760px;font-size:14px;margin-top:4px"><div style="flex:3">0</div><div style="flex:3">τ<sub>low</sub></div><div style="flex:3.6">τ<sub>high</sub></div><div>1</div></div>')
    acts = ('<div style="display:flex;width:760px;gap:8px;margin-top:8px">'
            f'<div style="flex:3">{box(L["esc"], "p̂ < τ<sub>low</sub> or class = Human" if L is T["en"] else "p̂ < τ<sub>low</sub> или класс Human", "red")}</div>'
            f'<div style="flex:3">{box(L["clar"], "τ<sub>low</sub> ≤ p̂ < τ<sub>high</sub>", "warn")}</div>'
            f'<div style="flex:4">{box(L["route"], "p̂ ≥ τ<sub>high</sub> → argmax<sub>k</sub> p̂<sub>k</sub>", "own")}</div></div>')
    return f'<div class="diagram" id="policy"><div class="title">{L["conf"]}</div>' + bar + acts + '</div>'

def d_configs(L):
    def colm(name, desc, inner, agent, cls=''):
        return (f'<div class="group" style="width:250px"><div class="glabel">{name} · {desc}</div><div class="col" style="align-items:center">'
                + box(L['msg'], '', '', 220) + V + inner + V + agent + V + box(L['exe'], '', 'safe', 220) + '</div></div>')
    c1 = colm(L['sgl'], L['sgls'], box(L['ner'], L['norouter'], 'own', 220), box(L['one'], L['ones'], 'own', 220))
    c2 = colm(L['stt'], L['stts'], box(L['top1'], '', 'own', 220), box(L['spec'], L['specs'], 'own', 220))
    c3 = colm(L['ada'], L['adas'], box(L['rul'], L['ruls'], 'own', 220), box(L['spec2'], L['specs'], 'own', 220))
    return ('<div class="diagram" id="configs"><div class="row" style="align-items:stretch;gap:12px">' + c1 + c2 + c3 + '</div>'
            f'<div style="margin-top:10px;font-size:13.5px;text-align:center;font-weight:bold;width:780px">{L["samecfg"]}</div></div>')

def d_rule(L):
    W=250
    r1 = '<div class="row" style="gap:10px">' + box(L['r_1'], L['r_1s'], 'own', W) + box(L['r_2'], L['r_2s'], 'own', W) + box(L['r_h'], L['r_hs'], 'red', W) + '</div>'
    r2 = '<div class="row" style="gap:10px;margin-top:10px;justify-content:center">' + box(L['r_c'], L['r_cs'], 'warn', W) + box(L['r_l'], L['r_ls'], 'red', W) + '</div>'
    return f'<div class="diagram" id="rule"><div class="title" style="width:770px">{L["rconf"]}</div>' + r1 + r2 + '</div>'

def d_loop(L):
    E=''
    rows=[[box(L['conv'],L['convs'],'own',250),A,box(L['sig'],L['sigs'],'data',300)],
          [E,E,V],
          [box(L['smm'],L['smms'],'own',250),'<div class="arrow">←</div>',box(L['ana'],L['anas'],'own',300)],
          [V,E,E],
          [box(L['own2'],L['own2s'],'',250),E,E]]
    return '<div class="diagram" id="loop">'+grid(rows,'260px 30px 310px')+'</div>'

def d_data(L):
    left = '<div class="col">' + box(L['src'], '', 'data', 210) + V + box(L['gen'], L['gens'], 'own', 210) + '</div>'
    mid = '<div class="col">' + box(L['corpus'], L['corpuss'] + '<br>' + L['split'], 'own', 220) + '</div>'
    right = '<div class="col">' + box(L['m1'], '', 'own', 150) + box(L['m2'], '', 'own', 150) + box(L['m3'], 'Qwen3.5 + LoRA', 'own', 150) + '</div>'
    op = box(L['open_'], L['opens'], '', 210)
    test = box(L['test'], L['tests'], 'red', 300)
    return ('<div class="diagram" id="data"><div class="row" style="align-items:center">'
            '<div class="col">' + left + op + '</div>' + A + mid + A + right + '</div>'
            '<div class="row" style="margin-top:12px;justify-content:center">' + test + A + box(L['m4'], 'TSR, F1, ECE', 'red', 200) + '</div></div>')

def d_exec(L):
    checks = [L['c1'], L['c2'], L['c3'], L['c4'], L['c5'], L['c6']]
    row = '<div class="row">' + box(L['prop'], L['props'], 'own', 190)
    for c in checks:
        row += A + box(c, '', 'safe', 120)
    row += A + box(L['ok'], '', 'data', 130) + '</div>'
    rej = ('<div style="margin-left:230px;margin-top:6px;font-size:14px;color:#9b1c1c">↳ ' +
           ('any check fails → ' if L is T['en'] else 'любая проверка не пройдена → ') + f'<b>{L["rej"]}</b></div>')
    return '<div class="diagram" id="exec">' + row + rej + '</div>'

def d_fc(L):
    return ('<div class="diagram" id="forecast"><div class="row">' + box(L['hist'], '', 'data', 150) + A + box(L['feat'], L['feats'], '', 220) + A +
            box(L['xgb'], '', 'own', 150) + A + box(L['bt'], L['bts'], 'own', 230) + A + box(L['tool'], L['tools2'], 'safe', 190) + '</div></div>')

def d_gantt(L):
    W = 24
    head = f'<tr><th style="width:280px;text-align:left">{L["stage"]}</th>' + ''.join(f'<th colspan="4" style="width:{4*26}px">{m}</th>' for m in L['weeks']) + '</tr>'
    rows = ''
    for name, a, b, c in L['stages']:
        cells = ''
        cells += f'<td colspan="{W}" style="position:relative;padding:0"><div class="bar {c}" style="position:absolute;top:6px;left:{a/W*100}%;width:{(b-a)/W*100}%"></div></td>'
        rows += f'<tr><td>{name}</td>{cells}</tr>'
    return f'<div class="diagram" id="gantt"><table class="g">{head}{rows}</table></div>'

def d_own(L):
    o = ''.join(f'<li>{x}</li>' for x in L['owns'])
    r = ''.join(f'<li>{x}</li>' for x in L['reuses'])
    return ('<div class="diagram" id="own"><div class="row" style="align-items:stretch;gap:18px">'
            f'<div class="box own" style="width:430px;text-align:left"><b>{L["own_t"]}</b><ul style="margin:6px 0 0 20px;font-size:15px;line-height:1.5">{o}</ul></div>'
            f'<div class="box" style="width:340px;text-align:left"><b>{L["reuse_t"]}</b><ul style="margin:6px 0 0 20px;font-size:15px;line-height:1.5">{r}</ul></div>'
            '</div></div>')

for lang, L in T.items():
    html = f'<html><head><meta charset="utf-8"><style>{CSS}</style></head><body>'
    for f in (d_arch, d_configs, d_rule, d_loop, d_data, d_exec, d_fc, d_gantt, d_own):
        html += f(L) + '<div style="height:30px"></div>'
    html += '</body></html>'
    (OUT / f'diagrams_{lang}.html').write_text(html, encoding='utf-8')
print('ok')

# ---------- narrow variants for the portrait A4 note ----------
def grid(rows, cols):
    cells = ''.join(f'<div style="display:flex;justify-content:center;align-items:center">{c}</div>' for r in rows for c in r)
    return f'<div style="display:grid;grid-template-columns:{cols};gap:6px 6px;align-items:center">{cells}</div>'
def d_arch_doc(L):
    E=''
    rows = [
      [E,E,box(L['ch'],L['chs'],w=300),E,E],
      [E,E,V,E,E],
      [box(L['staff'],L['staffs'],w=230),A,box(L['api'],L['apis'],w=300),E,E],
      [E,E,V,E,E],
      [E,E,box(L['ner'],L['ners'],'own',300),E,E],
      [E,E,V,E,E],
      [E,E,box(L['router'],L['routers'],'own',300),'<div class="arrow" style="color:#b45309">→</div>',box(L['human'],L['humans']+'<br>('+L['low']+')','warn',230)],
      [E,E,V,E,E],
      [box(L['brain'],L['brains'],'data',230),A,box(L['agents'],L['agentss'],'own',300),E,E],
      [E,E,V,E,E],
      [E,E,box(L['exe'],L['exes'],'safe',300),A,box(L['fc'],L['fcs'],'own',230)],
      [E,E,V,E,E],
      [E,E,box(L['db'],L['dbs'],'data',300),E,E],
    ]
    return '<div class="diagram" id="archdoc">'+grid(rows,'240px 30px 310px 30px 240px')+legend(L)+'</div>'
def d_exec_doc(L):
    E=''
    rows=[[box(L['prop'],L['props'],'own',200),A,box(L['c1'],'','safe',170),A,box(L['c2'],'','safe',170)],
          [E,E,E,E,V],
          [box(L['c4'],'','safe',200),'<div class="arrow">←</div>',box(L['c3'],'','safe',170),'<div class="arrow">←</div>','<div style="width:170px"></div>'],
          [V,E,E,E,E],
          [box(L['c5'],'','safe',200),A,box(L['c6'],'','safe',170),A,box(L['ok'],'','data',170)]]
    rej = f'<div style="margin-top:10px;font-size:15px;color:#9b1c1c;text-align:center">' + ('Any check fails → ' if L is T['en'] else 'Любая проверка не пройдена → ') + f'<b>{L["rej"]}</b></div>'
    return '<div class="diagram" id="execdoc">'+grid(rows,'210px 30px 180px 30px 180px')+rej+'</div>'
def d_fc_doc(L):
    E=''
    rows=[[box(L['hist'],'','data',200),A,box(L['feat'],L['feats'],'',230),A,box(L['xgb'],'','own',200)],
          [E,E,E,E,V],
          [box(L['tool'],L['tools2'],'safe',200),'<div class="arrow">←</div>',box(L['bt'],L['bts'],'own',230),'<div class="arrow">←</div>','<div class="box own" style="width:200px"><b>'+('Trained model' if L is T['en'] else 'Обученная модель')+'</b></div>']]
    return '<div class="diagram" id="forecastdoc">'+grid(rows,'210px 30px 240px 30px 210px')+'</div>'
for lang, L in T.items():
    p = OUT / f'diagrams_{lang}.html'
    s = p.read_text(encoding='utf-8').replace('</body></html>', '')
    s += d_arch_doc(L) + '<div style="height:30px"></div>' + d_exec_doc(L) + '<div style="height:30px"></div>' + d_fc_doc(L) + '</body></html>'
    p.write_text(s, encoding='utf-8')
