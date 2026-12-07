"""Fill the IITU defence template with the project content (Russian)."""
import copy, sys
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from PIL import Image

TPL, OUT = sys.argv[1], sys.argv[2]
D = '/home/user/work/diag/'
SHOT = '/home/user/multi-agent_for_sme/docs/screenshots/ui-channels/'
RED = RGBColor(0x92, 0x00, 0x00); BLUE = RGBColor(0x25, 0x63, 0xEB); NAVY = RGBColor(0x1B, 0x2A, 0x4A)
GRAY = RGBColor(0x37, 0x41, 0x51); WHITE = RGBColor(0xFF, 0xFF, 0xFF)

prs = Presentation(TPL)
S = list(prs.slides)

def by_id(slide, i):
    return next(sh for sh in slide.shapes if sh.shape_id == i)

def set_text(sh, paras, size=None, bold=None, color=None):
    """Replace text keeping the formatting of the first run; paras: str or list of str."""
    if isinstance(paras, str): paras = [paras]
    tf = sh.text_frame
    p0 = tf.paragraphs[0]
    r0 = p0.runs[0] if p0.runs else None
    rpr = copy.deepcopy(r0._r.find('{http://schemas.openxmlformats.org/drawingml/2006/main}rPr')) if r0 is not None else None
    ppr = copy.deepcopy(p0._p.find('{http://schemas.openxmlformats.org/drawingml/2006/main}pPr'))
    for p in list(tf.paragraphs)[1:]: p._p.getparent().remove(p._p)
    for r in list(p0.runs): r._r.getparent().remove(r._r)
    for k, text in enumerate(paras):
        p = p0 if k == 0 else tf.add_paragraph()
        if k > 0 and ppr is not None: p._p.insert(0, copy.deepcopy(ppr))
        r = p.add_run(); r.text = text
        if rpr is not None:
            old = r._r.find('{http://schemas.openxmlformats.org/drawingml/2006/main}rPr')
            if old is not None: r._r.remove(old)
            r._r.insert(0, copy.deepcopy(rpr))
        if size: r.font.size = Pt(size)
        if bold is not None: r.font.bold = bold
        if color is not None: r.font.color.rgb = color

def remove(slide, ids):
    for sh in [s for s in slide.shapes if s.shape_id in ids]: sh._element.getparent().remove(sh._element)

def textbox(slide, x, y, w, h, paras, size=12, bold=False, color=GRAY, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, italic=False):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)); tf = tb.text_frame; tf.word_wrap = True
    tf.vertical_anchor = anchor
    for m in ('margin_left', 'margin_right'): setattr(tf, m, Inches(0.05))
    if isinstance(paras, str): paras = [paras]
    for k, t in enumerate(paras):
        p = tf.paragraphs[0] if k == 0 else tf.add_paragraph(); p.alignment = align
        b = bold
        if isinstance(t, tuple): t, b = t
        r = p.add_run(); r.text = t; f = r.font; f.size = Pt(size); f.bold = b; f.italic = italic; f.color.rgb = color; f.name = 'Calibri'
        p.space_after = Pt(3)
    return tb

def rect(slide, x, y, w, h, fill, line=None):
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid(); s.fill.fore_color.rgb = fill
    if line: s.line.color.rgb = line; s.line.width = Pt(0.75)
    else: s.line.fill.background()
    s.shadow.inherit = False
    return s

def card(slide, x, y, w, h, title, lines, stripe=BLUE, size=11):
    rect(slide, x, y, w, h, WHITE, RGBColor(0xD1, 0xD5, 0xDB)); rect(slide, x, y, 0.06, h, stripe)
    textbox(slide, x + 0.15, y + 0.06, w - 0.25, 0.3, title, size=12.5, bold=True, color=NAVY)
    textbox(slide, x + 0.15, y + 0.38, w - 0.25, h - 0.42, lines, size=size)

def picture(slide, path, x, y, w=None, h=None):
    """Fit picture inside the (x, y, w, h) box, centred."""
    iw, ih = Image.open(path).size
    if w and h:
        if iw / ih > w / h: pw, ph = w, w * ih / iw
        else: ph, pw = h, h * iw / ih
        x += (w - pw) / 2; y += (h - ph) / 2
    elif w: pw, ph = w, w * ih / iw
    else: ph, pw = h, h * iw / ih
    return slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(pw), Inches(ph))

