"""Finds articles cited in an answer that no search returned.

The model can invent a legal limit and pin it on a real article. This checks the
article numbers against what search_rules returned in the conversation. It does not
check that the sentence says what the article says, nor which of the two texts the
number belongs to. With no search at all, it also looks for common ways of stating a
rule ("não pode exceder"), but a rule worded some other way goes through.
"""

from __future__ import annotations

import re

SEARCH = "search_rules"
_NUMBER = r"\d{1,3}(?!\d)(?:-[A-Z]\b)?"
# "artigo 13", "art. 25-B", "arts. 13 e 14", "artigos 13, 14 e 16"
_CITED = re.compile(rf"\b(?i:art(?:igo)?s?)\b\.?\s*(?:n?[º°]\s*)?({_NUMBER}[º°]?(?:\s*(?:,|e|ou)\s*{_NUMBER}[º°]?)*)")
_LAW_WITHOUT_ARTICLE = re.compile(
    r"\b(?:lei\s+(?:n\S*\s*)?\d|(?:por|pela|a) lei\b|legisla[çc][ãa]o|legalmente|resolu[çc][ãa]o\s+bcb"
    r"|regras d[eo]s? cons[óo]rcio|é (?:permitid|vedad|proibid)[oa]"
    r"|n[ãa]o pode(?:m)? (?:exceder|ultrapassar|passar de)|limite legal)",
    re.I,
)


def articles(text: str) -> set[str]:
    found = set()
    for m in _CITED.finditer(text):
        found |= {re.sub(r"\s", "", n) for n in re.findall(_NUMBER, m[1])}
    return found


def unsupported(answer: str, search_results: list[str]) -> list[str]:
    """What the answer attributes to the law without a search behind it."""
    found = "\n".join(search_results)
    known = articles(found) | set(re.findall(r'"article":\s*"([^"]+)"', found))
    problems = [f"artigo {a}" for a in sorted(articles(answer) - known)]
    if not search_results and _LAW_WITHOUT_ARTICLE.search(answer):
        problems.append("lei ou resolução")
    return problems
