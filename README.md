<!-- Badges: static stack signals (CI status uses your repo URL once pushed — see .github/workflows/ci.yml) -->
![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?style=flat-square&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-orchestration-111?style=flat-square)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white)

# Sales Outbound Orchestration Runtime

Deterministic, low-latency conversational orchestration for outbound sales automation.

This is a **graph-based runtime with constrained tool execution**. It is built for teams that want **auditable control flow**, **predictable behavior**, and **production-safe automation**, not an open-ended chatbot that invents its own process.

## What It Is

- A sales conversation engine driven by a **versioned YAML script**.
- A fixed **LangGraph runtime** that executes the same bounded pipeline on every turn.
- A **tool-guarded system** where side effects only run when the script explicitly allows them.
- An API-first service with **checkpointed state**, **streaming updates**, and **testable behavior**.

## Why It Exists

Most AI sales demos are flexible but hard to trust in production.

This project takes the opposite approach:

- conversation policy lives in data, not prompts
- transitions are explicit and reviewable
- tools are typed, registered, and scoped
- the model is optional and only used for **intent disambiguation**

That makes the system easier to debug, test, review, and ship.

## Why This Approach Is Strong

| Area | Why it is better |
|---|---|
| **Control** | The graph and YAML transitions decide the flow, not the model. |
| **Safety** | Tools cannot run unless the active node allows them. |
| **Latency** | Heuristics handle the hot path; LLM calls are only a fallback. |
| **Auditability** | State, tool traces, and transitions are persisted and inspectable. |
| **Maintainability** | Sales logic can be updated in YAML without rewriting core runtime code. |

## What You Get

- FastAPI API for conversation creation, messaging, streaming, and state inspection
- SQLite-backed local checkpointing with a clean seam for shared backends later
- Helper scripts for dev, tests, and smoke validation
- Pytest coverage for compiler, flow, and runtime behavior
- CI for Python 3.11 and 3.12

**Docs:** [Architecture](docs/ARCHITECTURE.md) · [Runtime flow](docs/RUNTIME_FLOW.md) · [Example traces](docs/EXAMPLE_TRACES.md) · [Latency & benchmarks](docs/BENCHMARKS_AND_LATENCY.md) · [Demo checklist](docs/DEMO.md) · [Doc index](docs/README.md)

---

## How To Start

**Requirements:** Python **3.11+**, `bash`, `curl` (for smoke test). Windows: use Git Bash or WSL for the helper scripts.

**Recommended (one terminal):**

```bash
git clone <YOUR_FORK_OR_REMOTE_URL> sales-outbound-bot
cd sales-outbound-bot
chmod +x scripts/*.sh    # once, if your git checkout did not preserve +x
bash scripts/dev.sh      # creates .venv, installs .[dev], copies .env if missing, runs API on :8000
```

**Manual install (any shell):**

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env               # optional
sales-bot-api                      # http://127.0.0.1:8000
```

## How To Verify It Works

Run the two checks below:

```bash
bash scripts/test.sh               # pytest
bash scripts/smoke_test.sh         # API on :8001 + curl (set PORT=… to override)
```

Expected result:

- `scripts/test.sh` passes the pytest suite
- `scripts/smoke_test.sh` starts the API, creates a conversation, advances the graph, reads checkpoint state, and confirms SSE output

CI runs the same checks on **Python 3.11 and 3.12** in [.github/workflows/ci.yml](.github/workflows/ci.yml).

## Final Result

If setup is correct, you end up with:

- a running local API at `http://127.0.0.1:8000`
- a deterministic conversation runtime that can be exercised over HTTP
- persisted thread state and tool traces
- passing local tests and smoke validation
- a repo that is ready to show on GitHub without requiring readers to reverse-engineer the architecture first

---

## Table of contents

