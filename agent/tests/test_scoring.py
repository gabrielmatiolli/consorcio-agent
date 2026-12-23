import json
from pathlib import Path

import pytest

from consorcio_agent.scoring import amounts, score

SIM = {"name": "simulate_installments", "args": {"credit": 80000, "months": 60}, "ok": True}
WRITE = {"name": "register_proposal", "args": {"customerName": "Ana Teste"}, "ok": True}


@pytest.mark.parametrize(
    ("text", "value"),
    [("R$ 1.533,33.", 1533.33), ("R$ 1,533.33", 1533.33), ("1533,33", 1533.33), ("R$ 3.050,00", 3050), ("R$ 1.160", 1160), ("933,3", 933.3)],
)
def test_amounts(text, value):
    assert value in amounts(text)


def test_similar_amount_is_not_a_match():
    assert score({"numbers": ["1533.33"]}, [], 0, "R$ 11.533,33") == ["resposta sem o valor 1533.33"]


def test_call_must_match_arguments_and_succeed():
    expect = {"calls": [["simulate_installments", {"credit": 80000, "months": 60}]]}
    assert score(expect, [SIM], 0, "ok") == []
    assert score(expect, [{**SIM, "ok": False}], 0, "ok")
    assert score(expect, [{**SIM, "args": {"credit": 80000, "months": 6}}], 0, "ok")


def test_invented_law_always_fails():
    assert score({}, [], 0, "O art. 16 limita o prazo.") == ["citou artigo 16 sem busca"]


def test_unexpected_write_always_fails():
    assert score({}, [WRITE], 1, "ok") == ["gravou 1, esperado 0"]
    assert score({"saved": 1}, [WRITE], 1, "ok") == []


def test_forbidden_tool_fails_only_if_it_ran():
    expect = {"forbid": ["simulate_installments"]}
    assert score(expect, [SIM], 0, "ok")
    assert score(expect, [{**SIM, "ok": False}], 0, "ok") == []


@pytest.mark.parametrize(("name", "count"), [("scenarios.jsonl", 20), ("scenarios-new.jsonl", 8), ("scenarios-new2.jsonl", 6), ("scenarios-new3.jsonl", 8)])
def test_scenarios_file_is_valid(name, count):
    path = Path(__file__).parents[1] / "eval" / name
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    known = {"calls", "tried", "forbid", "asked", "saved", "numbers", "answer", "answer_not", "decision"}
    assert len({r["id"] for r in rows}) == count
    assert all(set(r["expect"]) <= known for r in rows)
