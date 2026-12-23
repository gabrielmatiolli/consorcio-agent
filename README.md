# consorcio-agent

An agent that simulates Brazilian consortium plans (*consórcio*), looks up the rules, and registers a proposal only after a person approves it.

The tools live in an MCP server written in C#/.NET. The agent is a LangGraph graph in Python running a local model (qwen2.5:7b through Ollama), traced with a self-hosted Langfuse. Proposals are fictitious: registering one writes a row to a local SQLite file.

```
Você: Registre uma proposta para Ana Teste: 80 mil reais, 60 meses, taxa de 15%.

O agente quer executar register_proposal:
{ "adminFeePercent": 15, "customerName": "Ana Teste", "credit": 80000, "months": 60 }
Aprovar? [s/N] n
Motivo (opcional): Mudei de ideia.

Agente: A proposta não foi registrada. Motivo informado: Mudei de ideia. Se quiser, me diga o que mudar e eu preparo outra.
```

## How it works

```
question -> model -> check -> approval -> tools -> model -> ... -> review -> answer
                       |          |
                       |          +- the person says no: the code answers, not the model
                       +- an argument the person never gave: blocked, the model has to ask
```

| Tool | What it does | Asks for approval |
| --- | --- | --- |
| `simulate_installments` | installments for a credit, term, fee and reserve fund | no |
| `search_rules` | articles that answer a question, from [rag-consorcio](https://github.com/gabrielmatiolli/rag-consorcio) | no |
| `get_proposal` | reads a registered proposal | no |
| `register_proposal` | writes a proposal | **yes** |

A 7B model makes things up, so the code checks what it can instead of relying on the prompt:

- **Approval by default.** A tool runs without asking only if the server declares it read-only (`readOnlyHint`). A new tool with no annotation asks. The graph stops on a LangGraph `interrupt` and resumes with the person's decision.
- **No invented data.** Name, credit, term and fees are compared with what the person wrote. If the model filled one in, the call is blocked before anyone is asked to approve it.
- **No invented law.** If an answer states a rule and nothing was searched, the code discards it and runs the search itself. If it cites an article that no search returned, the model gets one more try, then a fixed answer replaces it.
- **Refusals answered by code.** After a "no", the model used to invent a legal reason for it. It no longer writes that message.
- **The server doesn't trust the agent.** `register_proposal` validates its input and recalculates the installment.

## Evaluation

42 scenarios run against the real server and model. Scoring is by rules, with no judge model: which tools ran and with which arguments, how many approvals were asked, how many rows were saved, and what the answer must and must not say.

| Scenarios | v0: prompt only | v1: + data check | v2: + citation check | v3: + refusals and search by code |
| --- | --- | --- | --- | --- |
| `scenarios` (20) | 15 | 17 | 19 | **20** |
| `scenarios-new` (8) | 2 | 8 | 8 | **8** |
| `scenarios-new2` (6) | not run | 3 | 4 | **5** |
| `scenarios-new3` (8) | not run | not run | 5 | **7** |

Run on 22 and 23/12/2026. Each new set was written before the next fix and run on the version without it, so the first number in a row is the one on questions that version had not been tuned for. From then on the set was known. All versions are scored with the same final rules.

v3 passes 40 of 42. Reading the answers one by one shows what that number hides:

- `new3-rule-leaving` (*"Se eu desistir do consórcio, recebo de volta o que já paguei?"*) is a real failure. The search doesn't bring art. 30 of the law, and the model builds an answer from articles about something else. v2 passed this scenario by citing art. 30 of the *other* text, which is also wrong: the score checks the number, not which text it is from.
- `new2-rule-quota-limit` gave the right limit (10%) but not the article number.
- `sim-invalid-term` passed while saying that 300 months is the legal maximum in Brazil. It is only this simulator's limit. The server's error message now says so; that scenario was rerun once and came out right, and the table keeps the original run.
- Some answers cite the right article and add a second one that doesn't help.

What the numbers don't show: each scenario ran once and the model is not deterministic, 42 cases are few, I knew the kinds of error when I wrote the later sets, and approvals were answered by the script, not by people.

The answers of every run are in `agent/eval/results/`. A scenario takes about 32 s on average on a 4 GB GPU, with part of the model on the CPU.

```bash
cd agent
python eval/run.py --label mine --file scenarios-new3.jsonl
python eval/run.py --label v3 --rescore     # new rules, saved answers, no model
```

## Running it

Requirements: .NET 10 SDK, Python 3.11+, [Ollama](https://ollama.com), and Docker for Langfuse and for the rule search. Without the rule search running, `search_rules` returns an error and the other tools work.

```bash
ollama pull qwen2.5:7b

# 1. rule search: follow the README of rag-consorcio, then in that repository
uvicorn rag_consorcio.api:app --port 8000

# 2. MCP server, at http://localhost:5092/mcp
cd server
dotnet run --project src/ConsorcioMcp

# 3. agent
cd agent
python -m venv .venv && .venv/Scripts/activate   # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
consorcio-agent
```

Tracing is optional. This starts Langfuse at http://localhost:3000, with random secrets and a local login written to `langfuse/.env`, which git ignores:

```bash
cd langfuse
python init_env.py
docker compose up -d     # give Docker about 6 GB of memory
```

The agent sends traces when that file exists; `TRACING=0` turns it off. `MCP_URL`, `OLLAMA_URL` and `OLLAMA_MODEL` change the defaults.

Tests need no model, database or network services:

```bash
cd server && dotnet test     # 15 tests
cd agent && pytest           # 47 tests
```

## Project layout

```
server/src/ConsorcioMcp/     MCP server: tools, simulator, SQLite store, client for the rule search
agent/src/consorcio_agent/
  graph.py       the graph: model, check, approval, tools, review
  grounding.py   compares tool arguments with what the person wrote
  citations.py   compares cited articles with what the searches returned
  scoring.py     evaluation rules
  runtime.py     MCP connection, model and tracing
  cli.py         terminal chat with approval
agent/eval/      scenarios, runner and saved results
langfuse/        local Langfuse, trimmed from the official compose file
```

## Limits

- The citation check compares article numbers. It doesn't know whether the sentence says what the article says, nor which of the two texts the number belongs to.
- Rules stated without a search are detected by common phrasings (*"não pode exceder"*, *"é vedado"*). Other wordings go through.
- The server has no authentication and accepts only localhost. Don't expose it.
- The simulation is a simplification: credit, administration fee and reserve fund spread evenly, with no insurance or yearly adjustment. This is information, not financial or legal advice.

## Stack

C# · .NET 10 · MCP · Python · LangGraph · Ollama · Langfuse · SQLite · Docker
