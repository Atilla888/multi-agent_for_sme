"""Scripted user replies keyed by the requested slot (note §1.3.3).

Every configuration receives identical user input: the reply depends only on which slot
the system asked about, detected by fixed rules, never on an LLM. An unforeseen question
receives a fixed non-informative reply.
"""

import re

from platform_backend.evaluation.scenario import Scenario

CONFIRM_SLOT = "confirm"
TOPIC_SLOT = "topic"

DEFAULT_SLOT_PATTERNS: dict[str, list[str]] = {
    "size": [r"размер", r"\bsize", r"өлшем", r"\bEU\b"],
    "order_id": [
        r"номер\w*\s+(ваш\w*\s+)?заказ",
        r"заказ\w*\s+номер",
        r"идентификатор",
        r"order\s+(number|id)",
        r"\border\b.*\b(id|number)\b",
        r"тапсырыс\w*\s+нөмір",
        r"\bID\b",
    ],
    "quantity": [r"сколько\s+(пар|штук)", r"how many", r"қанша", r"количеств"],
    "color": [r"цвет", r"colou?r", r"түс"],
    "product": [r"модел", r"\bmodel", r"which (product|shoe|sneaker|pair)", r"какой товар"],
    "city": [r"город", r"\bcity", r"қала", r"адрес", r"address"],
    "period": [r"период", r"за какой", r"period", r"which (dates|week|month)", r"кезең"],
}

FALLBACK_REPLIES = {
    "ru": "Не знаю. Помогите, пожалуйста, с тем, что я написал.",
    "mix": "Не знаю. Помогите, пожалуйста, с тем, что я написал.",
    "kk": "Білмеймін. Жазғаныма көмектесіңізші.",
    "en": "I don't know. Please help with what I wrote.",
}


def detect_slot(question: str, scenario: Scenario) -> str | None:
    """The first scripted slot (in scenario order) whose patterns match the question.

    The sentences that end in a question mark are searched first, so that "Size 43 noted. How
    many pairs?" is read as a question about the quantity, not the size; the whole reply is
    searched when no question sentence names a slot.
    """
    asked = " ".join(re.findall(r"[^.!?\n]*\?", question))
    for text in (asked, question):
        for slot in scenario.user_turns:
            if slot in {CONFIRM_SLOT, TOPIC_SLOT}:
                continue
            patterns = scenario.slot_patterns.get(slot, DEFAULT_SLOT_PATTERNS.get(slot, []))
            if text and any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns):
                return slot
    return None


def scripted_reply(
    scenario: Scenario,
    question: str,
    *,
    awaiting_confirmation: bool,
    router_clarification: bool,
) -> tuple[str, str]:
    """(slot, reply text); slot is 'fallback' when no scripted slot was asked for."""
    if awaiting_confirmation:
        slot: str | None = CONFIRM_SLOT
    elif router_clarification:
        slot = TOPIC_SLOT
    else:
        slot = detect_slot(question, scenario)
    if slot is not None and slot in scenario.user_turns:
        return slot, scenario.user_turns[slot]
    return "fallback", FALLBACK_REPLIES[scenario.language]
