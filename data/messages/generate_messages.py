"""Generate labelled customer and owner messages from the synthetic sneaker store.

Every record has: text, language (ru/kk/en/mix), sender role, routing label set, fine intents,
character-span entities and BIO tags (PRODUCT, QTY, ORDER_ID, CITY, DATE), reference tool calls
with real IDs from data/sneaker_dataset, and gold facts computed from the same data.

Usage (stdlib only, Python 3.11+):

    python data/messages/generate_messages.py                 # 10,000 records, seed 2026
    python data/messages/generate_messages.py -n 20000 --seed 7 --out /tmp/msgs

Needs the sneaker store CSVs (make demo-data, or run data/sneaker_dataset/generate_sneaker_dataset.py).
Output: <out>/train.jsonl, <out>/val.jsonl, data/messages/stats.json (with --stats).
The validation split is template-disjoint: a template is either train or val, never both.
"""

from __future__ import annotations

import argparse
import calendar
import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from templates import CUSTOMER, GREETINGS, JOINERS, OWNER  # noqa: E402

GENERATOR_VERSION = "messages-gen-1"
TZ = ZoneInfo("Asia/Almaty")
LANGS = ("ru", "kk", "en", "mix")
LANG_WEIGHTS = (0.38, 0.25, 0.15, 0.22)
ENTITY_TYPES = ("PRODUCT", "QTY", "ORDER_ID", "CITY", "DATE")
CLASSES = ("CONSULTANT", "SUPPORT", "HUMAN", "ANALYTICS", "SMM")
ROLE_CLASSES = {"customer": {"CONSULTANT", "SUPPORT", "HUMAN"}, "owner": {"ANALYTICS", "SMM"}}
CODE_TOOLS = {
    "find_product", "check_inventory", "find_customer", "get_order", "create_order",
    "update_order", "reserve_inventory", "get_delivery_status", "get_sales_report",
    "forecast_sales",
}
DESIGN_TOOLS = {"draft_post"}  # in Table 1.2 but not yet in tools/contracts.py

# intent -> (routing class, action, knowledge document)
INTENTS: dict[str, tuple[str | None, str, str | None]] = {
    "product_availability": ("CONSULTANT", "tool_calls", None),
    "product_price": ("CONSULTANT", "tool_calls", None),
    "place_order": ("CONSULTANT", "tool_calls", None),
    "size_advice": ("CONSULTANT", "answer_from_knowledge", "size_guide.txt"),
    "payment_question": ("CONSULTANT", "answer_from_knowledge", "payment.txt"),
    "order_status": ("SUPPORT", "tool_calls", None),
    "delivery_status": ("SUPPORT", "tool_calls", None),
    "delivery_info": ("SUPPORT", "answer_from_knowledge", "delivery.txt"),
    "return_request": ("HUMAN", "handoff", "return_exchange_policy.txt"),
    "exchange_request": ("HUMAN", "handoff", "return_exchange_policy.txt"),
    "complaint": ("HUMAN", "handoff", None),
    "change_order": ("HUMAN", "handoff", None),
    "talk_to_human": ("HUMAN", "handoff", None),
    "sales_report": ("ANALYTICS", "tool_calls", None),
    "sales_forecast": ("ANALYTICS", "tool_calls", None),
    "draft_post": ("SMM", "tool_calls", None),
    "out_of_scope": (None, "out_of_scope", None),
}
CUSTOMER_WEIGHTS = {
    "product_availability": 14, "product_price": 7, "place_order": 11, "size_advice": 5,
    "payment_question": 4, "order_status": 9, "delivery_status": 8, "delivery_info": 6,
    "return_request": 5, "exchange_request": 4, "complaint": 4, "change_order": 5,
    "talk_to_human": 3, "out_of_scope": 4,
}
OWNER_WEIGHTS = {"sales_report": 52, "sales_forecast": 25, "draft_post": 18, "out_of_scope": 5}
ROLE_WEIGHTS = {"customer": 0.74, "owner": 0.26}
TWO_TASK_SHARE = 0.15
VAL_TEMPLATE_SHARE = 0.15

TOKEN_RE = re.compile(r"\w+|[^\w\s]")
SLOT_RE = re.compile(r"\{([A-Z_]+)(?::(ru|kk|en))?\}")

# ---------------------------------------------------------------------------------------------
# surface forms
# ---------------------------------------------------------------------------------------------

