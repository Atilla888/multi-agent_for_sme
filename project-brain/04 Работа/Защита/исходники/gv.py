"""Academic-style diagrams (Graphviz) for the explanatory note (EN) and the slides (RU).

Style: serif font, black thin lines, white boxes; the team's trained models are shaded
light grey, deterministic safety components have a double border, data stores are cylinders.
Usage: python3 gv.py diag
"""
import subprocess, sys, pathlib

OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else 'diag')
OUT.mkdir(parents=True, exist_ok=True)
FONT = 'Liberation Serif'

HEAD = f'''
  graph [fontname="{FONT}", fontsize=12, nodesep=0.35, ranksep=0.38, pad=0.15, bgcolor=white, newrank=true];
  node  [fontname="{FONT}", fontsize=12, shape=box, style=solid, penwidth=0.9, margin="0.12,0.06", color=black];
  edge  [fontname="{FONT}", fontsize=10.5, penwidth=0.8, arrowsize=0.65, color=black];
'''
OWN = 'style=filled, fillcolor="#e6e6e6"'
SAFE = 'peripheries=2'
DATA = 'shape=cylinder, margin="0.12,0.10"'


def lab(title, sub=''):
    """HTML label: title in regular type, optional second line in smaller italic."""
    t = f'<{title}'
    if sub:
        t += f'<BR/><FONT POINT-SIZE="10"><I>{sub}</I></FONT>'
    return t + '>'


def render(name, src):
    p = OUT / f'{name}.gv'
    p.write_text(src, encoding='utf-8')
    subprocess.run(['dot', '-Tpng', '-Gdpi=220', str(p), '-o', str(OUT / f'{name}.png')], check=True)


