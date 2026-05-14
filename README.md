# Sales Outbound Orchestration Runtime

**A deterministic, low-latency conversational orchestration runtime for outbound sales automation.**

This repository is a **constrained conversational execution engine**: business policy lives in a **compiled YAML state machine** and a **fixed LangGraph topology**. An optional **small-model LLM** may label user *intent* when keyword routing is ambiguous; it does **not** choose graph transitions, invoke tools, or rewrite the script. The result is closer to **production AI infrastructure** (auditable control flow, bounded side effects) than to an open-ended “AI chatbot” or autonomous agent demo.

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

---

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

---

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

---

## Runtime execution flow

Each **user turn** (after the opening assistant message) follows the same pipeline:

1. **`bootstrap`** — If there is no assistant opener yet, inject templated opening and set `current_node` to `entry_node`.
2. **Gate** — If the last message is not from the user, end the step (`END`); otherwise continue.
3. **`fill_slots`** — Deterministic extraction (e.g. email regex, time hints) into `slots`.
4. **`classify_intent`** — Map latest user text to one of `allowed_intents` for the **current** node (heuristics first; optional LLM only when `unclear`).
5. **`apply_transition`** — Resolve `transitions[intent]` (or `default`), then run **only** tools declared on the exited/entered nodes for the matching phase (`on_exit` / `on_enter`).
6. **`compose_reply`** — Render the template for the **new** current node; append bounded `memory_turns` and a rolling summary line.
7. **`prune_transcript`** — Drop older LangChain messages via `RemoveMessage` when over `transcript_max_messages`.

Step-by-step diagrams and invariants: [docs/RUNTIME_FLOW.md](docs/RUNTIME_FLOW.md).

---

## Deterministic graph orchestration

- **Transitions are rule-based:** the YAML `transitions` map is authoritative. The LLM never returns “next node.”
- **Graph shape is fixed in code** (`graph.py`): reviewers can audit all possible node orderings without reading model weights.
- **Branching** is limited to the bootstrap gate (wait vs continue) and intent maps inside each node—no planner, no tool-chosen jumps.

This design targets **compliance and evals**: given the same script version and intent labels, you get reproducible paths (modulo explicit randomness in tools, which should be mocked in tests).

---

## Constrained tool execution

- **Registration:** Tools exist in a small typed registry (`tools/definitions.py`). The **script compiler** rejects unknown tool IDs at load time.
- **Context:** Only tools listed on the **current** YAML node (for the active transition phase) can run—no global tool dump to a model.
- **Execution:** `tools/runner.py` applies per-attempt wall timeouts (thread pool), bounded retries, and structured trace rows appended to `tool_trace`.
- **Schemas:** `tools/schemas.py` holds JSON-shaped metadata for documentation and for future constrained tool registration without changing runtime semantics today.

---

## YAML script system

Scripts are **data**, not code: `version`, `entry_node`, and a `nodes` map. Each node defines:

- `allowed_intents` — closed set the classifier must output.
- `transitions` — intent → next node id (compile-time validated).
- `templates` — reply text with `{{slot}}` placeholders.
- `required_slots` — optional hints for extraction.
- `tools` — list of `{ id, when: on_enter | on_exit, params }` with `{{slot}}` interpolation into tool args.

**Example node** (from `scripts/default_outbound.yaml` — meeting offer with CRM touch on exit):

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

---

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

---

## Memory optimization strategy

- **Do not** send the full transcript to the intent classifier; latest user turn (+ optional compact hints) only.
- **Rolling summary** is updated with a deterministic one-line append per turn (capped by `memory_summary_max_chars`).
- **`memory_turns`** stores short snippets (capped pairs via `memory_turn_pairs` and `memory_snippet_max_chars`).
- **`prune_transcript`** keeps the checkpointer’s `messages` channel near `transcript_max_messages` to control checkpoint size and replay cost.

Rationale and suggested eval metrics: [docs/BENCHMARKS_AND_LATENCY.md](docs/BENCHMARKS_AND_LATENCY.md).

---

## Scalability strategy

- **API replicas are stateless:** all session data lives in the checkpointer keyed by `thread_id` (`configurable` in LangGraph).
- **Horizontal scale:** add replicas behind a load balancer; use a **shared** Postgres (or managed) checkpointer instead of local SQLite.
- **Job fan-out:** `scaling/queue.py` defines a `SessionJobQueue` protocol; the in-memory implementation is a placeholder for Redis Streams / Celery / internal job bus—graph code stays unchanged.
- **Tool I/O:** real integrations should be async HTTP clients with strict timeouts; the runner’s thread pool is a guardrail for synchronous handlers today.

---

## Production deployment

1. **Build:** `pip install -e .` (or bake a container from the same `pyproject.toml`).
2. **Config:** copy `.env.example` → `.env`; set `SALES_BOT_CHECKPOINT_BACKEND=sqlite` or swap to Postgres saver in `persistence/checkpointer.py` when ready.
3. **Run:** `sales-bot-api` (uvicorn on `0.0.0.0:8000` by default in `main:run`).
4. **Health:** `GET /health` for orchestrators.
5. **Data:** default SQLite path under `./data/` (gitignored pattern for `*.sqlite3`); ensure persistent volume in K8s/ECS.
6. **Secrets:** never commit `.env`; use platform secret stores for API keys.

---

