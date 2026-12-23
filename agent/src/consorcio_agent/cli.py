"""Chat in the terminal. Writes are shown and only run after "s"."""

import asyncio
import json
import uuid

from .runtime import ask, create_agent, tracing_callbacks


def decide(call: dict) -> dict:
    print(f"\nO agente quer executar {call['tool']}:")
    print(json.dumps(call["args"], ensure_ascii=False, indent=2))
    if input("Aprovar? [s/N] ").strip().lower() == "s":
        return {"approved": True}
    return {"approved": False, "reason": input("Motivo (opcional): ").strip()}


async def chat() -> None:
    graph = await create_agent()
    callbacks = tracing_callbacks()
    thread = str(uuid.uuid4())
    print("Pergunte sobre consórcio. Enter vazio para sair.")
    while text := input("\nVocê: ").strip():
        state = await ask(graph, text, thread, decide, callbacks, tags=["cli"])
        print(f"\nAgente: {state['messages'][-1].text}")
    if callbacks:
        from langfuse import get_client

        get_client().flush()


def main() -> None:
    asyncio.run(chat())
