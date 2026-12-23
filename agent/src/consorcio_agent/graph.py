"""The agent: the model picks tools, and any tool that writes waits for a person.

model -> check -> tools -> model            when every call only reads
model -> check -> approval -> tools -> ...  when at least one call writes
                  approval -> tools -> refused  when the person says no

`check` blocks calls with arguments the person never gave, before anyone is asked
to approve them. After a refusal the code answers, not the model, which used to make up
a legal reason for it. Every other answer goes through `review`: if it states a rule
that no search returned, the code runs the search, or asks the model again when tools
already ran. If the model insists, a fixed answer replaces it.
"""

from __future__ import annotations

import uuid
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, RemoveMessage, SystemMessage, ToolMessage
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import interrupt

from .citations import SEARCH, unsupported
from .grounding import made_up

MAX_TOOL_ROUNDS = 6
NOT_CONFIRMED = "Não encontrei nos textos oficiais uma regra que confirme a resposta, então prefiro não afirmar."

SYSTEM = """Você ajuda pessoas a entender e simular consórcios no Brasil. Responda em português, de forma curta.
- Para parcelas e valores, use simulate_installments. Nunca faça a conta você mesmo.
- Para regras e leis, use search_rules. Cite só artigos que respondem à pergunta, com o número. Não invente exemplos.
- Só use register_proposal quando a pessoa pedir para registrar uma proposta.
- Se faltar um dado obrigatório, pergunte. Nunca suponha nome, prazo ou taxa."""


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    blocked: dict[str, str]  # tool call id -> what to tell the model instead of running it
    refused: list[str]  # reasons the person gave for saying no to this message's writes
    correction: str  # what was wrong with the answer just discarded, if any


def needs_approval(tool: BaseTool | None) -> bool:
    """A tool runs without asking only if the server declares it read-only."""
    return tool is not None and (tool.metadata or {}).get("readOnlyHint") is not True


