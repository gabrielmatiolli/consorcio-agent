"""Connects the graph to the MCP server, the local model and Langfuse."""

from __future__ import annotations

from collections.abc import Callable

from langchain_core.messages import HumanMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from . import config
from .graph import build_graph


async def create_agent():
    client = MultiServerMCPClient({"consorcio": {"transport": "streamable_http", "url": config.MCP_URL}})
    tools = await client.get_tools()
    model = ChatOllama(
        model=config.OLLAMA_MODEL, base_url=config.OLLAMA_URL, temperature=0, seed=7, num_ctx=8192, num_predict=600
    ).bind_tools(tools)
    return build_graph(model, tools, InMemorySaver())


def tracing_callbacks() -> list:
    if not config.TRACING:
        return []
    from langfuse import Langfuse
    from langfuse.langchain import CallbackHandler

    # The local Langfuse is slow to accept data while the model is using the machine.
    Langfuse(base_url=config.LANGFUSE_URL, timeout=60)
    return [CallbackHandler()]


async def ask(graph, text: str, thread: str, decide: Callable[[dict], dict], callbacks=(), tags=()) -> dict:
    """One turn. `decide` gets each write call and answers {"approved": bool, "reason": str}."""
    run = {
        "configurable": {"thread_id": thread},
        "callbacks": list(callbacks),
        "run_name": "consorcio-agent",
        "metadata": {"langfuse_session_id": thread, "langfuse_tags": list(tags)},
    }
    state = await graph.ainvoke({"messages": [HumanMessage(text)]}, run)
    while pending := state.get("__interrupt__"):
        decisions = {call["id"]: decide(call) for call in pending[0].value}
        state = await graph.ainvoke(Command(resume=decisions), run)
    return state
