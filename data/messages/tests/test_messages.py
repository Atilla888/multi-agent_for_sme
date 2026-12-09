"""Schema and consistency tests for the generated message dataset.

    uv run --no-project --with pytest --with jsonschema pytest data/messages/tests -q

Generates the default dataset (10,000 records, seed 2026) in a temp dir from the sneaker store
CSVs and checks every record; also checks that it matches the committed stats.json hash.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from uuid import UUID

import pytest

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import generate_messages as gm  # noqa: E402
import near_duplicates as nd  # noqa: E402

DATA_DIR = HERE.parent / "sneaker_dataset"
pytestmark = pytest.mark.skipif(
    not (DATA_DIR / "products.csv").exists(),
    reason="sneaker store CSVs missing: run make demo-data or generate_sneaker_dataset.py",
)

REQUIRED_ARGS = {
    "find_product": {"query"},
    "check_inventory": {"product_ids"},
    "get_order": {"order_id"},
    "get_delivery_status": {"order_id"},
    "create_order": {"customer_id", "items"},
    "get_sales_report": {"from_at", "to_at", "granularity", "target_definition", "product_id"},
    "forecast_sales": {"as_of", "horizon", "granularity", "target_definition", "product_id"},
    "draft_post": {"topic", "product_query", "channel"},
}


@pytest.fixture(scope="session")
def store() -> gm.Store:
    return gm.load_store(DATA_DIR)


@pytest.fixture(scope="session")
def records(store: gm.Store) -> list[dict]:
    return gm.generate(store, 10_000, 2026)


def test_matches_committed_stats(records: list[dict]) -> None:
    committed = json.loads((HERE / "stats.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256()
    for r in records:
        digest.update(json.dumps(r, ensure_ascii=False, sort_keys=True).encode())
    assert committed["records"] == len(records)
    assert committed["sha256"] == digest.hexdigest(), "regenerate stats.json (generator changed)"
    assert gm.stats(records, 2026)["by_language"] == committed["by_language"]


def test_json_schema(records: list[dict]) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((HERE / "schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    for r in records:
        errors = list(validator.iter_errors(r))
        assert not errors, (r["id"], errors[0].message)
    for line in (HERE / "sample.jsonl").read_text(encoding="utf-8").splitlines():
        validator.validate(json.loads(line))


def test_entities_and_bio(records: list[dict]) -> None:
    for r in records:
        text = r["text"]
        last_end = 0
        starts = {m.start() for m in gm.TOKEN_RE.finditer(text)}
        ends = {m.end() for m in gm.TOKEN_RE.finditer(text)}
        for e in sorted(r["entities"], key=lambda e: e["start"]):
            assert text[e["start"]:e["end"]] == e["text"], r["id"]
            assert e["start"] >= last_end, f"overlap in {r['id']}"
            assert e["start"] in starts and e["end"] in ends, f"span not on token edge {r['id']}"
            assert e["text"] == e["text"].strip()
            last_end = e["end"]
        tokens, tags = gm.tokenize(text, r["entities"])
        assert tokens == r["tokens"] and tags == r["ner_tags"], r["id"]
        assert len(r["tokens"]) == len(r["ner_tags"])
        for prev, tag in zip(["O", *tags], tags):
            if tag.startswith("I-"):
                assert prev[2:] == tag[2:], f"I- without B- in {r['id']}"
        n_spans = sum(t.startswith("B-") for t in tags)
        assert n_spans == len(r["entities"]), r["id"]


def test_routing_rules(records: list[dict]) -> None:
    for r in records:
        expected = sorted({gm.INTENTS[i][0] for i in r["intents"] if gm.INTENTS[i][0]},
                          key=gm.CLASSES.index)
        assert r["routing"] == expected
        assert set(r["routing"]) <= gm.ROLE_CLASSES[r["sender_role"]], r["id"]
        assert r["actions"] == [gm.INTENTS[i][1] for i in r["intents"]]
        assert r["two_task"] == (len(r["intents"]) == 2)
        if r["two_task"]:
            assert len(r["routing"]) == 2, "two tasks must reach two different classes"
        if "out_of_scope" in r["intents"]:
            assert r["routing"] == [] and r["tool_calls"] == []
        if set(r["actions"]) <= {"handoff", "answer_from_knowledge", "out_of_scope"}:
            assert r["tool_calls"] == [], r["id"]
        assert r["needs_review"] == (r["language"] in ("kk", "mix"))


def test_tool_calls_point_at_real_rows(records: list[dict], store: gm.Store) -> None:
    sku_ids = {s["id"] for m in store.models.values() for s in m["skus"]}
    orders = {o["id"]: o for o in store.orders}
    for r in records:
        customer = r["context"]["customer_id"]
        for call in r["tool_calls"]:
            name, args = call["name"], call["arguments"]
            assert name in gm.CODE_TOOLS | gm.DESIGN_TOOLS
            assert set(args) == REQUIRED_ARGS[name], (r["id"], name)
            if name == "check_inventory":
                assert 1 <= len(args["product_ids"]) <= 50
                assert set(args["product_ids"]) <= sku_ids
            if name in ("get_order", "get_delivery_status"):
                order = orders[args["order_id"]]
                assert order["customer_id"] == customer, "order must belong to the sender"
                numbers = {e["text"].upper() for e in r["entities"] if e["type"] == "ORDER_ID"}
                assert numbers & {str(order["number"]), order["delivery_reference"]}, r["id"]
            if name == "create_order":
                assert args["customer_id"] == customer
                for item in args["items"]:
                    assert item["product_id"] in sku_ids
                    assert re.fullmatch(r"[0-9]+", item["quantity"])
                    assert item["quoted_product_version"] >= 1
            if name in ("get_sales_report", "forecast_sales"):
                assert args["granularity"] in ("DAY", "WEEK", "MONTH")
                assert args["target_definition"] in ("CONFIRMED_ORDER_UNITS", "CONFIRMED_ORDER_VALUE")
            if name == "get_sales_report":
                assert args["from_at"] < args["to_at"] <= r["context"]["reference_time"]
            if name == "forecast_sales":
                assert 1 <= args["horizon"] <= 14
        if r["sender_role"] == "customer":
            UUID(customer)
        else:
            assert customer is None


def test_named_product_iff_find_product(records: list[dict]) -> None:
    for r in records:
        tool_intents = [i for i, a in zip(r["intents"], r["actions"]) if a == "tool_calls"]
        if any(i in ("sales_report", "sales_forecast", "draft_post") for i in tool_intents):
            if not any(e["type"] == "PRODUCT" for e in r["entities"]):
                assert all(c["name"] != "find_product" for c in r["tool_calls"]), r["id"]


def test_split_is_template_disjoint(records: list[dict]) -> None:
    train = {t for r in records if r["split"] == "train" for t in r["template_ids"]}
    val = {t for r in records if r["split"] == "val" for t in r["template_ids"]}
    assert not train & val
    assert {r["split"] for r in records} == {"train", "val"}


def test_no_duplicate_texts(records: list[dict]) -> None:
    keys = [re.sub(r"\W+", " ", r["text"].lower()).strip() for r in records]
    assert len(keys) == len(set(keys))


def test_seeded_and_reproducible(store: gm.Store) -> None:
    a = gm.generate(store, 300, 5)
    b = gm.generate(store, 300, 5)
    c = gm.generate(store, 300, 6)
    assert a == b
    assert [r["text"] for r in a] != [r["text"] for r in c]


def test_language_and_class_coverage(records: list[dict]) -> None:
    st = gm.stats(records, 2026)
    assert set(st["by_language"]) == {"ru", "kk", "en", "mix"}
    for cls in gm.CLASSES:
        assert st["by_routing_class"][cls] >= 300, cls
    assert st["two_task"] >= 0.10 * len(records)


def test_near_duplicate_checker() -> None:
    train = ["Есть самбы 42 размера?", "Где мой заказ 100345?"]
    hits = nd.find_near_duplicates(["Есть самбы 43 размера?", "Какая погода в Астане?"], train, 0.5)
    assert [(h.test_index, h.train_index) for h in hits] == [(0, 0)]
    assert nd.jaccard(nd.shingles("abcdefg"), nd.shingles("abcdefg")) == 1.0