def build_graph(model: Runnable, tools: list[BaseTool], checkpointer, system: str = SYSTEM):
    by_name = {t.name: t for t in tools}

    async def call_model(state: State) -> dict:
        correction = [SystemMessage(state["correction"])] if state.get("correction") else []
        reply = await model.ainvoke([SystemMessage(system), *state["messages"], *correction])
        return {"messages": [reply], "blocked": {}, "refused": []}

    def route(state: State) -> str:
        calls = state["messages"][-1].tool_calls
        if not calls:
            return "review"
        if _rounds(state["messages"]) > MAX_TOOL_ROUNDS:
            return "give_up"
        return "check"

    def check(state: State) -> dict:
        person = "\n".join(m.text for m in state["messages"] if m.type == "human")
        blocked = {}
        for c in state["messages"][-1].tool_calls:
            if missing := made_up(c["args"], person):
                blocked[c["id"]] = (
                    f"Não executada: a pessoa não informou {', '.join(missing)}. "
                    "Não suponha. Responda agora perguntando isso à pessoa."
                )
        return {"blocked": blocked}

    def to_approve(state: State) -> list[dict]:
        calls = state["messages"][-1].tool_calls
        return [c for c in calls if c["id"] not in state["blocked"] and needs_approval(by_name.get(c["name"]))]

    def approval(state: State) -> dict:
        calls = to_approve(state)
        # Stops here until the caller resumes with {call id: {"approved": bool, "reason": str}}.
        decisions = interrupt([{"id": c["id"], "tool": c["name"], "args": c["args"]} for c in calls])
        blocked, refused = dict(state["blocked"]), []
        for c in calls:
            decision = decisions.get(c["id"], {})
            if decision.get("approved") is not True:
                reason = (decision.get("reason") or "").strip()
                refused.append(reason)
                blocked[c["id"]] = f"A pessoa NÃO aprovou. Nada foi gravado. Motivo: {reason or 'não informado'}"
        return {"blocked": blocked, "refused": refused}

    async def run_tools(state: State) -> dict:
        results = []
        for c in state["messages"][-1].tool_calls:
            if c["id"] in state["blocked"]:
                results.append(ToolMessage(state["blocked"][c["id"]], tool_call_id=c["id"], name=c["name"], status="error"))
            elif c["name"] not in by_name:
                text = f"A ferramenta {c['name']} não existe. Use: {', '.join(by_name)}."
                results.append(ToolMessage(text, tool_call_id=c["id"], name=c["name"], status="error"))
            else:
                results.append(await by_name[c["name"]].ainvoke({**c, "type": "tool_call"}))
        return {"messages": results}

    def answer_refusal(state: State) -> dict:
        reasons = " ".join(f"Motivo informado: {r.rstrip('.')}." for r in state["refused"] if r)
        parts = ["A proposta não foi registrada.", reasons, "Se quiser, me diga o que mudar e eu preparo outra."]
        return {"messages": [AIMessage(" ".join(p for p in parts if p))], "correction": ""}

    def review(state: State) -> dict:
        answer = state["messages"][-1]
        problems = unsupported(answer.text, search_results(state["messages"]))
        if not problems:
            return {"correction": ""}
        if state.get("correction"):
            return {"messages": [RemoveMessage(answer.id), AIMessage(NOT_CONFIRMED)], "correction": ""}
        question, called = _turn(state["messages"])
        if not called and SEARCH in by_name:
            call = {"name": SEARCH, "args": {"question": question[:1000]}, "id": str(uuid.uuid4())}
            return {"messages": [RemoveMessage(answer.id), AIMessage("", tool_calls=[call])], "correction": ""}
        return {
            "messages": [RemoveMessage(answer.id)],
            "correction": (
                f"Sua resposta anterior foi descartada: citava {', '.join(problems)} sem vir de search_rules. "
                "Responda de novo só com o que está nesta conversa, sem citar outra lei nem limite legal."
            ),
        }

    def after_review(state: State) -> str:
        if getattr(state["messages"][-1], "tool_calls", None):
            return "check"  # the search the code asked for
        return "model" if state["correction"] else END

    def give_up(state: State) -> dict:
        # Every tool call needs a result, or the next turn starts from an invalid history.
        skipped = [
            ToolMessage("Não executada: limite de passos.", tool_call_id=c["id"], name=c["name"], status="error")
            for c in state["messages"][-1].tool_calls
        ]
        text = "Não consegui concluir o pedido no limite de passos. Pode reformular?"
        return {"messages": [*skipped, AIMessage(text)], "correction": ""}

    graph = StateGraph(State)
    graph.add_node("model", call_model)
    graph.add_node("check", check)
    graph.add_node("approval", approval)
    graph.add_node("tools", run_tools)
    graph.add_node("refused", answer_refusal)
    graph.add_node("review", review)
    graph.add_node("give_up", give_up)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", route, ["check", "review", "give_up"])
    graph.add_conditional_edges("check", lambda s: "approval" if to_approve(s) else "tools", ["approval", "tools"])
    graph.add_edge("approval", "tools")
    graph.add_conditional_edges("tools", lambda s: "refused" if s["refused"] else "model", ["refused", "model"])
    graph.add_edge("refused", END)
    graph.add_conditional_edges("review", after_review, ["check", "model", END])
    graph.add_edge("give_up", END)
    return graph.compile(checkpointer=checkpointer)


def search_results(messages: list[AnyMessage]) -> list[str]:
    return [m.text for m in messages if m.type == "tool" and m.name == SEARCH and m.status == "success"]


def _turn(messages: list[AnyMessage]) -> tuple[str, bool]:
    """What the person last said, and whether the model has called any tool since."""
    for i, m in reversed(list(enumerate(messages))):
        if m.type == "human":
            return m.text, any(getattr(x, "tool_calls", None) for x in messages[i:])
    return "", False


def _rounds(messages: list[AnyMessage]) -> int:
    """Model replies that called tools since the person last spoke."""
    n = 0
    for m in reversed(messages):
        if m.type == "human":
            break
        n += bool(getattr(m, "tool_calls", None))
    return n