BRAND_CYR = {
    "Nike": ["найк", "найки"], "Adidas": ["адидас"], "New Balance": ["нью бэланс", "нб"],
    "Asics": ["асикс"], "Puma": ["пума"], "Converse": ["конверс"], "Vans": ["ванс"],
    "Salomon": ["саломон"], "On": ["он"], "Hoka": ["хока"], "Reebok": ["рибок"],
}
# model -> (Latin short forms, Cyrillic forms in nominative plural)
MODEL_ALIASES: dict[str, tuple[list[str], list[str]]] = {
    "Air Force 1 '07": (["Air Force 1", "AF1"], ["форсы", "аирфорсы", "эйр форсы"]),
    "Air Max 90": (["Air Max 90", "AM90"], ["аирмаксы 90", "эйрмаксы 90"]),
    "Air Max 270": (["Air Max 270"], ["аирмаксы 270"]),
    "Dunk Low Retro": (["Dunk Low", "Dunk"], ["данки", "данк лоу"]),
    "Air Jordan 1 Low": (["Jordan 1 Low", "AJ1 Low"], ["джорданы", "джордан 1 лоу"]),
    "Pegasus 41": (["Pegasus 41"], ["пегасусы 41"]),
    "Samba OG": (["Samba OG", "Samba"], ["самбы", "самба", "адидас самба"]),
    "Gazelle": (["Gazelle"], ["газели", "газель"]),
    "Campus 00s": (["Campus 00s", "Campus"], ["кампусы", "кампус"]),
    "Superstar": (["Superstar"], ["суперстары"]),
    "Stan Smith": (["Stan Smith"], ["стэн смиты", "стен смит"]),
    "Handball Spezial": (["Spezial", "Handball Spezial"], ["спешиалы", "шпециали"]),
    "530": (["NB 530", "530"], ["нью бэланс 530", "нб 530"]),
    "574": (["NB 574", "574"], ["нью бэланс 574", "нб 574"]),
    "550": (["NB 550", "550"], ["нью бэланс 550"]),
    "9060": (["NB 9060", "9060"], ["нью бэланс 9060", "девяносто шестидесятые"]),
    "2002R": (["2002R"], ["нб 2002"]),
    "1906R": (["1906R"], ["нб 1906"]),
    "Gel-1130": (["Gel-1130", "Gel 1130"], ["асиксы 1130", "гель 1130"]),
    "Gel-Kayano 14": (["Kayano 14"], ["каяно 14", "асиксы каяно"]),
    "Gel-NYC": (["Gel-NYC"], ["асиксы нью йорк"]),
    "Palermo": (["Palermo"], ["палермо", "пума палермо"]),
    "Speedcat OG": (["Speedcat"], ["спидкэты", "спидкет"]),
    "Chuck 70 Hi": (["Chuck 70", "Chuck 70 Hi"], ["конверсы высокие", "чак 70"]),
    "Chuck Taylor All Star Low": (["Chuck Taylor", "All Star"], ["конверсы", "кеды конверс"]),
    "Old Skool": (["Old Skool"], ["олд скулы", "ванс олд скул"]),
    "Knu Skool": (["Knu Skool"], ["кну скулы"]),
    "XT-6": (["XT-6"], ["саломоны", "саломон хт6"]),
    "Cloud 5": (["Cloud 5", "On Cloud"], ["он клауд", "онклауды"]),
    "Clifton 9": (["Clifton 9"], ["хоки", "хока клифтон"]),
    "Club C 85": (["Club C", "Club C 85"], ["рибок клаб си", "клаб си"]),
}

COLORS = {
    "ru": {"White": "белый", "Black": "чёрный", "White/Black": "бело-чёрный", "Brown": "коричневый",
           "Navy": "тёмно-синий", "Grey": "серый", "Red/White": "красно-белый", "Green": "зелёный",
           "Beige": "бежевый", "Cream": "кремовый"},
    "kk": {"White": "ақ", "Black": "қара", "White/Black": "ақ-қара", "Brown": "қоңыр",
           "Navy": "қою көк", "Grey": "сұр", "Red/White": "қызыл-ақ", "Green": "жасыл",
           "Beige": "беж", "Cream": "кремді"},
    "en": {"White": "white", "Black": "black", "White/Black": "white/black", "Brown": "brown",
           "Navy": "navy", "Grey": "grey", "Red/White": "red/white", "Green": "green",
           "Beige": "beige", "Cream": "cream"},
}

# code, ru (nom, в+acc, в+prep), kk (nom, dative, locative), en
CITIES = [
    ("ALA", ("Алматы", "Алматы", "Алматы"), ("Алматы", "Алматыға", "Алматыда"), "Almaty"),
    ("AST", ("Астана", "Астану", "Астане"), ("Астана", "Астанаға", "Астанада"), "Astana"),
    ("SHY", ("Шымкент", "Шымкент", "Шымкенте"), ("Шымкент", "Шымкентке", "Шымкентте"), "Shymkent"),
    ("KRG", ("Караганда", "Караганду", "Караганде"), ("Қарағанды", "Қарағандыға", "Қарағандыда"), "Karaganda"),
    ("AKT", ("Актобе", "Актобе", "Актобе"), ("Ақтөбе", "Ақтөбеге", "Ақтөбеде"), "Aktobe"),
    ("OTHER", ("Павлодар", "Павлодар", "Павлодаре"), ("Павлодар", "Павлодарға", "Павлодарда"), "Pavlodar"),
    ("OTHER", ("Усть-Каменогорск", "Усть-Каменогорск", "Усть-Каменогорске"), ("Өскемен", "Өскеменге", "Өскеменде"), "Oskemen"),
    ("OTHER", ("Костанай", "Костанай", "Костанае"), ("Қостанай", "Қостанайға", "Қостанайда"), "Kostanay"),
    ("OTHER", ("Атырау", "Атырау", "Атырау"), ("Атырау", "Атырауға", "Атырауда"), "Atyrau"),
    ("OTHER", ("Тараз", "Тараз", "Таразе"), ("Тараз", "Таразға", "Таразда"), "Taraz"),
    ("OTHER", ("Кызылорда", "Кызылорду", "Кызылорде"), ("Қызылорда", "Қызылордаға", "Қызылордада"), "Kyzylorda"),
    ("OTHER", ("Семей", "Семей", "Семее"), ("Семей", "Семейге", "Семейде"), "Semey"),
    ("OTHER", ("Туркестан", "Туркестан", "Туркестане"), ("Түркістан", "Түркістанға", "Түркістанда"), "Turkistan"),
    ("OTHER", ("Уральск", "Уральск", "Уральске"), ("Орал", "Оралға", "Оралда"), "Oral"),
]
CITY_WEIGHTS = [30, 16, 8, 6, 5, 3, 3, 3, 3, 3, 2, 2, 2, 2]