def bar(slide, y, label, text, h=0.62):
    rect(slide, 0.3, y, 9.4, h, RED)
    textbox(slide, 0.45, y, 1.9, h, label, size=12, bold=True, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
    textbox(slide, 2.3, y, 7.3, h, text, size=11.5, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)

NOTES = {}
def notes(slide, text):
    NOTES[slide.slide_id] = text

def header_slide(src_index, title):
    """New slide with the template header bar (copied from a template slide), appended at the end."""
    src = S[src_index]
    new = prs.slides.add_slide(src.slide_layout)
    for ph in list(new.placeholders): ph._element.getparent().remove(ph._element)
    for sh in src.shapes:
        if sh.shape_id in (2, 3, 4): new.shapes._spTree.append(copy.deepcopy(sh._element))
    set_text(by_id(new, 4), title)
    return new

# ---------------- slide 1: title ----------------
s = S[0]
hd = by_id(s, 18); hd.top = Inches(0.22); hd.left = Inches(1.7); hd.width = Inches(6.6)
set_text(hd, ['ФАКУЛЬТЕТ ЦИФРОВЫХ ТЕХНОЛОГИЙ, КРЕАТИВНЫХ ИНДУСТРИЙ И БИЗНЕСА', 'Кафедра компьютерной инженерии'], size=10)
t = by_id(s, 10); t.left, t.top, t.width, t.height = Inches(0.9), Inches(1.75), Inches(8.2), Inches(1.6)
set_text(t, 'Разработка интеллектуальной адаптивной мультиагентной платформы для автоматизации взаимодействия с клиентами и бизнес-аналитики в МСБ', size=19)
t.text_frame.word_wrap = True
for i, txt in ((11, 'Студенты: Омирзак Ербарак, Кенебай Атилла, Аралбаев Бексултан, гр. IT2-2306'),
               (12, 'Научный руководитель: Дузбаев Н. Т., PhD, ассоц. профессор, проректор по цифровизации и инновациям'),
               (13, 'Образовательная программа: 6B06110 — «Программная инженерия»')):
    sh = by_id(s, i); sh.width = Inches(9.2); sh.text_frame.word_wrap = True
    full = sh.text_frame.text; lab = full.split(':')[0] + ':'
    # keep bold label run + regular value run
    p = sh.text_frame.paragraphs[0]; runs = p.runs
    lab_new, val = txt.split(':', 1)
    runs[0].text = lab_new + ':'
    for r in runs[1:]: r.text = ''
    if len(runs) > 1: runs[1].text = val
    else: r = p.add_run(); r.text = val
    for extra in list(sh.text_frame.paragraphs)[1:]: extra._p.getparent().remove(extra._p)
notes(s, 'Представить тему, команду и руководителя. Тема: «Development of an Intelligent Adaptive Multi-Agent Platform for Customer Interaction Automation and Business Analytics in SMEs».')

# ---------------- slide 2: aim and tasks ----------------
s = S[1]
set_text(by_id(s, 7), 'Разработать адаптивную мультиагентную платформу для МСБ, где обученный маршрутизатор распределяет сообщения клиентов и владельца между специализированными агентами, и экспериментально оценить маршрутизатор, адаптивную маршрутизацию и специализацию агентов.')
tasks = [('Анализ предметной области', 'Обзор литературы: мультиагентные LLM-системы, маршрутизация, вызов инструментов, NER, прогноз; научный пробел'),
         ('Требования и архитектура', 'Модель данных с RLS, 10 бизнес-инструментов, Business Brain + RAG, безопасный исполнитель'),
         ('Датасет RU / KZ / EN', 'Генератор размеченных диалогов с клиентами и ручной тестовый набор 300–500 реплик'),
         ('Собственные модели', 'Маршрутизатор XLM-RoBERTa base, NER BiLSTM-CRF, QLoRA-адаптер Qwen3.5-4B, прогноз XGBoost'),
         ('Платформа и агенты', 'Агенты Consultant и Support для клиента, Analytics и SMM для владельца, передача человеку; WhatsApp и веб-чат'),
         ('Эксперимент', 'RQ1: маршрутизатор против Qwen-маршрутизатора; RQ2–RQ3: SINGLE / STATIC / ADAPTIVE на 230–300 сценариях')]
for k, (a, b) in enumerate(tasks):
    set_text(by_id(s, 12 + 6 * k), f'Задача {k + 1}. {a}')
    set_text(by_id(s, 13 + 6 * k), b)
notes(s, 'Цель одним предложением. Подчеркнуть: интеллект системы — наши обученные модели, а не вызов чужого API.')

# ---------------- slide 3: team ----------------
s = S[2]
remove(s, [11, 18, 25, 26, 27, 28, 29, 30, 31])
cards = [[5, 6, 7, 8, 9, 10], [12, 13, 14, 15, 16, 17], [19, 20, 21, 22, 23, 24]]
olds = [0.28, 2.66, 5.04]; news = [0.35, 3.5, 6.65]; k = 3.0 / 2.2
# main task chosen by the team (first item); the remaining work was assigned at random
people = [('Омирзак Ербарак', 'team/erbarak.jpg', ['Роль: клиентский канал и знания', 'Веб-чат для клиентов на сайте', 'NER: находит товар, количество, номер заказа', 'Business Brain: ответы по документам бизнеса', 'Прогноз продаж (XGBoost) и база данных']),
          ('Кенебай Атилла', 'team/atilla.jpg', ['Роль: ML-ядро и эксперимент', 'Дообучение Qwen3.5-4B (QLoRA), на котором работают агенты', 'Маршрутизатор XLM-R: какому агенту передать сообщение', 'Безопасность входа и прав (Keycloak)', 'Эксперимент и статистическая проверка']),
          ('Аралбаев Бексултан', 'team/bexultan.jpg', ['Роль: данные и агенты', 'Сбор и разметка датасета для обучения', 'Агенты и их 10 бизнес-инструментов', 'Канал WhatsApp и кабинет сотрудника', 'Передача сложного диалога оператору'])]
for c, ids in enumerate(cards):
    for i in ids:
        sh = by_id(s, i)
        sh.left = Inches(news[c] + (sh.left / 914400 - olds[c]) * k); sh.width = Emu(int(sh.width * k))
    x0 = news[c]; name, photo, items = people[c]
    by_id(s, ids[0]).height = Inches(4.05)                      # card frame
    remove(s, [ids[3]])                                        # "Фото 3*4" placeholder
    picture(s, photo, x0 + 0.15, 1.72, 1.02, 1.36)
    first, last = name.split(' ')
    textbox(s, x0 + 1.25, 1.72, 1.7, 1.36, [(first, True), (last, True), ('IT2-2306', False)], size=12, color=NAVY, anchor=MSO_ANCHOR.MIDDLE)
    line = by_id(s, ids[4]); line.top = Inches(3.2)
    body = by_id(s, ids[5]); body.top = Inches(3.28); body.height = Inches(2.0)
    set_text(body, items, size=10.5)
    _p0 = body.text_frame.paragraphs[0]; _p0.runs[0].font.bold = True; _p0.runs[0].font.color.rgb = RED
    _pPr = _p0._p.get_or_add_pPr(); _pPr.set('marL', '0'); _pPr.set('indent', '0')
    for _b in list(_pPr): 
        if _b.tag.endswith('}buChar') or _b.tag.endswith('}buAutoNum'): _pPr.remove(_b)
    from lxml import etree as _et2
    _A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
    for _b in list(_pPr):
        if _b.tag in (_A+'buFont', _A+'buClr', _A+'buClrTx', _A+'buSzPct', _A+'buSzPts', _A+'buSzTx', _A+'buFontTx'): _pPr.remove(_b)
    _pos = sum(1 for _b in _pPr if _b.tag in (_A+'lnSpc', _A+'spcBef', _A+'spcAft'))
    _pPr.insert(_pos, _et2.Element(_A+'buNone'))
remove(s, [32])
notes(s, 'У каждого одна роль: Ербарак — клиентский канал и знания бизнеса, Атилла — ML-ядро и эксперимент, Бексултан — данные и агенты.')

# ---------------- slide 4: relevance ----------------
s = S[3]
set_text(by_id(s, 8), ['• 69,1 % действующих субъектов МСБ Казахстана — индивидуальные предприниматели (БНС, 01.09.2025).',
                       '• Обращения клиентов повторяются: товар, заказ, доставка, оплата, возврат; ответ требует данных бизнеса.',
                       '• Ассистенты на платных LLM API передают сообщения клиентов внешнему провайдеру, а решение о действии принимает сама модель.',
                       '• Разделение одной задачи между несколькими LLM-агентами не гарантирует выигрыша; исследований маршрутизации между агентами обученным маршрутизатором на RU/KZ не найдено.'], size=11.5)
set_text(by_id(s, 15), 'Неизвестно, заменит ли обученный маршрутизатор на XLM-RoBERTa base LLM-маршрутизатор на RU/KZ/EN и нужны ли адаптивность и специализация агентов.')
set_text(by_id(s, 19), 'Ответы 24/7 в мессенджерах, безопасные заказы, а для владельца — отчёты, прогноз и черновики постов.')
set_text(by_id(s, 23), 'Малые открытые модели (Qwen3.5) и LoRA дообучаются на бесплатных GPU; GPT-4o решает менее половины задач τ-bench и 10–20 % задач ECom-Bench.')
notes(s, 'Проблема: типовые обращения + данные бизнеса + риск ошибочных действий. Пробел: маршрутизация между агентами малой обученной моделью, её адаптивность и польза специализации на RU/KZ/EN.')

# ---------------- slide 5: object and subject ----------------
s = S[4]
set_text(by_id(s, 8), ''); set_text(by_id(s, 14), '')
set_text(by_id(s, 10), 'Процессы взаимодействия с клиентами и бизнес-аналитики на малых и средних предприятиях.')
set_text(by_id(s, 16), 'Маршрутизация сообщений между специализированными LLM-агентами обученной моделью на основе XLM-RoBERTa base с калиброванной уверенностью и организация агентов за ней.')
notes(s, 'Объект — процессы МСБ. Предмет — наша оркестрация и модели.')

# ---------------- slide 6: theory + architecture (1/3) ----------------
s6 = S[5]
remove(s6, [7, 11, 15, 16, 17])
set_text(by_id(s6, 4), 'Теоретическая база и общая архитектура (1/3)')
picture(s6, D + 'archdoc_ru.png', 0.3, 0.92, 5.2, 4.45)
card(s6, 5.7, 0.92, 4.0, 2.25, 'Роли агентов и каналы', ['• Клиент: Consultant (товар, заказ после подтверждения) и Support (заказ, доставка)', '• Владелец: Analytics (отчёты, прогноз) и SMM (черновики постов)', '• Маршрутизатор знает отправителя: клиенту агенты владельца недоступны', '• Возврат, жалоба, низкая уверенность → человек'], size=10.5)
card(s6, 5.7, 3.3, 4.0, 2.05, 'Технологический стек', ['• FastAPI, Pydantic, SQLAlchemy · Next.js, React', '• PostgreSQL + pgvector + RLS, Redis, Keycloak, Cloudflare R2', '• PyTorch, PEFT / QLoRA, scikit-learn, XGBoost', '• Docker Compose · обучение на GPU Kaggle'], stripe=RED, size=10.5)
notes(s6, 'Путь сообщения: канал → API → NER → маршрутизатор → агент → исполнитель → БД. Синие блоки — наши модели. Маршрутизатор отправляет сообщение одному или двум агентам, уточняет или передаёт человеку.')

# ---------------- new slides (appended, reordered later) ----------------
s7 = header_slide(7, 'Собственные модели и датасет (2/3)')
picture(s7, D + 'data_ru.png', 0.3, 0.95, 4.55, 3.35)
rows = [('Модель', 'Архитектура', 'Базовый вариант', 'Метрика'),
        ('Маршрутизатор (5 классов)', 'XLM-RoBERTa base, дообученный + калибровка', 'Qwen zero-/few-shot; TF-IDF + LogReg', 'Macro-F1, ECE, задержка'),
        ('NER', 'BiLSTM-CRF с нуля', 'Regex + словарь', 'F1 сущностей'),
        ('LLM-агенты', 'Qwen3.5-4B + QLoRA', 'Qwen3.5-4B без дообучения', 'Точность инструмента'),
        ('Прогноз продаж', 'XGBoost', 'Наивный, сезонный', 'MAE, MASE')]
tb = s7.shapes.add_table(len(rows), 4, Inches(5.05), Inches(1.0), Inches(4.65), Inches(3.2)).table
for c, w in enumerate((1.15, 1.45, 1.15, 0.9)): tb.columns[c].width = Inches(w)
for r, row in enumerate(rows):
    for c, val in enumerate(row):
        cell = tb.cell(r, c); cell.text = val
        para = cell.text_frame.paragraphs[0]; f = para.runs[0].font; f.size = Pt(10); f.name = 'Calibri'; f.bold = r == 0 or c == 0
        f.color.rgb = WHITE if r == 0 else GRAY
        cell.fill.solid(); cell.fill.fore_color.rgb = NAVY if r == 0 else (RGBColor(0xEF, 0xF6, 0xFF) if r % 2 else WHITE)
        cell.margin_left = cell.margin_right = Inches(0.05)
bar(s7, 4.55, 'Собственный вклад:', 'Каждая модель обучается командой и сравнивается с простой базовой моделью — измеримый результат, а не обёртка над чужим API.')
notes(s7, 'Датасет: генератор с известной разметкой + открытые корпуса. Ручной тест не участвует в обучении. Четыре модели, у каждой базовый вариант и метрика.')

s8 = header_slide(7, 'Маршрутизатор и дизайн эксперимента (3/3)')
picture(s8, D + 'configs_ru.png', 0.3, 0.92, 5.3, 3.5)
card(s8, 5.75, 0.92, 3.95, 1.95, 'Правило ADAPTIVE', ['«Где мой заказ 1234?» → Support', '«Есть кроссовки 42? И где мой заказ?» → Consultant + Support', '«короче не то пришло» → уточнение, затем человек', 'Возврат или жалоба → человек'], stripe=RED, size=10)
card(s8, 5.75, 3.0, 3.95, 1.45, 'Вопросы исследования', ['RQ1: наш маршрутизатор против Qwen-маршрутизатора (zero-/few-shot): точность, Macro-F1, ECE, задержка.', 'RQ2: ADAPTIVE против STATIC по TSR.', 'RQ3: STATIC против SINGLE (один агент со всеми инструментами) по TSR.'], size=10.5)
bar(s8, 4.55, 'Гипотезы:', 'на казахском и по калибровке наш маршрутизатор отличается от Qwen; ADAPTIVE и специализация меняют TSR. Тест Макнемара, бутстрэп, поправка Холма.')
notes(s8, 'Примеры: «Где мой заказ 1234?» → Support; «Есть кроссовки 42? И где мой заказ?» → Consultant и Support; «короче не то пришло» → уточнение или менеджер. Конфигурации отличаются только маршрутизацией; модель агентов, инструменты и сценарии одинаковы. Пороги фиксируются на валидации до основного прогона.')

# ---------------- slide 8 template: results ----------------
s = S[7]
set_text(by_id(s, 5), 'Реализованное ядро платформы и слой безопасного исполнения')
for i in (7, 9): set_text(by_id(s, i), '')
picture(s, D + 'mock_payment.png', 0.35, 1.2, 4.5, 2.75)
picture(s, D + 'execdoc_ru.png', 5.2, 1.2, 4.5, 2.75)
textbox(s, 0.3, 3.98, 4.6, 0.25, 'Рис. 1. Макет: заказ, ссылка на оплату, подтверждение после webhook', size=9.5, italic=True, align=PP_ALIGN.CENTER)
textbox(s, 5.15, 3.98, 4.6, 0.25, 'Рис. 2. Проверки исполнителя перед любым действием', size=9.5, italic=True, align=PP_ALIGN.CENTER)
set_text(by_id(s, 12), 'Ядро реализовано и проверено 243 автотестами: данные с RLS, 10 инструментов, Business Brain + RAG, кабинет, канал WhatsApp. Ошибка модели ведёт к отказу, а не к неверному заказу.')
notes(s, 'Показать, что уже работает, и слой безопасного исполнения. Рис. 1 — макет диалога (ответы агента сымитированы): заказ создаётся и резервируется, клиент получает ссылку на оплату, подтверждение приходит только после подписанного webhook провайдера; агент не может отметить заказ оплаченным (FR-PAY-001). Реализовано: заказ, резерв, подтверждение; оплата — следующий шаг.')

s10 = header_slide(7, 'Статус работы и план эксперимента')
picture(s10, D + 'gantt_ru.png', 0.3, 0.95, 5.9, 3.45)
card(s10, 6.4, 0.95, 3.3, 1.65, 'Готово', ['• Модель данных, RLS, 10 инструментов', '• Business Brain + RAG, Keycloak', '• Кабинет сотрудника, канал WhatsApp', '• Архитектура моделей и протокол'], stripe=RGBColor(0x15, 0x80, 0x3D), size=10)
card(s10, 6.4, 2.75, 3.3, 1.65, 'Впереди', ['• Датасет и ручной тест (дек–янв)', '• Маршрутизатор и RQ1 → QLoRA Qwen', '• Агенты Consultant/Support/Analytics/SMM → RQ2, RQ3', '• Эксперимент: март – начало апреля 2027'], stripe=RED, size=10)
bar(s10, 4.55, 'Результаты:', 'Точность маршрутизаторов и TSR конфигураций появятся только из журнала эксперимента. Протокол фиксируется до 1 марта 2027 г.')
notes(s10, 'Честно о статусе: чисел результатов пока нет, они будут только из прогонов. Порядок: датасет и маршрутизатор → RQ1 (агенты не нужны) → QLoRA одной Qwen для всех агентов → агенты → RQ2 и RQ3.')

s11 = header_slide(7, 'Как работают наши модели: NER и маршрутизатор')
card(s11, 0.3, 0.92, 4.6, 3.5, 'NER — извлечение сущностей', [
    'Находит в тексте сообщения товар, количество, номер заказа, город и дату.',
    'Пример: «Нужно 2 пачки зелёного чая 100 г, доставка в Алматы» → ТОВАР: зелёный чай 100 г; КОЛИЧЕСТВО: 2; ГОРОД: Алматы.',
    'Зачем: инструменты принимают только точные значения — товар из каталога, число, номер заказа. NER выделяет их из свободного текста, товар сверяется с каталогом, и агент получает готовые аргументы вместо того, чтобы угадывать их сам.',
    'Модель: BiLSTM-CRF, обучаем с нуля. Сравнение: регулярные выражения + словарь каталога. Метрика: F1 по сущностям.'], size=12)
card(s11, 5.1, 0.92, 4.6, 3.5, 'Маршрутизатор и RQ1', [
    'Наш: XLM-RoBERTa base (100 языков, включая казахский), дообученный на нашем датасете: 5 выходов (Consultant, Support, Human, Analytics, SMM) + калибровка уверенности.',
    'Против: Qwen3.5-4B с промптом — zero-shot (только описания агентов) и few-shot (описания + примеры); простая база TF-IDF + логистическая регрессия.',
    'Один ручной тест RU/KZ/EN: точность, Macro-F1, ECE, задержка. Агенты для RQ1 не нужны.'], stripe=RED, size=12)
bar(s11, 4.55, 'Вместе:', 'маршрутизатор выбирает агента, NER даёт точные аргументы, дообученная Qwen вызывает инструменты; решение о действии принимает исполнитель.')
notes(s11, 'NER превращает свободный текст в точные значения для инструментов. Маршрутизатор: сравниваем нашу маленькую модель с большой Qwen, которой агентов описали в промпте; RQ1 проверяется на размеченных сообщениях без запуска агентов.')

def arrow(slide, x1, y1, x2, y2, color=GRAY):
    from pptx.enum.shapes import MSO_CONNECTOR
    from pptx.oxml.ns import qn
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color; c.line.width = Pt(1.5)
    ln = c.line._get_or_add_ln(); tail = ln.makeelement(qn('a:tailEnd'), {'type': 'triangle'}); ln.append(tail)
    return c

def box(slide, x, y, w, h, lines, fill, fg=GRAY, size=10.5, bold_first=True):
    rect(slide, x, y, w, h, fill, RGBColor(0x6B, 0x72, 0x80))
    textbox(slide, x, y, w, h, [(lines[0], bold_first)] + lines[1:], size=size, color=fg, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

s12 = header_slide(7, 'LoRA: как мы дообучаем Qwen3.5-4B')
LG = RGBColor(0xE5, 0xE7, 0xEB)
box(s12, 0.35, 2.05, 0.85, 0.75, ['Вход', 'x'], WHITE)
box(s12, 1.65, 1.0, 1.9, 1.45, ['W₀', 'исходные веса Qwen', 'заморожены, 4 бита'], LG)
box(s12, 1.65, 2.9, 0.85, 0.7, ['A', 'r × d'], RGBColor(0xFE, 0xE2, 0xE2))
box(s12, 2.7, 2.9, 0.85, 0.7, ['B', 'd × r'], RGBColor(0xFE, 0xE2, 0xE2))
box(s12, 4.0, 2.05, 0.6, 0.75, ['+'], WHITE, size=16)
box(s12, 4.95, 2.05, 0.8, 0.75, ['Выход', 'h'], WHITE)
arrow(s12, 1.2, 2.3, 1.65, 1.75); arrow(s12, 1.2, 2.6, 1.65, 3.25)
arrow(s12, 2.5, 3.25, 2.7, 3.25); arrow(s12, 3.55, 1.75, 4.0, 2.3); arrow(s12, 3.55, 3.25, 4.0, 2.6)
arrow(s12, 4.6, 2.42, 4.95, 2.42)
textbox(s12, 1.55, 3.65, 2.2, 0.3, 'обучаются только A и B', size=10, italic=True, color=RED, align=PP_ALIGN.CENTER)
textbox(s12, 0.3, 4.0, 5.5, 0.45, 'h = W₀·x + (α / r)·B·A·x,   r — малый ранг (r ≪ d)', size=12, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
card(s12, 6.0, 0.92, 3.7, 3.5, 'Как это работает', [
    '1. Дообучение — подстройка весов модели под нашу задачу на наших примерах.',
    '2. Полное дообучение меняет все 4 млрд весов и требует много памяти GPU.',
    '3. LoRA замораживает исходные веса и добавляет к слою две узкие матрицы A и B; обучаются только они [Hu и др., 2022].',
    '4. QLoRA хранит замороженные веса в 4 битах, поэтому хватает одной GPU на 16–24 ГБ.',
    '5. Результат — небольшой файл-адаптер, который подключается к той же Qwen; один адаптер для всех агентов.'], size=11)
bar(s12, 4.55, 'Чему учим:', 'выдавать решение в нашем JSON-формате (ответ, вызов инструмента, уточнение, передача человеку) с верными аргументами на RU/KZ. Сравнение: та же Qwen без адаптера.')
notes(s12, 'В статье LoRA для GPT-3 175B число обучаемых параметров уменьшилось в 10 000 раз, а потребность в памяти GPU — в 3 раза, без дополнительной задержки при работе модели (Hu и др., 2022). Мы обучаем адаптер один раз и используем его во всех трёх конфигурациях эксперимента.')

# ---------------- slide 9 template: proposals ----------------
s = S[8]
items = [('Адаптивная маршрутизация', 'Свой маршрутизатор с калиброванной уверенностью: один агент, два агента, уточнение или человек.'),
         ('Специализированные агенты', 'Consultant и Support для клиента, Analytics и SMM для владельца; клиенту агенты владельца недоступны.'),
         ('Безопасный исполнитель', '10 инструментов: проверка схемы, прав роли, бизнес-правил, подтверждения клиента; транзакция под RLS.'),
         ('Business Brain и каналы', 'Контекст из БД и документов (RAG); общий слой каналов: WhatsApp и веб-чат.')]
for k, (a, b) in enumerate(items):
    set_text(by_id(s, 8 + 7 * k), a); set_text(by_id(s, 10 + 7 * k), b)
set_text(by_id(s, 32), '💡 Методологическая база: Design Science Research (Hevner, Peffers), контролируемый эксперимент (Wohlin), ISO/IEC 25010.')
notes(s, 'Четыре разработанных решения. Главное — разделение интеллекта и полномочий.')

# ---------------- slide 10 template: effect ----------------
s = S[9]
vals = [('🧠', '4', 'собственные модели', 'маршрутизатор, NER, LoRA-адаптер Qwen3.5, прогноз продаж'),
        ('🛡', '10', 'проверяемых инструментов', 'ошибка модели не превращается в неверный заказ или резерв'),
        ('🔒', '0', 'вызовов внешних LLM API', 'данные клиентов остаются под контролем владельца бизнеса')]
for k, (ic, v, lab, d) in enumerate(vals):
    set_text(by_id(s, 6 + 5 * k), ic); set_text(by_id(s, 7 + 5 * k), v); set_text(by_id(s, 8 + 5 * k), lab); set_text(by_id(s, 9 + 5 * k), d)
set_text(by_id(s, 22), 'Сравнение обученного маршрутизатора на XLM-RoBERTa base с LLM-маршрутизатором Qwen3.5-4B и проверка пользы адаптивности и специализации агентов.')
set_text(by_id(s, 25), 'Предприятие МСБ отвечает клиентам 24/7, безопасно оформляет заказы и получает прогноз спроса без платных API.')
set_text(by_id(s, 28), 'Код платформы, протокол эксперимента и сценарии оценки хранятся в репозитории проекта.')
notes(s, 'Эффект в числах — только проверяемые факты. Метрики качества (TSR и др.) появятся после эксперимента.')

# ---------------- slide 11 template: conclusions ----------------
s = S[10]
concl = ['Разделение работы между LLM-агентами выигрыша не гарантирует, а в AutoGen следующего агента может выбирать сама LLM; обученный маршрутизатор на RU/KZ/EN не изучен — научный пробел.',
         'Спроектирована архитектура, где интеллект отделён от полномочий: модели предлагают, исполнитель с RLS решает.',
         'Реализовано ядро платформы: данные, 10 инструментов, Business Brain + RAG, кабинет, канал WhatsApp; 243 автотеста прошли.',
         'Спроектированы маршрутизатор с адаптивным правилом, агенты Consultant, Support, Analytics, SMM и четыре собственные модели с базовыми вариантами.',
         'Определён протокол: сравнение маршрутизаторов и конфигураций SINGLE / STATIC / ADAPTIVE на 230–300 сценариях (анализ мощности).']
for k, c in enumerate(concl): set_text(by_id(s, 8 + 4 * k), c)
notes(s, 'Пять выводов. Последний обновить после эксперимента: подтверждена ли гипотеза.')

# ---------------- slide 12 template: thanks ----------------
s = S[11]
set_text(by_id(s, 10), 'Благодарим за внимание!')
set_text(by_id(s, 6), 'Готовы ответить на вопросы комиссии')

s13 = header_slide(7, 'Как будет выглядеть платформа (макет)')
picture(s13, D + 'mock_inbox.png', 0.3, 0.95, 5.8, 3.63)
textbox(s13, 0.3, 4.6, 5.8, 0.25, 'Рис. 3. Входящие: сообщение с двумя задачами разделено между агентами', size=9.5, italic=True, align=PP_ALIGN.CENTER)
picture(s13, D + 'mock_settings_agents.png', 6.35, 0.95, 3.3, 1.95)
textbox(s13, 6.3, 2.92, 3.4, 0.25, 'Рис. 4. Настройки: режим работы и модели', size=9.5, italic=True, align=PP_ALIGN.CENTER)
card(s13, 6.3, 3.25, 3.4, 1.3, 'Что видит владелец', ['• Ответ агента и статус доставки', '• «Запуски»: агент, режим, уверенность', '• «Нужен сотрудник» при низкой уверенности'], size=10)
textbox(s13, 0.3, 4.95, 9.4, 0.3, 'Макет на демонстрационных данных: ответы агентов сымитированы, обученные модели подключаются после эксперимента.', size=9, italic=True, color=GRAY)
notes(s13, 'Это макет: интерфейс настоящий, данные демонстрационные, ответы агентов сымитированы. Пример: «Сколько стоит полка из дуба? И где мой заказ 1047?» — Consultant отвечает про товар, Support про заказ, клиент получает один ответ. Справа — где задаётся режим и какие модели используются.')

# ---------------- remove blank template slide 7 and reorder ----------------
lst = prs.slides._sldIdLst; ids = list(lst)
blank = ids[6]
rId = blank.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
prs.part.drop_rel(rId); lst.remove(blank)
ids = list(lst)  # 0..10 template (without blank), 11 s7, 12 s8, 13 s10, 14 s11
ids = list(lst)
order = [0, 1, 2, 3, 4, 5, 11, 14, 15, 12, 6, 16, 13, 7, 8, 9, 10]
for e in ids: lst.remove(e)
for i in order: lst.append(ids[i])
prs.save(OUT)
import json
import sys as _sys; _sys.path.insert(0, '/home/user/work'); from speaker_notes import SPEAKER
for _i, _sl in enumerate(prs.slides, 1):
    if _i not in SPEAKER: continue
    _ns = _sl.notes_slide
    if _ns.notes_text_frame is None:
        from lxml import etree as _et
        _xml = ('<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                '<p:nvSpPr><p:cNvPr id="3" name="Notes Placeholder 2"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
                '<p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>'
                '<p:spPr><a:xfrm><a:off x="685800" y="4400550"/><a:ext cx="5486400" cy="3600450"/></a:xfrm></p:spPr>'
                '<p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody></p:sp>')
        _ns.shapes._spTree.append(_et.fromstring(_xml))
    _ns.notes_text_frame.text = SPEAKER[_i]
prs.save(OUT)
json.dump([NOTES.get(sl.slide_id, '') for sl in prs.slides], open(OUT + '.notes.json', 'w'), ensure_ascii=False)
print('saved', OUT, len(lst))
