# Architecture

This document supports **runtime architecture and orchestration-system reviews**: boundaries, trust model, and extension seams without re-stating every line of code.

## Positioning

This codebase is a **deterministic graph-based interaction runtime** with **constrained conversational execution**. It is intentionally **not** framed as:

- an open-ended chat system,
- a LangChain tutorial,
- or a planning-driven autonomous runtime.

The **policy artifact** is the YAML script; the **execution artifact** is the compiled LangGraph. Optional LLM usage is a **classifier assist**, not a controller.

## Major components

| Component | Responsibility | Stable interface |
|-----------|----------------|------------------|
| **FastAPI (`main.py`)** | HTTP, SSE, request/response models, lifespan wiring | REST paths under `/v1/` |
| **Graph (`graph.py`)** | Topology only: node order and bootstrap gate | `build_graph(compiled, settings)` |
| **Compiler (`script/compiler.py`)** | Validate structure + tool references before runtime | `load_and_compile_script` |
| **Pipeline (`runtime/pipeline.py`)** | Pure step functions over `GraphState` | Node names match graph |
| **State (`state.py`)** | Typed persisted fields | `GraphState` Pydantic model |
| **Tools (`tools/`)** | Side effects + JSON schema metadata + runner | `TOOL_REGISTRY`, `execute_tool` |
| **Persistence (`persistence/`)** | Async checkpointer lifecycle | `build_async_checkpointer` |
| **Scaling (`scaling/`)** | Queue abstraction for future workers | `SessionJobQueue` protocol |
| **Observability (`observability/`)** | Trace/metric extension points | `ToolSpanHooks` |

## Trust boundaries

```mermaid
flowchart TB
  subgraph trusted [Trusted: your org]
    YAML[YAML script + version control]
    CODE[Python graph + compiler + tools]
  end
  subgraph bounded [Bounded external calls]
    LLM[Optional LLM: label only]
    EXT[CRM / calendar HTTP — future]
  end
  subgraph untrusted [Untrusted: end user]
    USER[User text]
  end
  USER -->|HTTP| API[FastAPI]
  API --> CODE
  YAML --> CODE
  CODE -->|closed intent set| LLM
  CODE --> EXT
```

**Invariant:** User text never directly selects tools or next nodes. It is mapped to `allowed_intents` (heuristic or LLM), then **YAML** selects the transition.

## Architectural decision records (ADRs)

### ADR-001: YAML owns transitions; code owns topology

**Context:** Teams need auditability and diff-friendly policy changes.

**Decision:** Transitions live in YAML; Python only encodes the **pipeline** order (fill → classify → apply → reply → prune).

**Consequence:** Adding a new dialogue “shape” is usually YAML-only. Changing turn order requires a code change (intentionally rare).

### ADR-002: LLM is not a planner

**Context:** LLM-driven routing is hard to test and tends to drift.

**Decision:** LLM output is restricted to **one token** from `allowed_intents` when enabled; graph edges do not read free-form model text.

**Consequence:** Lower ceiling on “creative” dialogue, higher ceiling on compliance and regression tests.

### ADR-003: Tools are script-gated and registry-validated

**Context:** Unconstrained tool exposure is the primary production foot-gun in agent stacks.

**Decision:** Compiler checks tool IDs; runtime only executes tools attached to the active nodes/phases.

**Consequence:** New tools require registry entry + YAML reference + tests.

### ADR-004: Async checkpointer + stateless API

**Context:** Horizontal scale requires out-of-process session state.

**Decision:** LangGraph checkpointer is the source of truth; API processes hold no per-thread in-memory state.

**Consequence:** SQLite is for dev/single-node; production should use a shared remote checkpointer.

## Extension seams (approved directions)

1. **Postgres checkpointer** — implement inside `persistence/checkpointer.py` using the same async context pattern.
2. **Redis queue** — implement `SessionJobQueue` and a thin worker that calls `graph.ainvoke` with the same `thread_id`.
3. **Observability** — subclass `ToolSpanHooks` and optionally wrap `ainvoke` with OpenTelemetry spans.
4. **Campaign packs** — multiple YAML files selected by tenant/env without changing graph topology.

## Out of scope (explicit)

- In-repo telephony (Twilio, SIP, media servers).
- Authentication / tenancy middleware (integrate at gateway).
- Analytics dashboards and BI pipelines.
- Multi-agent debate / planner / tool-chaining “framework demos.”

## Related documents

- [RUNTIME_FLOW.md](RUNTIME_FLOW.md)
- [BENCHMARKS_AND_LATENCY.md](BENCHMARKS_AND_LATENCY.md)