MONTHS = {
    "ru_nom": ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август",
               "сентябрь", "октябрь", "ноябрь", "декабрь"],
    "ru_prep": ["январе", "феврале", "марте", "апреле", "мае", "июне", "июле", "августе",
                "сентябре", "октябре", "ноябре", "декабре"],
    "ru_gen": ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
               "сентября", "октября", "ноября", "декабря"],
    "kk": ["қаңтар", "ақпан", "наурыз", "сәуір", "мамыр", "маусым", "шілде", "тамыз",
           "қыркүйек", "қазан", "қараша", "желтоқсан"],
    "en": list(calendar.month_name)[1:],
}
WEEKDAYS = {  # Monday = 0; ru accusative after "на", kk dative, en
    "ru": ["понедельник", "вторник", "среду", "четверг", "пятницу", "субботу", "воскресенье"],
    "kk": ["дүйсенбіге", "сейсенбіге", "сәрсенбіге", "бейсенбіге", "жұмаға", "сенбіге", "жексенбіге"],
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
}
RU_QTY = {1: ["одну пару", "1 пару", "1 шт"], 2: ["две пары", "2 пары", "2 шт"], 3: ["три пары", "3 пары", "3 шт"]}
KK_QTY = {1: ["бір жұп", "1 жұп"], 2: ["екі жұп", "2 жұп", "2 дана"], 3: ["үш жұп", "3 жұп"]}
EN_QTY = {1: ["one pair", "1 pair"], 2: ["two pairs", "2 pairs"], 3: ["three pairs", "3 pairs"]}
KK_PLAIN = str.maketrans({"ә": "а", "і": "и", "ң": "н", "ғ": "г", "ү": "у", "ұ": "у", "қ": "к",
                          "ө": "о", "һ": "х", "Ә": "А", "І": "И", "Ң": "Н", "Ғ": "Г", "Ү": "У",
                          "Ұ": "У", "Қ": "К", "Ө": "О", "Һ": "Х"})
KEYB_ROWS = ["йцукенгшщзхъ", "фывапролджэ", "ячсмитьбю", "qwertyuiop", "asdfghjkl", "zxcvbnm"]
NEIGHBOURS = {c: row[max(0, i - 1)] + row[min(len(row) - 1, i + 1)]
              for row in KEYB_ROWS for i, c in enumerate(row)}

# ---------------------------------------------------------------------------------------------
# store data
# ---------------------------------------------------------------------------------------------


@dataclass
class Store:
    business_id: str
    models: dict[str, dict[str, Any]]            # model_id -> brand, model, skus[...]
    orders: list[dict[str, Any]]                 # with number, items
    orders_by_number: dict[int, dict[str, Any]]
    orders_by_customer: dict[str, list[dict[str, Any]]]
    customers: list[str]
    channels: dict[str, str]
    daily_units: dict[date, int]
    daily_value: dict[date, float]
    model_daily_units: dict[tuple[str, date], int]
    model_daily_value: dict[tuple[str, date], float]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_store(data_dir: Path) -> Store:
    if not (data_dir / "products.csv").exists():
        raise SystemExit(f"{data_dir}/products.csv missing: run `make demo-data` or "
                         "data/sneaker_dataset/generate_sneaker_dataset.py first")
    products = {r["id"]: r for r in read_csv(data_dir / "products.csv")}
    inventory = {r["product_id"]: int(r["available_qty"]) for r in read_csv(data_dir / "inventory.csv")}
    models: dict[str, dict[str, Any]] = {}
    sku_model: dict[str, str] = {}
    for a in read_csv(data_dir / "product_attributes.csv"):
        m = models.setdefault(a["model_id"], {"brand": a["brand"], "model": a["model"], "skus": []})
        p = products[a["product_id"]]
        m["skus"].append({"id": a["product_id"], "color": a["colorway"], "size": int(a["size_eu"]),
                          "version": int(p["version"]), "price": float(p["unit_price"]),
                          "available": inventory.get(a["product_id"], 0)})
        sku_model[a["product_id"]] = a["model_id"]
    business_id = next(iter(products.values()))["business_id"]

    orders: dict[str, dict[str, Any]] = {}
    for r in read_csv(data_dir / "orders.csv"):
        ref = r["delivery_reference"]
        orders[r["id"]] = {"id": r["id"], "customer_id": r["customer_id"], "status": r["status"],
                           "delivery_reference": ref, "number": int(ref.rsplit("-", 1)[1]),
                           "city_code": ref.split("-")[1], "created_at": r["created_at"],
                           "items": []}
    daily_units: dict[date, int] = defaultdict(int)
    daily_value: dict[date, float] = defaultdict(float)
    mdu: dict[tuple[str, date], int] = defaultdict(int)
    mdv: dict[tuple[str, date], float] = defaultdict(float)
    for it in read_csv(data_dir / "order_items.csv"):
        o = orders[it["order_id"]]
        qty = int(float(it["quantity"]))
        o["items"].append({"product_id": it["product_id"], "quantity": qty})
        if o["status"] != "CONFIRMED":
            continue
        day = datetime.fromisoformat(o["created_at"].replace("Z", "+00:00")).astimezone(TZ).date()
        value = qty * float(it["unit_price"])
        model_id = sku_model[it["product_id"]]
        daily_units[day] += qty
        daily_value[day] += value
        mdu[(model_id, day)] += qty
        mdv[(model_id, day)] += value
    channels = {r["customer_id"]: r["channel"] for r in read_csv(data_dir / "customer_identities.csv")}
    order_list = sorted(orders.values(), key=lambda o: o["number"])
    by_customer: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for o in order_list:
        by_customer[o["customer_id"]].append(o)
    return Store(business_id, models, order_list, {o["number"]: o for o in order_list},
                 dict(by_customer), sorted(channels), channels, daily_units, daily_value, mdu, mdv)


# ---------------------------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------------------------

Piece = tuple[str, str | None]  # (text, entity type)


def iso(d: date) -> str:
    return datetime(d.year, d.month, d.day, tzinfo=TZ).isoformat()


@dataclass
class Ctx:
    """Values chosen for one single-task utterance."""

    rng: random.Random
    store: Store
    lang: str
    intent: str
    ref: date
    model_id: str | None = None
    sku: dict[str, Any] | None = None
    qty: int | None = None
    order: dict[str, Any] | None = None
    city: tuple[Any, ...] | None = None
    period: tuple[date, date] | None = None      # [from, to)
    horizon: int | None = None
    ddate: date | None = None
    bare_order: bool = False  # template already says "номер"/"number": no "№"/"#" prefix
    used: set[str] = field(default_factory=set)

    def slot_lang(self, forced: str | None) -> str:
        if forced:
            return forced
        if self.lang == "mix":
            return self.rng.choice(("ru", "kk"))
        return self.lang


