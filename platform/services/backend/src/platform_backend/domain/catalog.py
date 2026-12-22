"""The model a product belongs to, read from its name.

The catalogue has one row per size and colour and no separate fields for them: the brand, model,
colour and size are all in the name. Three ways of writing it occur:

* ``New Balance 1906R White EU 42``: the shop's own catalogue;
* ``Nike AF1, белые, размер 42``: products uploaded as a table (``store_import.display_name``);
* ``Кроссовки Nike Air Max 90 (42, белый)``: products from 1C (``mapping.derive_name``).

``forecasting.series.product_group`` keeps the colour on purpose, because the trained model
forecasts per colour; reports about models use this function.
"""

import re

_COLOURS = frozenset(
    "white black grey gray silver navy blue red green olive khaki brown beige cream tan gold "
    "yellow orange pink purple burgundy multicolor multicolour "
    "ақ қара сұр көк жасыл қызыл сары қоңыр қызғылт күлгін".split()
)
_RUSSIAN_COLOUR = re.compile(
    r"(?:(?:т[её]мно|светло)-)?(?:бел|ч[её]рн|сер|серебрист|син|голуб|красн|зел[её]н|"
    r"коричнев|бежев|кремов|ж[её]лт|оранжев|розов|фиолетов|бордов)(?:ый|ий|ой|ая|яя|ое|ее|ые|ие)"
)
# Words that belong to the colour after them. "Light" is not here: "Ultraboost Light" is a model.
_SHADES = frozenset({"off", "dark"})
_LABELLED_SIZE = re.compile(r"\s+(?:EU|US|UK|RU|размер|size)\s*\d{1,3}(?:[.,]\d)?$", re.IGNORECASE)
_BARE_SIZE = re.compile(r"\s+(?:\d{2}(?:[.,]5)?|\d?X{0,3}[SL]|M)$")
_SIZE_ONLY = re.compile(r"(?:(?:EU|US|UK|RU|размер|size)\s*)?\d{1,3}(?:[.,]\d)?", re.IGNORECASE)
_BRACKETS = re.compile(r"\s*\(([^()]*)\)$")


def _is_colour(word: str) -> bool:
    return all(
        part in _COLOURS or _RUSSIAN_COLOUR.fullmatch(part) for part in word.lower().split("/")
    )


def _without_colour(name: str) -> str:
    words = name.split()
    if len(words) < 2 or not _is_colour(words[-1]):
        return name
    words.pop()
    if len(words) > 1 and words[-1].lower() in _SHADES:
        words.pop()
    return " ".join(words)


def product_model(name: str) -> str:
    """The name without colour and size; the whole name when it has neither."""
    text = name.strip()
    brackets = _BRACKETS.search(text)
    if brackets and any(
        _SIZE_ONLY.fullmatch(part.strip()) or _is_colour(part.strip())
        for part in brackets[1].split(",")
    ):
        text = text[: brackets.start()]
    text = text.split(", ")[0].strip()
    text = _LABELLED_SIZE.sub("", text)
    # A bare number is a size only after a colour: "Old Skool Black 42", but "Air Max 90".
    without_size = _BARE_SIZE.sub("", text)
    if without_size != text and _without_colour(without_size) != without_size:
        text = without_size
    return _without_colour(text) or name.strip()