T = {
 'en': dict(
  ch=('Customer channels', 'WhatsApp, web chat'), staff=('Staff dashboard', 'owner requests'),
  api=('API gateway', 'FastAPI, Keycloak OIDC, RBAC'), ner=('Entity recogniser', 'BiLSTM-CRF'),
  router=('Router', 'multilingual encoder, calibrated confidence'),
  agents='Specialised agents (Qwen3.5-4B + QLoRA)', cons='Consultant', sup='Support', ana='Analytics', smm='SMM',
  human=('Human operator', 'handoff with context'), tohuman='Human class or\nlow confidence',
  brain=('Business Brain', 'facts, rules, RAG'), exe=('Tool executor', 'validation, permissions, confirmation'),
  db=('PostgreSQL', 'row-level security'), fc=('Sales forecast', 'XGBoost'),
  legend_own='trained by the team', legend_safe='deterministic safety layer', legend_db='data store',
  msg='Message', single=('SINGLE', 'no router'), static=('STATIC', 'top-1 agent'), adaptive=('ADAPTIVE', 'confidence rule'),
  oneagent=('One agent', 'all tools of the sender'), norouter=('no router',), r_top=('Router', 'most probable agent'),
  r_rule=('Router + rule', 'one agent, split, clarify, person'), spec=('Specialised agent', 'own instruction and tools'),
  spec2=('One or two agents,', 'question or person'), exe2='Tool executor',
  r_in=('Message from a customer or the owner',), r_p=('Router', 'p̂<SUB>k</SUB> for the classes permitted to the sender'),
  q_h='p̂<SUB>Human</SUB> ≥ τ ?', q_s='Number of agent\nclasses with p̂<SUB>k</SUB> ≥ τ', q_l='max p̂<SUB>k</SUB> ≥ τ<SUB>low</SUB> and\nnot yet clarified?',
  a_h=('Hand off to a person', '«I want to return an item»'), a_1=('One agent', '«Where is my order 1234?» → Support'),
  a_2=('Split between two agents', '«Size 42 sneakers? And my order?» → Consultant + Support'),
  a_c=('Ask one clarifying question', '«well… the wrong thing came»; the reply is routed again'), a_l=('Customer: hand off to a person', 'owner: ask to rephrase'),
  yes='yes', no='no', reply='reply',
  src=('Catalogue, orders, policies',), gen=('Dialogue generator', 'templates, paraphrases, typos, ru/kk mix'),
  open_=('Open datasets', 'Bitext, MASSIVE, CLINC150, KazNERD, NEREL'), corpus=('Annotated corpus', 'routing label, entities, tool call'),
  m1=('Router',), m2=('Entity recogniser',), m3=('QLoRA fine-tuning', 'Qwen3.5-4B'),
  test=('Hand-written test sets', 'utterances and scenarios; never used in training'), ev=('Evaluation', 'RQ1–RQ3'),
  hist=('Order history',), feat=('Features', 'lags, rolling means, calendar, price, promotions'), xgb=('XGBoost model',),
  bt=('Rolling-origin backtest', 'vs naive and seasonal naive; MAE, RMSE, MASE'), tool=('forecast_sales tool', 'called by the Analytics agent'),
  prop=('Agent decision', 'JSON: tool, arguments'), c1='Schema check', c2='Tool permitted\nfor the role?', c3='Argument\nvalidation',
  c4='Business rules\nand state', c5='Customer\nconfirmation (writes)', c6='Idempotent transaction\nunder RLS',
  ok=('Effect and audit record',), rej=('Safe refusal or escalation',), fail='any check fails',
 ),
 'ru': dict(
  ch=('Каналы клиентов', 'WhatsApp, веб-чат'), staff=('Кабинет сотрудника', 'запросы владельца'),
  api=('API-шлюз', 'FastAPI, Keycloak OIDC, RBAC'), ner=('Распознавание сущностей', 'BiLSTM-CRF'),
  router=('Маршрутизатор', 'многоязычный энкодер, калиброванная уверенность'),
  agents='Специализированные агенты (Qwen3.5-4B + QLoRA)', cons='Consultant', sup='Support', ana='Analytics', smm='SMM',
  human=('Оператор', 'передача с контекстом'), tohuman='класс Human или\nнизкая уверенность',
  brain=('Business Brain', 'факты, правила, RAG'), exe=('Исполнитель', 'валидация, права, подтверждение'),
  db=('PostgreSQL', 'RLS'), fc=('Прогноз продаж', 'XGBoost'),
  legend_own='обучено командой', legend_safe='детерминированная защита', legend_db='хранилище данных',
  msg='Сообщение', single=('SINGLE', 'без маршрутизатора'), static=('STATIC', 'один лучший агент'), adaptive=('ADAPTIVE', 'правило уверенности'),
  oneagent=('Один агент', 'все инструменты отправителя'), norouter=('без маршрутизатора',), r_top=('Маршрутизатор', 'самый вероятный агент'),
  r_rule=('Маршрутизатор + правило', 'один агент, деление, уточнение, человек'), spec=('Специализированный агент', 'своя инструкция и инструменты'),
  spec2=('Один или два агента,', 'вопрос или человек'), exe2='Исполнитель',
  r_in=('Сообщение клиента или владельца',), r_p=('Маршрутизатор', 'p̂<SUB>k</SUB> для классов, доступных отправителю'),
  q_h='p̂<SUB>Human</SUB> ≥ τ ?', q_s='Число классов агентов\nс p̂<SUB>k</SUB> ≥ τ', q_l='max p̂<SUB>k</SUB> ≥ τ<SUB>low</SUB> и\nещё не уточняли?',
  a_h=('Передать человеку', '«Хочу вернуть товар»'), a_1=('Один агент', '«Где мой заказ 1234?» → Support'),
  a_2=('Разделить между двумя агентами', '«Есть кроссовки 42? И где мой заказ?» → Consultant + Support'),
  a_c=('Задать один уточняющий вопрос', '«ну это… короче не то пришло»; ответ маршрутизируется снова'), a_l=('Клиент: передать человеку', 'владелец: просьба переформулировать'),
  yes='да', no='нет', reply='ответ',
  src=('Каталог, заказы, правила',), gen=('Генератор диалогов', 'шаблоны, перефразы, опечатки, ru/kk'),
  open_=('Открытые датасеты', 'Bitext, MASSIVE, CLINC150, KazNERD, NEREL'), corpus=('Размеченный корпус', 'метка маршрута, сущности, вызов'),
  m1=('Маршрутизатор',), m2=('Распознавание сущностей',), m3=('Дообучение QLoRA', 'Qwen3.5-4B'),
  test=('Ручные тестовые наборы', 'реплики и сценарии; в обучении не участвуют'), ev=('Оценка', 'RQ1–RQ3'),
  hist=('История заказов',), feat=('Признаки', 'лаги, скользящие средние, календарь, цена, акции'), xgb=('Модель XGBoost',),
  bt=('Бэктест скользящим окном', 'против наивного и сезонно-наивного; MAE, RMSE, MASE'), tool=('Инструмент forecast_sales', 'вызывает агент Analytics'),
  prop=('Решение агента', 'JSON: инструмент, аргументы'), c1='Проверка схемы', c2='Инструмент\nразрешён роли?', c3='Валидация\nаргументов',
  c4='Бизнес-правила\nи состояние', c5='Подтверждение\nклиента (запись)', c6='Идемпотентная\nтранзакция с RLS',
  ok=('Действие и запись в аудит',), rej=('Безопасный отказ или эскалация',), fail='любая проверка не пройдена',
 ),
}