1. [System overview](#system-overview)
2. [Architecture](#architecture)
3. [Runtime execution flow](#runtime-execution-flow)
4. [Deterministic graph orchestration](#deterministic-graph-orchestration)
5. [Constrained tool execution](#constrained-tool-execution)
6. [YAML script system](#yaml-script-system)
7. [State management](#state-management)
8. [Memory optimization strategy](#memory-optimization-strategy)
9. [Scalability strategy](#scalability-strategy)
10. [Production deployment](#production-deployment)
11. [HTTP API](#http-api)
12. [Observability hooks](#observability-hooks)
13. [Latency and evaluation benchmarks](#latency-and-evaluation-benchmarks)
14. [Demo readiness](#demo-readiness)
15. [Repository layout](#repository-layout)
16. [Roadmap](#roadmap)
17. [Further reading](#further-reading)
18. [License](#license)

## System overview

| Concern | Approach |
|--------|----------|
| **Control** | Directed graph: each turn runs the same ordered nodes; edges are data-driven only where explicitly declared (bootstrap → user gate). |
| **Policy** | Versioned YAML: nodes, intents, transitions, templates, and per-node tool hooks. |
| **Latency** | Heuristic intent on the hot path; LLM only on `unclear`; no full-transcript prompts for classification. |
| **Side effects** | Tools run only from script-declared hooks at `on_enter` / `on_exit` with timeouts, retries, and typed arguments. |
| **Durability** | Async LangGraph checkpointer (SQLite locally; Postgres-compatible seam). |
| **Streaming** | SSE exposes **per-node** graph updates for evaluation and integration testing without a UI. |

**Stack:** FastAPI · LangGraph · Pydantic · asyncio · SQLite (`aiosqlite`) · optional OpenAI for intent disambiguation.

## Architecture

### Logical view

```mermaid
flowchart TB
  subgraph clients [Callers]
    C1[HTTP / SMS bridge / worker]
  end
  subgraph api [Stateless API tier]
    F[FastAPI]
  end
  subgraph core [Orchestration core]
    CMP[Script compiler]
    LG[Compiled LangGraph]
    N1[bootstrap]
    N2[fill_slots]
    N3[classify_intent]
    N4[apply_transition + tools]
    N5[compose_reply + memory]
    N6[prune_transcript]
    LG --> N1 --> N2 --> N3 --> N4 --> N5 --> N6
  end
  subgraph data [Durable state]
    CP[(Checkpointer: SQLite / Memory)]
  end
  subgraph tools [Side effects]
    TR[Tool runner: timeout + retries]
    REG[Registered tool handlers]
    TR --> REG
  end
  YAML[(scripts/*.yaml)] --> CMP --> LG
  C1 --> F
  F --> LG
  LG --> CP
  N4 --> TR
```

### Physical deployment (typical)

```mermaid
flowchart LR
  LB[Load balancer] --> R1[API replica]
  LB --> R2[API replica]
  R1 --> DB[(Postgres checkpointer)]
  R2 --> DB
  W[Future: worker pool] -.-> Q[(Redis / queue)]
  Q -.-> W
  W -.-> DB
```

Deep dive, ADRs, and extension points: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Runtime execution flow

Each **user turn** (after the opening assistant message) follows the same pipeline:

1. **`bootstrap`** — If there is no assistant opener yet, inject templated opening and set `current_node` to `entry_node`.
2. **Gate** — If the last message is not from the user, end the step (`END`); otherwise continue.
3. **`fill_slots`** — Deterministic extraction (e.g. email regex, time hints) into `slots`.
4. **`classify_intent`** — Map latest user text to one of `allowed_intents` for the **current** node (heuristics first; optional LLM only when `unclear`).
5. **`apply_transition`** — Resolve `transitions[intent]` (or `default`), then run **only** tools declared on the exited/entered nodes for the matching phase (`on_exit` / `on_enter`).
6. **`compose_reply`** — Render the template for the **new** current node; append bounded `memory_turns` and a rolling summary line.
7. **`prune_transcript`** — Drop older LangChain messages via `RemoveMessage` when over `transcript_max_messages`.

More detail: [docs/RUNTIME_FLOW.md](docs/RUNTIME_FLOW.md).

## Deterministic graph orchestration

- **Transitions are rule-based:** the YAML `transitions` map is authoritative. The LLM never returns “next node.”
- **Graph shape is fixed in code** (`graph.py`): reviewers can audit all possible node orderings without reading model weights.
- **Branching** is limited to the bootstrap gate (wait vs continue) and intent maps inside each node—no planner, no tool-chosen jumps.

This design targets **compliance and evals**: given the same script version and intent labels, you get reproducible paths (modulo explicit randomness in tools, which should be mocked in tests).

## Constrained tool execution

- **Registration:** Tools live in a typed registry (`tools/definitions.py`). The **script compiler** rejects unknown tool IDs at load time.
- **Context:** Only tools listed on the **current** YAML node (for the active transition phase) can run—no global tool dump to a model.
- **Execution:** `tools/runner.py` applies per-attempt wall timeouts (thread pool), bounded retries, and structured trace rows appended to `tool_trace`.
- **Schemas:** `tools/schemas.py` holds JSON-shaped metadata for documentation and future constrained tool registration.

## YAML script system

Scripts are **data**, not code: `version`, `entry_node`, and a `nodes` map. Each node defines:

- `allowed_intents` — closed set the classifier must output.
- `transitions` — intent → next node id (compile-time validated).
- `templates` — reply text with `{{slot}}` placeholders.
- `required_slots` — optional hints for extraction.
- `tools` — list of `{ id, when: on_enter | on_exit, params }` with `{{slot}}` interpolation into tool args.

**Example node** (from [`scripts/default_outbound.yaml`](scripts/default_outbound.yaml)):

```yaml
  offer_meeting:
    allowed_intents: [accept_slot, decline, unclear]
    required_slots: [email]
    templates:
      default: "Perfect. What email should I send the invite to?"
    transitions:
      accept_slot: confirm_booking
      decline: polite_exit
      unclear: offer_meeting
      default: offer_meeting
    tools:
      - id: crm_log_touch
        when: on_exit
        params:
          stage: "meeting_offered"
```

## State management

`GraphState` (Pydantic) is the single persisted conversation record (via LangGraph):

| Field | Role |
|-------|------|
| `messages` | LangChain message list (trimmed). |
| `current_node` | Pointer into the YAML script. |
| `slots` | Extracted entities (email, time hints, …). |
| `last_intent` / `last_user_text` / `fast_path` | Last classification audit trail. |
| `tool_trace` | Append-only structured tool outcomes for compliance / replay. |
| `rolling_summary` | Bounded textual audit strip (no model summarization on the hot path). |
| `memory_turns` | Capped `{role, text}` snippets for future context without full transcripts. |
| `script_version` | Script compatibility for migrations. |

## Memory optimization strategy

- **Do not** send the full transcript to the intent classifier; latest user turn only.
- **Rolling summary** — deterministic one-line append per turn (capped by `memory_summary_max_chars`).
- **`memory_turns`** — short snippets (capped pairs via `memory_turn_pairs` and `memory_snippet_max_chars`).
- **`prune_transcript`** — keeps the checkpointer’s `messages` channel near `transcript_max_messages`.

Rationale: [docs/BENCHMARKS_AND_LATENCY.md](docs/BENCHMARKS_AND_LATENCY.md).

## Scalability strategy

- **API replicas are stateless:** session data lives in the checkpointer keyed by `thread_id`.
- **Horizontal scale:** load balancer + **shared** Postgres (or managed) checkpointer instead of local SQLite.
- **Job fan-out:** `scaling/queue.py` — `SessionJobQueue` protocol; in-memory stub today for Redis/Celery-style workers later.
- **Tool I/O:** production integrations should prefer async HTTP with strict timeouts; the runner’s thread pool guards synchronous handlers.

## Production deployment

1. **Build:** `pip install -e .` or a container image from `pyproject.toml`.
2. **Config:** `.env` from [`.env.example`](.env.example); defaults use SQLite under `./data/`.
3. **Run:** `sales-bot-api` (uvicorn `0.0.0.0:8000` in `main:run`).
4. **Health:** `GET /health` for orchestrators.
5. **Data:** mount a persistent volume for `./data` (or your configured checkpoint path).
6. **Secrets:** never commit `.env`; use your platform’s secret store.

## HTTP API

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Liveness. |
| `POST` | `/v1/conversations` | Start thread; returns `thread_id` + opening line. |
| `POST` | `/v1/conversations/{thread_id}/messages` | Append user text; returns assistant `reply` + state slices. |
| `POST` | `/v1/conversations/{thread_id}/messages/stream` | SSE stream of **per-node** updates (`stream_mode=updates`). |
| `GET` | `/v1/conversations/{thread_id}` | Read checkpoint snapshot (messages, slots, traces, memory). |

### Curl examples

`bash scripts/dev.sh` serves on **8000** by default. `bash scripts/smoke_test.sh` uses **8001** so it can run alongside dev (override with `PORT=…`).

`jq` is optional; omit pipes to `jq` if it is not installed.

```bash
BASE=http://127.0.0.1:8000

resp=$(curl -sS -X POST "$BASE/v1/conversations")
echo "$resp" | jq .
THREAD_ID=$(echo "$resp" | jq -r .thread_id)

curl -sS -X POST "$BASE/v1/conversations/$THREAD_ID/messages" \
  -H 'Content-Type: application/json' \
  -d '{"text":"Yes, I have a minute."}' | jq .

curl -sS "$BASE/v1/conversations/$THREAD_ID" | jq .

curl -sSN -X POST "$BASE/v1/conversations/$THREAD_ID/messages/stream" \
  -H 'Content-Type: application/json' \
  -d '{"text":"Sure, go ahead."}'
```

More traces: [docs/EXAMPLE_TRACES.md](docs/EXAMPLE_TRACES.md).

### Optional LLM intent path

```bash
pip install -e ".[llm]"
# Set OPENAI_API_KEY in .env — see .env.example
```

## Observability hooks

- **Logging:** `logging_config.py` — text or JSON lines (`SALES_BOT_LOG_JSON=true`).
- **Tool spans:** `observability/hooks.py` — `ToolSpanHooks` base class for LangSmith / OpenTelemetry.
- **Startup:** API logs checkpoint backend and script path on boot.

`SALES_BOT_LANGSMITH_TRACING` is reserved for wiring from settings.

## Latency and evaluation benchmarks

- **Hot path:** heuristic intent avoids extra RPCs.
- **Cold path:** one short LLM call when `unclear`, closed label set.
- **Tools:** bounded time and retries.

Methodology and SLO discussion: [docs/BENCHMARKS_AND_LATENCY.md](docs/BENCHMARKS_AND_LATENCY.md).

## Demo readiness

Checklist and narrative: [docs/DEMO.md](docs/DEMO.md).

## Repository layout

| Path | Purpose |
|------|---------|
| [`scripts/`](scripts/) | Campaign YAML + `dev.sh` / `test.sh` / `smoke_test.sh`. |
| [`src/sales_outbound_bot/graph.py`](src/sales_outbound_bot/graph.py) | LangGraph wiring + script load/compile. |
| [`src/sales_outbound_bot/runtime/pipeline.py`](src/sales_outbound_bot/runtime/pipeline.py) | Node implementations. |
| [`src/sales_outbound_bot/script/`](src/sales_outbound_bot/script/) | Pydantic models + compiler. |
| [`src/sales_outbound_bot/tools/`](src/sales_outbound_bot/tools/) | Handlers, runner, JSON schemas. |
| [`src/sales_outbound_bot/persistence/`](src/sales_outbound_bot/persistence/) | Async checkpointer factory. |
| [`src/sales_outbound_bot/scaling/`](src/sales_outbound_bot/scaling/) | Queue protocol + stub. |
| [`src/sales_outbound_bot/observability/`](src/sales_outbound_bot/observability/) | Trace/metric hooks. |
| [`tests/`](tests/) | Flow + compiler tests. |
| [`docs/`](docs/) | Architecture, traces, latency, demo. |

## Roadmap

| Phase | Focus |
|-------|--------|
| **Now** | SQLite + async API; compiler; tool guardrails; docs for infra review. |
| **Next** | Postgres checkpointer; Redis-backed queue; real CRM/scheduler HTTP tools. |
| **Then** | LangSmith or OTEL behind `ToolSpanHooks`; canary by `script_version`. |
| **Non-goals** | Telephony in-repo, auth UI, analytics dashboards, multi-agent planners. |

## Further reading

| Document | Contents |
|----------|----------|
| [docs/README.md](docs/README.md) | Documentation index |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, boundaries, ADRs |
| [docs/RUNTIME_FLOW.md](docs/RUNTIME_FLOW.md) | Turn-by-turn execution |
| [docs/EXAMPLE_TRACES.md](docs/EXAMPLE_TRACES.md) | Sample API / state traces |
| [docs/BENCHMARKS_AND_LATENCY.md](docs/BENCHMARKS_AND_LATENCY.md) | Latency design + eval methodology |
| [docs/DEMO.md](docs/DEMO.md) | Demo checklist |

## License

Package metadata is in [`pyproject.toml`](pyproject.toml). Add a root **`LICENSE`** file when you open-source or distribute the package. Treat [`scripts/default_outbound.yaml`](scripts/default_outbound.yaml) as a **policy artifact** under the same change control as code.