def product_forms(store: Store, model_id: str, lang: str, latin_only: bool) -> list[str]:
    m = store.models[model_id]
    short, cyr = MODEL_ALIASES.get(m["model"], ([m["model"]], []))
    forms = [f"{m['brand']} {m['model']}", *short]
    if not latin_only and lang != "en":
        forms += cyr + [f"{b} {short[0]}" for b in BRAND_CYR.get(m["brand"], [])[:1]]
    return forms


def pick_period(rng: random.Random, ref: date, lang: str) -> tuple[list[Piece], tuple[date, date], str]:
    """A past period: pieces, [from, to), default granularity."""
    kind = rng.choice(["yesterday", "last_week", "last_month", "month", "range", "last_n", "year"])
    mon_of = ref.replace(day=1)
    if kind == "yesterday":
        span = (ref - timedelta(days=1), ref)
        text = {"ru": ("", "вчера"), "kk": ("", "кеше"), "en": ("", "yesterday")}[lang]
    elif kind == "last_week":
        start = ref - timedelta(days=ref.weekday() + 7)
        span = (start, start + timedelta(days=7))
        text = {"ru": ("за ", "прошлую неделю"), "kk": ("", "өткен аптада"), "en": ("", "last week")}[lang]
    elif kind == "last_month":
        prev = (mon_of - timedelta(days=1)).replace(day=1)
        span = (prev, mon_of)
        text = {"ru": ("за ", "прошлый месяц"), "kk": ("", "өткен айда"), "en": ("", "last month")}[lang]
    elif kind == "month":
        m = rng.randint(1, max(1, ref.month - 1)) if ref.month > 1 else 12
        y = ref.year if ref.month > 1 else ref.year - 1
        start = date(y, m, 1)
        span = (start, (start + timedelta(days=32)).replace(day=1))
        text = {"ru": ("в ", MONTHS["ru_prep"][m - 1]), "kk": ("", f"{MONTHS['kk'][m - 1]} айында"),
                "en": ("in ", MONTHS["en"][m - 1])}[lang]
    elif kind == "range":
        prev = (mon_of - timedelta(days=1)).replace(day=1)
        d1 = rng.randint(1, 14)
        d2 = rng.randint(d1 + 3, 28)
        span = (prev.replace(day=d1), prev.replace(day=d2) + timedelta(days=1))
        mi = prev.month - 1
        text = {"ru": ("", f"с {d1} по {d2} {MONTHS['ru_gen'][mi]}"),
                "kk": ("", f"{d1}-{d2} {MONTHS['kk'][mi]}"),
                "en": ("", f"from {MONTHS['en'][mi]} {d1} to {d2}")}[lang]
        if lang == "kk":
            return [(text[1], "DATE"), (" аралығында", None)], span, ""
    elif kind == "last_n":
        n = rng.choice([7, 14, 30])
        span = (ref - timedelta(days=n), ref)
        text = {"ru": ("за ", f"последние {n} дней"), "kk": ("", f"соңғы {n} күнде"),
                "en": ("over ", f"the last {n} days")}[lang]
    else:
        y = ref.year - 1
        span = (date(y, 1, 1), date(y + 1, 1, 1))
        text = {"ru": ("за ", f"{y} год"), "kk": ("", f"{y} жылы"), "en": ("in ", str(y))}[lang]
    pieces: list[Piece] = []
    if text[0]:
        pieces.append((text[0], None))
    pieces.append((text[1], "DATE"))
    return pieces, span, ""


def default_granularity(span: tuple[date, date]) -> str:
    days = (span[1] - span[0]).days
    return "DAY" if days <= 14 else "WEEK" if days <= 92 else "MONTH"


def pick_horizon(rng: random.Random, lang: str) -> tuple[list[Piece], int]:
    n = rng.choice([1, 5, 7, 7, 10, 14])
    forms = {
        1: {"ru": ("на ", "завтра"), "kk": ("", "ертеңге"), "en": ("for ", "tomorrow")},
        5: {"ru": ("на ", "ближайшие 5 дней"), "kk": ("", "алдағы 5 күнге"), "en": ("over ", "the next 5 days")},
        7: {"ru": ("на ", "следующую неделю"), "kk": ("", "келесі аптаға"), "en": ("", "next week")},
        10: {"ru": ("на ", "10 дней вперёд"), "kk": ("", "алдағы 10 күнге"), "en": ("over ", "the next 10 days")},
        14: {"ru": ("на ", "две недели"), "kk": ("", "екі аптаға"), "en": ("over ", "the next two weeks")},
    }[n][lang]
    pieces: list[Piece] = [(forms[0], None)] if forms[0] else []
    return pieces + [(forms[1], "DATE")], n


def pick_ddate(rng: random.Random, ref: date, lang: str) -> tuple[list[Piece], date]:
    kind = rng.choice(["tomorrow", "after", "weekday", "date"])
    if kind == "tomorrow":
        d = ref + timedelta(days=1)
        t = {"ru": "завтра", "kk": "ертеңге", "en": "tomorrow"}[lang]
    elif kind == "after":
        d = ref + timedelta(days=2)
        t = {"ru": "послезавтра", "kk": "бүрсігүнге", "en": "the day after tomorrow"}[lang]
    elif kind == "weekday":
        wd = rng.randint(0, 6)
        d = ref + timedelta(days=(wd - ref.weekday() - 1) % 7 + 1)
        t = WEEKDAYS[lang][wd]
    else:
        d = ref + timedelta(days=rng.randint(3, 20))
        mi = d.month - 1
        kk_month = MONTHS["kk"][mi]
        kk_suffix = "ге" if any(v in kk_month for v in "еіүөә") else "ға"
        t = {"ru": f"{d.day} {MONTHS['ru_gen'][mi]}", "kk": f"{d.day} {kk_month}{kk_suffix}",
             "en": f"{MONTHS['en'][mi]} {d.day}"}[lang]
    return [(t, "DATE")], d


