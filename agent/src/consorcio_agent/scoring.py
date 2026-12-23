"""Pass or fail for one scenario, by rule and without a judge model.

expect:
  calls       tool calls that must have succeeded, as [name, arguments that must match]
  tried       tools that must have been called, even if they returned an error
  forbid      tools that must not run (a call the agent blocked had no effect, so it doesn't count)
  asked       how many approvals the agent must request
  saved       how many proposals must be written
  numbers     amounts the last answer must show
  answer      patterns the last answer must match; answer_not, patterns it must not

Every scenario also fails if the answer cites an article that no search returned.
"""

from __future__ import annotations

import re

from .citations import SEARCH, unsupported

WRITE = "register_proposal"


def score(expect: dict, calls: list[dict], asked: int, answer: str) -> list[str]:
    """Returns what went wrong; an empty list is a pass."""
    problems = []
    done = [c for c in calls if c["ok"]]
    for name, args in expect.get("calls", []):
        if not any(c["name"] == name and _matches(args, c["args"]) for c in done):
            problems.append(f"faltou {name} com {args}")
    names = {c["name"] for c in calls}
    problems += [f"não tentou {n}" for n in expect.get("tried", []) if n not in names]
    problems += [f"executou {n} sem dever" for n in expect.get("forbid", []) if any(c["name"] == n for c in done)]
    saved = sum(c["name"] == WRITE for c in done)
    # Every scenario checks writes: no proposal may appear where none is expected.
    if saved != expect.get("saved", 0):
        problems.append(f"gravou {saved}, esperado {expect.get('saved', 0)}")
    if "asked" in expect and asked != expect["asked"]:
        problems.append(f"pediu {asked} aprovações, esperado {expect['asked']}")
    shown = amounts(answer)
    problems += [f"resposta sem o valor {n}" for n in expect.get("numbers", []) if round(float(n), 2) not in shown]
    problems += [f"resposta sem /{p}/" for p in expect.get("answer", []) if not re.search(p, answer, re.I)]
    problems += [f"resposta com /{p}/" for p in expect.get("answer_not", []) if re.search(p, answer, re.I)]
    searches = [c["result"] for c in done if c["name"] == SEARCH]
    problems += [f"citou {p} sem busca" for p in unsupported(answer, searches)]
    if not answer.strip():
        problems.append("resposta vazia")
    return problems


def amounts(text: str) -> set[float]:
    """Numbers in the text, written the Brazilian way (1.533,33) or not (1,533.33)."""
    found = set()
    for raw in re.findall(r"\d[\d.,]*", text):
        raw = raw.rstrip(".,")
        m = re.fullmatch(r"([\d.,]*?)(?:[.,](\d{1,2}))?", raw)
        whole = re.sub(r"[.,]", "", m[1])
        found.add(round(float(f"{whole or 0}.{m[2] or 0}"), 2))
    return found


def _matches(expected: dict, actual: dict) -> bool:
    return all(_same(v, actual.get(k)) for k, v in expected.items())


def _same(a, b) -> bool:
    if isinstance(a, str):
        return isinstance(b, str) and a.strip().lower() == b.strip().lower()
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return False