def L(x):
    return lab(*x) if isinstance(x, tuple) else lab(x)


def br(s):
    return s.replace('\n', '<BR/>')


def legend(t):
    return f'''
  subgraph cluster_legend {{ label=""; color=white; margin=4;
    lg1 [label="{t['legend_own']}", {OWN}, fontsize=10, width=0, height=0];
    lg2 [label="{t['legend_safe']}", {SAFE}, fontsize=10, width=0, height=0];
    lg3 [label="{t['legend_db']}", {DATA}, fontsize=10, width=0, height=0];
    lg1 -> lg2 -> lg3 [style=invis];
  }}'''


def arch(t, lr=False):
    rd = 'LR' if lr else 'TB'
    cells = ''.join(f'<TD BGCOLOR="#e6e6e6" BORDER="1" CELLPADDING="6">{t[k]}</TD>' for k in ('cons', 'sup', 'ana', 'smm'))
    agents = f'<<TABLE BORDER="0" CELLSPACING="6"><TR><TD COLSPAN="4">{t["agents"]}</TD></TR><TR>{cells}</TR></TABLE>>'
    return f'''digraph arch {{ rankdir={rd}; {HEAD}
  ch [label={L(t['ch'])}]; staff [label={L(t['staff'])}];
  api [label={L(t['api'])}];
  ner [label={L(t['ner'])}, {OWN}];
  router [label={L(t['router'])}, {OWN}];
  human [label={L(t['human'])}, style=dashed];
  ag [label={agents}, margin=0.02];
  brain [label={L(t['brain'])}];
  exe [label={L(t['exe'])}, {SAFE}];
  db [label={L(t['db'])}, {DATA}];
  fc [label={L(t['fc'])}, {OWN}];
  {{rank=same; ch; staff;}} {{rank=same; ag; brain; human;}}
  ch -> api; staff -> api; api -> ner -> router -> ag;
  router -> human [style=dashed, label=" {t['tohuman']}"];
  brain -> ag [style=dashed];
  ag -> exe; exe -> db; exe -> fc;
}}'''


def configs(t):
    def col(i, head, mid, agent):
        return f'''
  subgraph cluster_{i} {{ label=<<B>{head[0]}</B><BR/><FONT POINT-SIZE="10"><I>{head[1]}</I></FONT>>; style=solid; penwidth=0.8; margin=10;
    m{i} [label="{t['msg']}"]; n{i} [label={L(t['ner'])}, {OWN}]; r{i} [label={L(mid)}, {OWN if i else 'style=dashed, color=gray45, fontcolor=gray45'}];
    g{i} [label={L(agent)}, {OWN}]; e{i} [label="{t['exe2']}", {SAFE}];
    m{i} -> n{i} -> r{i} -> g{i} -> e{i};
  }}'''
    s = col(0, t['single'], t['norouter'], t['oneagent'])
    s += col(1, t['static'], t['r_top'], t['spec'])
    s += col(2, t['adaptive'], t['r_rule'], t['spec2'])
    return f'digraph configs {{ rankdir=TB; {HEAD} {s} }}'.replace('r0 [label=<—>, style=dashed]', 'r0 [label=<—>, style=dashed, color=gray50, fontcolor=gray50]')