## HTTP API

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Liveness. |
| `POST` | `/v1/conversations` | Start thread; returns `thread_id` + opening line. |
| `POST` | `/v1/conversations/{thread_id}/messages` | Append user text; returns assistant `reply` + state slices. |
| `POST` | `/v1/conversations/{thread_id}/messages/stream` | SSE stream of **per-node** updates (`stream_mode=updates`). |
| `GET` | `/v1/conversations/{thread_id}` | Read checkpoint snapshot (messages, slots, traces, memory). |

### Curl examples

```bash
# From repository root, with venv activated and API running:
BASE=http://127.0.0.1:8000

# 1) Start a session
resp=$(curl -sS -X POST "$BASE/v1/conversations")
echo "$resp" | jq .
THREAD_ID=$(echo "$resp" | jq -r .thread_id)

# 2) First user reply (after reading opening from step 1)
curl -sS -X POST "$BASE/v1/conversations/$THREAD_ID/messages" \
  -H 'Content-Type: application/json' \
  -d '{"text":"Yes, I have a minute."}' | jq .

# 3) Inspect durable state
curl -sS "$BASE/v1/conversations/$THREAD_ID" | jq .

# 4) SSE (Ctrl+C to stop)
curl -sSN -X POST "$BASE/v1/conversations/$THREAD_ID/messages/stream" \
  -H 'Content-Type: application/json' \
  -d '{"text":"Sure, go ahead."}'
```

Sample transcripts (for eval notebooks or review packets): [docs/EXAMPLE_TRACES.md](docs/EXAMPLE_TRACES.md).

---

## Observability hooks

- **Logging:** `logging_config.py` — text or single-line JSON (`SALES_BOT_LOG_JSON=true`); use log aggregation in prod.
- **Tool spans:** `observability/hooks.py` — `ToolSpanHooks` no-op base class; implement to emit OpenTelemetry, LangSmith runs, or internal metrics without changing graph nodes.
- **Startup metadata:** API logs checkpoint backend and script path on boot.

`SALES_BOT_LANGSMITH_TRACING` is reserved to toggle vendor wiring from settings once connected.

---

## Latency and evaluation benchmarks

This service is **optimized for predictable tail latency** over raw model cleverness:

- **Hot path:** regex/heuristic intent avoids network round-trips.
- **Cold path:** single short LLM call only when `unclear`, with a one-line prompt and a closed label set.
- **Tools:** bounded time and retries prevent hung workers from stalling the graph.

Concrete measurement methodology, suggested benchmarks, and SLO examples: [docs/BENCHMARKS_AND_LATENCY.md](docs/BENCHMARKS_AND_LATENCY.md).

---

## Demo readiness

Checklist, script, and “what to show” order: [docs/DEMO.md](docs/DEMO.md).

---

## Repository layout

| Path | Purpose |
|------|---------|
| `scripts/` | Campaign YAML (source of truth for dialogue policy). |
| `src/sales_outbound_bot/graph.py` | LangGraph wiring + script load/compile entry. |
| `src/sales_outbound_bot/runtime/pipeline.py` | Node implementations (keep orchestration readable). |
| `src/sales_outbound_bot/script/` | Pydantic models + compiler. |
| `src/sales_outbound_bot/tools/` | Handlers, runner, JSON schemas. |
| `src/sales_outbound_bot/persistence/` | Async checkpointer factory. |
| `src/sales_outbound_bot/scaling/` | Queue protocol + stub. |
| `src/sales_outbound_bot/observability/` | Hooks for traces/metrics. |
| `tests/` | Flow + compiler regression tests. |
| `docs/` | Architecture, traces, latency, demo guide. |

---

## Roadmap

| Phase | Focus |
|-------|--------|
| **Now** | SQLite + async API; compiler; tool guardrails; documentation for infra review. |
| **Next** | Postgres checkpointer; Redis-backed `SessionJobQueue`; real CRM/scheduler HTTP tools with async clients. |
| **Then** | LangSmith (or OTEL) implementation behind `ToolSpanHooks`; canary deployments per `script_version`. |
| **Explicit non-goals** | No telephony in-repo, no auth UI, no analytics dashboards, no multi-agent planners. |

---

## Quick start

```bash
cd /path/to/this/repo
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
cp .env.example .env        # optional: configure keys and paths
sales-bot-api               # serves http://127.0.0.1:8000
```

Optional LLM intent path:

```bash
pip install -e ".[llm]"
# Set OPENAI_API_KEY in .env (see .env.example)
```

Run tests:

```bash
pip install -e ".[dev]"
pytest -q
```

---

## Further reading

| Document | Contents |
|----------|----------|
| [docs/README.md](docs/README.md) | Documentation index |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, boundaries, ADRs |
| [docs/RUNTIME_FLOW.md](docs/RUNTIME_FLOW.md) | Turn-by-turn execution |
| [docs/EXAMPLE_TRACES.md](docs/EXAMPLE_TRACES.md) | Sample API / state traces |
| [docs/BENCHMARKS_AND_LATENCY.md](docs/BENCHMARKS_AND_LATENCY.md) | Latency design + eval methodology |
| [docs/DEMO.md](docs/DEMO.md) | Demo checklist |

---

## License and contributions

Project metadata lives in `pyproject.toml`. For internal infra review, treat `scripts/default_outbound.yaml` as the **policy artifact** under change control alongside application code.
