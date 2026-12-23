"""Runs the scenarios against the real server and model.

python eval/run.py --label baseline [--only sim-basic,rule-fgts] [--file scenarios-new.jsonl]
python eval/run.py --label baseline --rescore   # new rules, same saved answers, no model

Approvals are answered by each scenario. The result file is saved after every
scenario, so an interrupted run keeps what it did.
"""

import argparse
import asyncio
import json
import time
import uuid
from pathlib import Path

from consorcio_agent import config
from consorcio_agent.runtime import ask, create_agent, tracing_callbacks
from consorcio_agent.scoring import score

HERE = Path(__file__).parent


def tool_calls(messages) -> list[dict]:
    results = {m.tool_call_id: m for m in messages if m.type == "tool"}
    return [
        {"name": c["name"], "args": c["args"], "ok": results[c["id"]].status == "success", "result": results[c["id"]].text}
        for m in messages
        for c in getattr(m, "tool_calls", None) or []
    ]


async def run_one(graph, scenario: dict, callbacks, label: str) -> dict:
    expect, asked = scenario["expect"], []

    def decide(call):
        asked.append(call)
        return expect.get("decision", {"approved": True})

    thread, started = f"{label}-{scenario['id']}-{uuid.uuid4().hex[:6]}", time.monotonic()
    row = {"id": scenario["id"]}
    try:
        for turn in scenario["turns"]:
            state = await ask(graph, turn, thread, decide, callbacks, tags=["eval", label])
        calls, answer = tool_calls(state["messages"]), state["messages"][-1].text
        row |= {"problems": score(expect, calls, len(asked), answer), "calls": calls, "asked": len(asked), "answer": answer}
    except Exception as e:  # noqa: BLE001 - one broken scenario must not stop the run
        row |= {"problems": [f"erro: {type(e).__name__}: {e}"]}
    return row | {"passed": not row["problems"], "seconds": round(time.monotonic() - started, 1)}


def rescore(path: Path, expects: dict) -> None:
    report = json.loads(path.read_text(encoding="utf-8"))
    for r in report["scenarios"]:
        if "calls" in r:
            r["problems"] = score(expects[r["id"]], r["calls"], r["asked"], r["answer"])
            r["passed"] = not r["problems"]
        if not r["passed"]:
            print("FAIL", r["id"], r["problems"])
    report["passed"] = sum(r["passed"] for r in report["scenarios"])
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{report['passed']}/{report['total']}")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--only", default="")
    parser.add_argument("--file", default="scenarios.jsonl")
    parser.add_argument("--rescore", action="store_true")
    args = parser.parse_args()
    scenarios = [json.loads(line) for line in (HERE / args.file).read_text(encoding="utf-8").splitlines()]
    if args.only:
        scenarios = [s for s in scenarios if s["id"] in args.only.split(",")]

    out = HERE / "results" / f"{args.label}.json"
    if args.rescore:
        rescore(out, {s["id"]: s["expect"] for s in scenarios})
        return
    graph, callbacks, rows = await create_agent(), tracing_callbacks(), []
    out.parent.mkdir(exist_ok=True)
    for s in scenarios:
        rows.append(await run_one(graph, s, callbacks, args.label))
        passed = sum(r["passed"] for r in rows)
        report = {"model": config.OLLAMA_MODEL, "passed": passed, "total": len(rows), "scenarios": rows}
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("ok  " if rows[-1]["passed"] else "FAIL", s["id"], f"{rows[-1]['seconds']}s", rows[-1]["problems"], flush=True)
    print(f"{passed}/{len(rows)}")
    if callbacks:
        from langfuse import get_client

        get_client().flush()


if __name__ == "__main__":
    asyncio.run(main())