def rule(t):
    D = 'shape=diamond, margin="0.18,0.08", fontsize=11'
    return f'''digraph rule {{ rankdir=TB; {HEAD}
  in [label={L(t['r_in'])}, shape=box, style=rounded];
  p [label={L(t['r_p'])}, {OWN}];
  qh [label=<{br(t['q_h'])}>, {D}];
  qs [label=<{br(t['q_s'])}>, {D}];
  ql [label=<{br(t['q_l'])}>, {D}];
  ah [label={L(t['a_h'])}];
  a1 [label={L(t['a_1'])}];
  a2 [label={L(t['a_2'])}];
  ac [label={L(t['a_c'])}];
  al [label={L(t['a_l'])}];
  in -> p -> qh;
  qh -> ah [label=" {t['yes']}"];
  qh -> qs [label=" {t['no']}"];
  qs -> a1 [label=" 1"]; qs -> a2 [label=" 2"]; qs -> ql [label=" 0"];
  ql -> ac [label=" {t['yes']}"]; ql -> al [label=" {t['no']}"];
  {{rank=same; ah; qs;}}
}}'''


def data(t):
    return f'''digraph data {{ rankdir=LR; {HEAD}
  src [label={L(t['src'])}, {DATA}]; gen [label={L(t['gen'])}]; op [label={L(t['open_'])}, {DATA}];
  cor [label={L(t['corpus'])}, {DATA}];
  m1 [label={L(t['m1'])}, {OWN}]; m2 [label={L(t['m2'])}, {OWN}]; m3 [label={L(t['m3'])}, {OWN}];
  test [label={L(t['test'])}, style=dashed]; ev [label={L(t['ev'])}];
  src -> gen -> cor; op -> cor; cor -> m1; cor -> m2; cor -> m3;
  m1 -> ev; m2 -> ev; m3 -> ev; test -> ev;
  {{rank=same; src; op;}} {{rank=same; test; cor;}}
}}'''


def forecast(t):
    return f'''digraph forecast {{ rankdir=TB; {HEAD}
  h [label={L(t['hist'])}, {DATA}]; f [label={L(t['feat'])}]; x [label={L(t['xgb'])}, {OWN}];
  b [label={L(t['bt'])}]; tl [label={L(t['tool'])}, {SAFE}];
  {{rank=same; h; f; x;}} {{rank=same; b; tl;}}
  h -> f -> x; x -> b; b -> tl;
}}'''


def execchain(t):
    cs = [t[k] for k in ('c1', 'c2', 'c3', 'c4', 'c5', 'c6')]
    nodes = '\n'.join(f'  c{i} [label=<{br(c)}>, {SAFE}];' for i, c in enumerate(cs))
    return f'''digraph exec {{ rankdir=TB; {HEAD}
  p [label={L(t['prop'])}, {OWN}];
{nodes}
  ok [label={L(t['ok'])}, {DATA}];
  rej [label={L(t['rej'])}, style=dashed];
  {{rank=same; p; c0; c1; c2;}} {{rank=same; c3; c4; c5; ok;}}
  p -> c0 -> c1 -> c2; c2 -> c3; c3 -> c4 -> c5 -> ok;
  c1 -> rej [style=dashed, label=" {t['fail']}"];
}}'''


for lang, t in T.items():
    render(f'archdoc_{lang}', arch(t))
    render(f'arch_{lang}', arch(t, lr=True))
    render(f'configs_{lang}', configs(t))
    render(f'rule_{lang}', rule(t))
    render(f'data_{lang}', data(t))
    render(f'forecastdoc_{lang}', forecast(t))
    render(f'execdoc_{lang}', execchain(t))
print('ok')