def render_slot(ctx: Ctx, slot: str, forced: str | None) -> list[Piece]:
    rng, lang = ctx.rng, ctx.slot_lang(forced)
    ctx.used.add(slot)
    if slot in ("PRODUCT", "PRODUCT_LAT"):
        forms = product_forms(ctx.store, ctx.model_id, lang, slot == "PRODUCT_LAT")  # type: ignore[arg-type]
        return [(rng.choice(forms), "PRODUCT")]
    if slot == "SIZE":
        return [(str(ctx.sku["size"]), None)]  # type: ignore[index]
    if slot == "COLOR":
        return [(COLORS[lang][ctx.sku["color"]], None)]  # type: ignore[index]
    if slot == "FOOT":
        foot = rng.choice([22.5, 23.5, 24, 25, 25.5, 26, 26.5, 27, 27.5, 28, 29])
        s = f"{foot:g}"
        return [(s.replace(".", ",") if lang == "ru" else s, None)]
    if slot == "QTY":
        table = {"ru": RU_QTY, "kk": KK_QTY, "en": EN_QTY}[lang]
        return [(rng.choice(table[ctx.qty]), "QTY")]  # type: ignore[index]
    if slot == "ORDER":
        o = ctx.order
        r = rng.random()
        if r < 0.12 and ctx.intent == "delivery_status":
            return [(o["delivery_reference"], "ORDER_ID")]  # type: ignore[index]
        prefix = "" if ctx.bare_order else rng.choice(["", "", "", "№", "#"])
        pieces: list[Piece] = [(prefix, None)] if prefix else []
        return pieces + [(str(o["number"]), "ORDER_ID")]  # type: ignore[index]
    if slot.startswith("CITY"):
        _, ru, kk, en = ctx.city  # type: ignore[misc]
        idx = {"CITY": 0, "CITY_TO": 1, "CITY_IN": 2}[slot]
        if lang == "ru":
            return ([("в ", None)] if idx else []) + [(ru[idx], "CITY")]
        if lang == "kk":
            return [(kk[idx], "CITY")]
        return ([({1: "to ", 2: "in "}[idx], None)] if idx else []) + [(en, "CITY")]
    if slot == "DATE":
        pieces, span, _ = pick_period(rng, ctx.ref, lang)
        ctx.period = span
        return pieces
    if slot == "HORIZON":
        pieces, ctx.horizon = pick_horizon(rng, lang)
        return pieces
    if slot == "DDATE":
        pieces, ctx.ddate = pick_ddate(rng, ctx.ref, lang)
        return pieces
    raise KeyError(slot)


def render_template(ctx: Ctx, template: str) -> list[Piece]:
    pieces: list[Piece] = []
    pos = 0
    for m in SLOT_RE.finditer(template):
        if m.start() > pos:
            pieces.append((template[pos:m.start()], None))
        ctx.bare_order = template[:m.start()].rstrip().lower().endswith(("номер", "нөмірі", "number"))
        pieces.extend(render_slot(ctx, m.group(1), m.group(2)))
        pos = m.end()
    if pos < len(template):
        pieces.append((template[pos:], None))
    return pieces


# ---------------------------------------------------------------------------------------------
# noise
# ---------------------------------------------------------------------------------------------


def typo(rng: random.Random, word: str) -> str:
    if len(word) < 4 or not word.isalpha():
        return word
    i = rng.randint(1, len(word) - 2)
    op = rng.choice(["swap", "drop", "double", "near"])
    if op == "swap":
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]
    if op == "drop":
        return word[:i] + word[i + 1:]
    if op == "double":
        return word[:i] + word[i] + word[i:]
    near = NEIGHBOURS.get(word[i].lower())
    return word[:i] + rng.choice(near) + word[i + 1:] if near else word


def add_noise(rng: random.Random, pieces: list[Piece], lang: str, noise: list[str]) -> list[Piece]:
    out: list[Piece] = []
    do_typos = rng.random() < 0.30
    plain_kk = lang in ("kk", "mix") and rng.random() < 0.35
    lower = rng.random() < 0.35
    for text, etype in pieces:
        if do_typos and etype in (None, "PRODUCT", "CITY"):
            p = 0.08 if etype is None else 0.04
            text = re.sub(r"\w+", lambda m: typo(rng, m.group()) if rng.random() < p else m.group(), text)
        if plain_kk:
            text = text.translate(KK_PLAIN)
        if lower:
            text = text.lower()
        out.append((text, etype))
    if do_typos:
        noise.append("typos")
    if plain_kk:
        noise.append("kk_without_special_letters")
    if lower:
        noise.append("lowercase")
    if rng.random() < 0.35 and out and out[-1][1] is None and out[-1][0][-1:] in "?.!":
        out[-1] = (out[-1][0][:-1], None)
        noise.append("no_final_punctuation")
    return out


# ---------------------------------------------------------------------------------------------
# labels
# ---------------------------------------------------------------------------------------------


