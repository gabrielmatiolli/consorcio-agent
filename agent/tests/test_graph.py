"""The graph with a scripted model and fake tools: no Ollama, no MCP server."""

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import InMemorySaver

from consorcio_agent.graph import MAX_TOOL_ROUNDS, NOT_CONFIRMED, build_graph, needs_approval
from consorcio_agent.runtime import ask


def call(name, id="c1", **args):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": id}])


@pytest.fixture
def ran():
    return []


@pytest.fixture
def tools(ran):
    def read(x: int = 0) -> str:
        ran.append("read")
        return "lido"

    def write(x: int = 0) -> str:
        ran.append("write")
        return "gravado"

    return [
        StructuredTool.from_function(read, name="read", description="r", metadata={"readOnlyHint": True}),
        StructuredTool.from_function(write, name="write", description="w", metadata={"readOnlyHint": False}),
    ]


def agent(tools, *replies):
    script = iter(replies)
    return build_graph(RunnableLambda(lambda _: next(script)), tools, InMemorySaver())


def never(call):
    raise AssertionError(f"asked for approval of {call}")


async def test_read_only_tool_runs_without_asking(tools, ran):
    state = await ask(agent(tools, call("read"), AIMessage("ok")), "oi", "t", never)
    assert ran == ["read"]
    assert state["messages"][-1].text == "ok"


async def test_write_runs_once_after_approval(tools, ran):
    asked = []

    def yes(c):
        assert ran == []
        asked.append(c)
        return {"approved": True}

    await ask(agent(tools, call("write", x=1), AIMessage("ok")), "oi", "t", yes)
    assert ran == ["write"]
    assert [(c["tool"], c["args"]) for c in asked] == [("write", {"x": 1})]


@pytest.mark.parametrize("decision", [{"approved": False, "reason": "caro"}, {}, {"approved": "sim"}])
async def test_anything_but_true_blocks_the_write(tools, ran, decision):
    state = await ask(agent(tools, call("write")), "oi", "t", lambda c: decision)
    assert ran == []
    assert "NÃO aprovou" in state["messages"][-2].text


async def test_after_a_refusal_the_code_answers_not_the_model(tools):
    # The script has no second reply: calling the model again would fail.
    graph = agent(tools, call("write"))
    state = await ask(graph, "oi", "t", lambda c: {"approved": False, "reason": "A taxa está alta."})
    assert state["messages"][-1].text == (
        "A proposta não foi registrada. Motivo informado: A taxa está alta. "
        "Se quiser, me diga o que mudar e eu preparo outra."
    )
    state = await ask(agent(tools, call("write")), "oi", "t", lambda c: {"approved": False})
    assert "Motivo" not in state["messages"][-1].text


async def test_a_refusal_does_not_leak_into_the_next_turn(tools):
    graph = agent(tools, call("write"), call("read", id="c2"), AIMessage("lido"))
    await ask(graph, "oi", "t", lambda c: {"approved": False})
    state = await ask(graph, "consulta", "t", never)
    assert state["messages"][-1].text == "lido"


async def test_rejecting_a_write_still_runs_the_read_beside_it(tools, ran):
    both = AIMessage("", tool_calls=[{"name": n, "args": {}, "id": n} for n in ("read", "write")])
    await ask(agent(tools, both), "oi", "t", lambda c: {"approved": False})
    assert ran == ["read"]


async def test_unknown_tool_goes_back_to_the_model(tools, ran):
    state = await ask(agent(tools, call("nope"), AIMessage("ok")), "oi", "t", never)
    assert "não existe" in state["messages"][-2].text


async def test_stops_a_model_that_never_finishes(tools, ran):
    replies = [call("read", id=str(i)) for i in range(MAX_TOOL_ROUNDS + 1)]
    state = await ask(agent(tools, *replies), "oi", "t", never)
    assert len(ran) == MAX_TOOL_ROUNDS
    assert "limite de passos" in state["messages"][-1].text


async def test_invented_argument_is_blocked_before_approval(tools, ran):
    def write(customerName: str) -> str:
        ran.append(customerName)
        return "gravado"

    tool = StructuredTool.from_function(write, name="write", description="w", metadata={"readOnlyHint": False})
    graph = agent([tool], call("write", customerName="João Silva"), AIMessage("Qual o nome?"))
    state = await ask(graph, "Registre uma proposta", "t", never)
    assert ran == []
    assert "não informou o nome do cliente" in state["messages"][-2].text


LAW = "O artigo 16 da Lei 11.795/2008 limita a 96 meses."


async def test_answer_with_invented_law_gets_a_second_try(tools):
    state = await ask(agent(tools, AIMessage(LAW), AIMessage("Não sei o limite.")), "oi", "t", never)
    assert [m.text for m in state["messages"]] == ["oi", "Não sei o limite."]


async def test_insisting_on_invented_law_is_replaced(tools):
    state = await ask(agent(tools, call("read"), AIMessage(LAW), AIMessage(LAW)), "oi", "t", never)
    assert "artigo 16" not in " ".join(m.text for m in state["messages"])
    assert state["messages"][-1].text == NOT_CONFIRMED


async def test_rule_stated_without_a_search_makes_the_code_search(ran):
    def search_rules(question: str) -> str:
        ran.append(question)
        return '[{"article":"13"}]'

    tool = StructuredTool.from_function(search_rules, description="s", metadata={"readOnlyHint": True})
    graph = agent([tool], AIMessage(LAW), AIMessage("Sim, pelo artigo 13."))
    state = await ask(graph, "Posso transferir a cota?", "t", never)
    assert ran == ["Posso transferir a cota?"]
    assert state["messages"][-1].text == "Sim, pelo artigo 13."
    assert "artigo 16" not in " ".join(m.text for m in state["messages"])


async def test_retry_is_available_again_on_the_next_turn(tools):
    graph = agent(tools, AIMessage(LAW), AIMessage("a"), AIMessage(LAW), AIMessage("b"))
    await ask(graph, "oi", "t", never)
    state = await ask(graph, "e agora?", "t", never)
    assert state["messages"][-1].text == "b"


def test_tool_without_annotation_needs_approval(tools):
    tools[0].metadata = None
    assert needs_approval(tools[0])
