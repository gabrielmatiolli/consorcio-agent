"""Finds tool arguments the model made up.

A small model fills a missing required argument with a plausible value ("João Silva",
12%) instead of asking for it. Prompting alone does not guarantee otherwise, so this
compares each argument with what the person actually wrote.
"""

from __future__ import annotations

import re
import unicodedata

LABELS = {
    "customerName": "o nome do cliente",
    "credit": "o valor do crédito",
    "months": "o prazo em meses",
    "adminFeePercent": "a taxa de administração",
    "reserveFundPercent": "o fundo de reserva",
}
# "80 mil", "1,5 milhão", "5 anos": the number written may be a fraction of the value.
SCALES = {"credit": (1, 1_000, 1_000_000), "months": (1, 12)}
# Amounts written in words, such as "meio milhão", can't be compared, so they pass.
WORDS = {
    "credit": r"\b(meio milhao|um milhao|(vinte|trinta|quarenta|cinquenta|sessenta|setenta|oitenta|noventa|cem|cento|duzentos|trezentos|quatrocentos|quinhentos)\b.*\bmil)\b",
}


def made_up(args: dict, person_text: str) -> list[str]:
    """Labels of the arguments that do not appear in the person's messages."""
    text = _plain(person_text)
    written = _numbers(text)
    missing = []
    for name, label in LABELS.items():
        value = args.get(name)
        if value is None or (name == "reserveFundPercent" and _number(value) == 0):
            continue
        if name == "customerName":
            ok = bool(str(value).strip()) and re.search(rf"\b{re.escape(_plain(str(value).strip()))}\b", text)
        else:
            number = _number(value)
            ok = number is not None and any(_close(number, w * s) for w in written for s in SCALES.get(name, (1,)))
            ok = ok or (name in WORDS and re.search(WORDS[name], text))
        if not ok:
            missing.append(label)
    return missing


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def _numbers(text: str) -> set[float]:
    found = set()
    for raw in re.findall(r"\d[\d.,]*", text):
        raw = raw.rstrip(".,")
        whole = re.sub(r"\.(?=\d{3}(\D|$))", "", raw).replace(",", ".")
        try:
            found.add(float(whole))
        except ValueError:
            continue
    return found


def _number(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _close(a: float, b: float) -> bool:
    return abs(a - b) < 0.005