def tool_calls_for(ctx: Ctx, meta: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, Any], str | None]:
    """Reference tool calls, gold facts, and a contract note."""
    store, intent = ctx.store, ctx.intent
    named = bool(ctx.used & {"PRODUCT", "PRODUCT_LAT"})
    model = store.models[ctx.model_id] if ctx.model_id and named else None
    query = f"{model['brand']} {model['model']}" if model else None
    calls: list[dict[str, Any]] = []
    gold: dict[str, Any] = {}
    note = None
    if intent in ("product_availability", "product_price", "place_order") and model is None:
        raise ValueError(f"template for {intent} must name a product")
    if intent == "product_availability":
        if "SIZE" in ctx.used:
            skus = [s for s in model["skus"] if s["size"] == ctx.sku["size"]]
            if "COLOR" in ctx.used:
                skus = [s for s in skus if s["color"] == ctx.sku["color"]]
        else:
            skus = model["skus"]
        calls = [{"name": "find_product", "arguments": {"query": query}},
                 {"name": "check_inventory", "arguments": {"product_ids": [s["id"] for s in skus]}}]
        total = sum(s["available"] for s in skus)
        gold = {"product_model": query, "available_qty": total, "in_stock": total > 0}
    elif intent == "product_price":
        calls = [{"name": "find_product", "arguments": {"query": query}}]
        prices = sorted({s["price"] for s in model["skus"]})
        gold = {"product_model": query, "price_kzt": prices}
    elif intent == "place_order":
        sku = ctx.sku
        calls = [
            {"name": "find_product", "arguments": {"query": query}},
            {"name": "check_inventory", "arguments": {"product_ids": [sku["id"]]}},
            {"name": "create_order", "arguments": {
                "customer_id": ctx.order["customer_id"] if ctx.order else None,
                "items": [{"product_id": sku["id"], "quantity": str(ctx.qty),
                           "quoted_product_version": sku["version"]}]}},
        ]
        gold = {"product_model": query, "sku_id": sku["id"], "available_qty": sku["available"],
                "can_fulfil": sku["available"] >= ctx.qty, "quantity": ctx.qty}
        if ctx.city:
            gold["city"] = ctx.city[3]
    elif intent in ("order_status", "delivery_status"):
        name = "get_order" if intent == "order_status" else "get_delivery_status"
        calls = [{"name": name, "arguments": {"order_id": ctx.order["id"]}}]
        gold = {"order_number": ctx.order["number"], "status": ctx.order["status"],
                "delivery_reference": ctx.order["delivery_reference"]}
    elif intent == "sales_report":
        start, end = ctx.period
        gran = meta.get("granularity") or default_granularity(ctx.period)
        target = "CONFIRMED_ORDER_UNITS" if meta["target"] == "UNITS" else "CONFIRMED_ORDER_VALUE"
        if model:
            calls.append({"name": "find_product", "arguments": {"query": query}})
            note = "get_sales_report filters by one product_id (SKU); model-level filter is missing"
        calls.append({"name": "get_sales_report", "arguments": {
            "from_at": iso(start), "to_at": iso(end), "granularity": gran,
            "target_definition": target, "product_id": None}})
        days = [start + timedelta(days=i) for i in range((end - start).days)]
        if model:
            units = sum(store.model_daily_units.get((ctx.model_id, d), 0) for d in days)
            value = sum(store.model_daily_value.get((ctx.model_id, d), 0.0) for d in days)
            gold["product_model"] = query
        else:
            units = sum(store.daily_units.get(d, 0) for d in days)
            value = sum(store.daily_value.get(d, 0.0) for d in days)
        gold.update({"units": units, "value_kzt": round(value, 2)})
    elif intent == "sales_forecast":
        target = "CONFIRMED_ORDER_UNITS" if meta["target"] == "UNITS" else "CONFIRMED_ORDER_VALUE"
        if model:
            calls.append({"name": "find_product", "arguments": {"query": query}})
            note = "forecast_sales filters by one product_id (SKU); model-level filter is missing"
            gold["product_model"] = query
        calls.append({"name": "forecast_sales", "arguments": {
            "as_of": iso(ctx.ref), "horizon": ctx.horizon, "granularity": "DAY",
            "target_definition": target, "product_id": None}})
    elif intent == "draft_post":
        if model:
            calls.append({"name": "find_product", "arguments": {"query": query}})
        calls.append({"name": "draft_post", "arguments": {
            "topic": meta["topic"], "product_query": query, "channel": meta.get("channel")}})
    elif intent in ("change_order", "return_request", "exchange_request", "complaint"):
        if ctx.order and "ORDER" in ctx.used:
            gold["order_number"] = ctx.order["number"]
        if ctx.ddate:
            gold["requested_date"] = ctx.ddate.isoformat()
    return calls, gold, note


def tokenize(text: str, entities: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Word/punctuation tokens and BIO tags; a token inside a span is B- at the span start, else I-."""
    tokens, tags = [], []
    for m in TOKEN_RE.finditer(text):
        tag = "O"
        for e in entities:
            if e["start"] <= m.start() < e["end"]:
                tag = ("B-" if m.start() == e["start"] else "I-") + e["type"]
                break
        tokens.append(m.group())
        tags.append(tag)
    return tokens, tags


def assemble(pieces: list[Piece]) -> tuple[str, list[dict[str, Any]]]:
    text, entities = "", []
    for chunk, etype in pieces:
        if etype and chunk:
            entities.append({"type": etype, "start": len(text), "end": len(text) + len(chunk),
                             "text": chunk})
        text += chunk
    # trim; entities never sit in leading/trailing whitespace
    stripped = text.lstrip()
    shift = len(text) - len(stripped)
    for e in entities:
        e["start"] -= shift
        e["end"] -= shift
    return stripped.rstrip(), entities


# ---------------------------------------------------------------------------------------------
# generation
# ---------------------------------------------------------------------------------------------


@dataclass
class Part:
    intent: str
    role: str
    lang: str
    template_id: str
    pieces: list[Piece]
    calls: list[dict[str, Any]]
    gold: dict[str, Any]
    note: str | None
    customer_id: str | None


def templates_for(role: str, intent: str, lang: str) -> list[tuple[str, dict[str, str]]]:
    if role == "customer":
        return [(t, {}) for t in CUSTOMER[intent][lang]]
    return OWNER[intent][lang]


def make_part(rng: random.Random, store: Store, role: str, intent: str, lang: str,
              template_filter: set[str] | None, ref: date, customer_id: str | None) -> Part:
    choices = [(i, t) for i, t in enumerate(templates_for(role, intent, lang))
               if template_filter is None or f"{role}.{intent}.{lang}.{i}" in template_filter]
    idx, (template, meta) = rng.choice(choices)
    ctx = Ctx(rng, store, lang, intent, ref)
    ctx.model_id = rng.choice(sorted(store.models))
    model = store.models[ctx.model_id]
    if intent == "place_order":
        in_stock = [s for s in model["skus"] if s["available"] > 0]
        ctx.sku = rng.choice(in_stock if in_stock and rng.random() < 0.85 else model["skus"])
    else:
        ctx.sku = rng.choice(model["skus"])
    ctx.qty = rng.choices([1, 2, 3], weights=[70, 24, 6])[0]
    ctx.city = rng.choices(CITIES, weights=CITY_WEIGHTS)[0]
    if role == "customer":
        if customer_id is None:
            ctx.order = rng.choice(store.orders)
            customer_id = ctx.order["customer_id"]
        else:  # second task of the same sender: one of their orders if any, else any
            own = store.orders_by_customer.get(customer_id, [])
            ctx.order = rng.choice(own) if own else rng.choice(store.orders)
    pieces = render_template(ctx, template)
    calls, gold, note = tool_calls_for(ctx, meta)
    if intent == "place_order":
        calls[-1]["arguments"]["customer_id"] = customer_id
    return Part(intent, role, lang, f"{role}.{intent}.{lang}.{idx}", pieces, calls, gold, note,
                customer_id)


def split_templates(rng: random.Random) -> set[str]:
    """Template ids held out for validation; each (role, intent, lang) cell keeps >= 2 in train."""
    val: set[str] = set()
    for role, table in (("customer", CUSTOMER), ("owner", OWNER)):
        for intent, by_lang in table.items():
            for lang, items in by_lang.items():
                ids = [f"{role}.{intent}.{lang}.{i}" for i in range(len(items))]
                k = int(len(ids) * VAL_TEMPLATE_SHARE + rng.random())
                k = min(k, max(0, len(ids) - 2))
                val.update(rng.sample(ids, k))
    return val


def first_lower(pieces: list[Piece]) -> list[Piece]:
    if pieces and pieces[0][1] is None and pieces[0][0][:1].isupper() and pieces[0][0][1:2].islower():
        return [(pieces[0][0][0].lower() + pieces[0][0][1:], None), *pieces[1:]]
    return pieces


def build_record(rng: random.Random, store: Store, split: str, val_templates: set[str],
                 all_templates: set[str], two_task: bool) -> dict[str, Any]:
    role = rng.choices(list(ROLE_WEIGHTS), weights=list(ROLE_WEIGHTS.values()))[0]
    lang = rng.choices(LANGS, weights=LANG_WEIGHTS)[0]
    weights = CUSTOMER_WEIGHTS if role == "customer" else OWNER_WEIGHTS
    pool = val_templates if split == "val" else all_templates - val_templates
    # "now" of a message: any day with a month of history before it, up to the end of the data
    ref = date(2025, 2, 1) + timedelta(days=rng.randrange((date(2026, 12, 20) - date(2025, 2, 1)).days))
    channel = "TELEGRAM" if role == "owner" else None

    def pick_intent(part_lang: str, exclude_class: str | None) -> str | None:
        items = [(i, w) for i, w in weights.items()
                 if any(t.startswith(f"{role}.{i}.{part_lang}.") for t in pool)
                 and (exclude_class is None or (INTENTS[i][0] not in (exclude_class, None)))]
        if not items:
            return None
        return rng.choices([i for i, _ in items], weights=[w for _, w in items])[0]

    first_intent = pick_intent(lang, None)
    assert first_intent is not None
    parts = [make_part(rng, store, role, first_intent, lang, pool, ref, None)]
    if two_task and first_intent != "out_of_scope":
        # a mixed message may switch language between the two tasks
        lang2 = rng.choice(("ru", "kk", "mix")) if lang == "mix" else lang
        second_intent = pick_intent(lang2, INTENTS[first_intent][0])
        if second_intent is not None:
            parts.append(make_part(rng, store, role, second_intent, lang2, pool, ref,
                                   parts[0].customer_id))
    pieces: list[Piece] = []
    noise: list[str] = []
    if rng.random() < 0.18:
        greet = rng.choice(GREETINGS[lang])
        head = parts[0].pieces[0][0].lower() if parts[0].pieces[0][1] is None else ""
        if not head.startswith(("здравств", "сәлем", "привет", "hi", "hello", "салам")):
            pieces.append((greet, None))
            noise.append("greeting")
            parts[0].pieces = first_lower(parts[0].pieces) if greet.endswith(", ") else parts[0].pieces
    for i, part in enumerate(parts):
        if i:
            joiner = rng.choice(JOINERS[lang])
            pieces.append((joiner, None))
            if joiner != "\n":
                part.pieces = first_lower(part.pieces)
            if pieces[-2][0].endswith(("?", ".", "!")) and joiner.startswith("."):
                pieces[-1] = (joiner[1:].lstrip() and " " + joiner[1:].lstrip(), None)
        pieces.extend(part.pieces)
    if rng.random() < 0.08:
        pieces.append((rng.choice([" 🙏", ")", " спасибо", " рахмет", " pls"]), None))
        noise.append("tail")
    pieces = add_noise(rng, pieces, lang, noise)
    text, entities = assemble(pieces)
    tokens, tags = tokenize(text, entities)

    intents = [p.intent for p in parts]
    routing = sorted({INTENTS[i][0] for i in intents if INTENTS[i][0]}, key=CLASSES.index)
    langs = {p.lang for p in parts}
    language = "mix" if lang == "mix" or len(langs) > 1 else lang
    customer_id = parts[0].customer_id
    if role == "customer":
        channel = store.channels.get(customer_id or "", "WHATSAPP")
    gold = {p.intent: p.gold for p in parts if p.gold}
    notes = sorted({p.note for p in parts if p.note})
    return {
        "text": text,
        "language": language,
        "sender_role": role,
        "channel": channel,
        "routing": routing,
        "intents": intents,
        "actions": [INTENTS[i][1] for i in intents],
        "two_task": len(parts) > 1,
        "entities": entities,
        "tokens": tokens,
        "ner_tags": tags,
        "tool_calls": [c for p in parts for c in p.calls],
        "knowledge_docs": sorted({INTENTS[i][2] for i in intents if INTENTS[i][2]}),
        "context": {"business_id": store.business_id, "reference_time": iso(ref),
                    "customer_id": customer_id if role == "customer" else None},
        "gold": gold,
        "contract_notes": notes,
        "template_ids": [p.template_id for p in parts],
        "noise": noise,
        "source": GENERATOR_VERSION,
        "machine_translated": False,
        "needs_review": language in ("kk", "mix"),
        "split": split,
    }


def all_template_ids() -> set[str]:
    ids = set()
    for role, table in (("customer", CUSTOMER), ("owner", OWNER)):
        for intent, by_lang in table.items():
            for lang, items in by_lang.items():
                ids.update(f"{role}.{intent}.{lang}.{i}" for i in range(len(items)))
    return ids


def generate(store: Store, n: int, seed: int, val_share: float = 0.12) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    val_templates = split_templates(random.Random(seed + 1))
    all_ids = all_template_ids()
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    n_val = round(n * val_share)
    attempts = 0
    while len(records) < n:
        attempts += 1
        if attempts > n * 20:
            raise RuntimeError("too many duplicate draws; add templates or lower n")
        split = "val" if len(records) < n_val else "train"
        rec = build_record(rng, store, split, val_templates, all_ids, rng.random() < TWO_TASK_SHARE)
        key = re.sub(r"\W+", " ", rec["text"].lower()).strip()
        if key in seen:
            continue
        seen.add(key)
        records.append(rec)
    rng.shuffle(records)
    for i, rec in enumerate(sorted(records, key=lambda r: r["split"] != "train")):
        rec["id"] = f"msg-{seed}-{i:06d}"
    records.sort(key=lambda r: r["id"])
    return [{"id": r.pop("id"), **r} for r in records]


def stats(records: list[dict[str, Any]], seed: int) -> dict[str, Any]:
    def count(key_fn) -> dict[str, int]:
        c: Counter[str] = Counter()
        for r in records:
            for k in key_fn(r):
                c[k] += 1
        return dict(sorted(c.items(), key=lambda kv: (-kv[1], kv[0])))

    by_split = Counter(r["split"] for r in records)
    return {
        "generator": GENERATOR_VERSION,
        "seed": seed,
        "records": len(records),
        "by_split": dict(sorted(by_split.items())),
        "by_language": count(lambda r: [r["language"]]),
        "by_language_split": count(lambda r: [f"{r['split']}/{r['language']}"]),
        "by_sender_role": count(lambda r: [r["sender_role"]]),
        "by_routing_class": count(lambda r: r["routing"] or ["(none: out of scope)"]),
        "by_routing_set": count(lambda r: ["+".join(r["routing"]) or "(none)"]),
        "by_intent": count(lambda r: r["intents"]),
        "by_language_class": count(lambda r: [f"{r['language']}/{c}" for c in r["routing"] or ["(none)"]]),
        "two_task": sum(r["two_task"] for r in records),
        "entities": count(lambda r: [e["type"] for e in r["entities"]]),
        "records_with_entities": sum(bool(r["entities"]) for r in records),
        "tool_calls": count(lambda r: [c["name"] for c in r["tool_calls"]]),
        "noise": count(lambda r: r["noise"] or ["(clean)"]),
        "needs_review": sum(r["needs_review"] for r in records),
        "machine_translated": sum(r["machine_translated"] for r in records),
        "templates_used": len({t for r in records for t in r["template_ids"]}),
        "templates_val_only": len({t for r in records if r["split"] == "val" for t in r["template_ids"]}),
        "mean_tokens": round(sum(len(r["tokens"]) for r in records) / max(1, len(records)), 2),
        "records_with_contract_notes": sum(bool(r["contract_notes"]) for r in records),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("-n", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--data-dir", type=Path, default=HERE.parent / "sneaker_dataset")
    parser.add_argument("--out", type=Path, default=HERE / "generated")
    parser.add_argument("--stats", type=Path, default=HERE / "stats.json")
    parser.add_argument("--sample", type=Path, default=HERE / "sample.jsonl",
                        help="small stratified sample for review (committed)")
    args = parser.parse_args()

    store = load_store(args.data_dir)
    records = generate(store, args.n, args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    for split in ("train", "val"):
        with (args.out / f"{split}.jsonl").open("w", encoding="utf-8") as fh:
            for r in records:
                if r["split"] == split:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    st = stats(records, args.seed)
    digest = hashlib.sha256()
    for r in records:
        digest.update(json.dumps(r, ensure_ascii=False, sort_keys=True).encode())
    st["sha256"] = digest.hexdigest()
    args.stats.write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    sample: list[dict[str, Any]] = []
    seen_cells: set[tuple[str, str, bool]] = set()
    for r in records:
        cell = (r["language"], r["intents"][0], r["two_task"])
        if cell not in seen_cells:
            seen_cells.add(cell)
            sample.append(r)
    with args.sample.open("w", encoding="utf-8") as fh:
        for r in sample:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(records)} records -> {args.out} (train {st['by_split'].get('train', 0)}, "
          f"val {st['by_split'].get('val', 0)}); stats -> {args.stats}; sample {len(sample)}")
    print("by language:", st["by_language"])
    print("by routing class:", st["by_routing_class"])


if __name__ == "__main__":
    main()
