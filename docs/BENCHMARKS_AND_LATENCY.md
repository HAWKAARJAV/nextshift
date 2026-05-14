# Benchmarks and latency design

This document explains **how to evaluate** the runtime and **why** design choices were made—without claiming numbers measured from your hardware.

## Design goals (ordered)

1. **Predictable tail latency** for a single user turn (p95/p99 friendly).
2. **Minimal network hops** on the common path.
3. **Bounded context** to any optional model call.
4. **Bounded side-effect duration** (tools).

## Hot path vs cold path

| Path | When | Dominant costs |
|------|------|------------------|
| **Hot** | Heuristic intent is confident | In-process string ops + template render + checkpoint write |
| **Cold** | `unclear` and `OPENAI_API_KEY` set + `llm` extra installed | One short chat completion to a small model |

**Rationale:** Most outbound flows spike on a small set of utterances (“yes”, “not interested”, “call me back”). Keyword/heuristic routing avoids an RPC for those.

## What to benchmark (recommended harness)

Use a load generator (e.g. `hey`, `k6`, or Locust) against:

- `POST /v1/conversations` (cold start per session),
- `POST /v1/conversations/{id}/messages` (steady-state turn),
- Optional: SSE endpoint to measure **per-node** spread.

**Report:**

- p50 / p95 / p99 **end-to-end** latency per endpoint.
- Throughput (RPS) at fixed concurrency (e.g. 50, 200 parallel `thread_id`s).
- Checkpoint file growth (SQLite) or DB write rate (Postgres).

## SLO sketch (starter values — tune to product)

| Metric | Dev SQLite | Prod (illustrative) |
|--------|------------|---------------------|
| Turn p99 | < 300 ms excluding tool I/O | < 500 ms excluding external CRM |
| Tool timeout | 5 s default | Match slowest SLA of dependency |
| Checkpoint write | Included in turn | Use fast disk / remote DB |

These are **targets for discussion**, not guarantees.

## Memory and checkpoint cost

- **`transcript_max_messages`:** caps LangChain message list length → smaller checkpoints, faster serde.
- **`memory_turn_pairs` / snippet caps:** keep auxiliary fields small for future “compact context” features.
- **`rolling_summary`:** O(1) append per turn with a string tail trim — suitable for audit logs, not for model conditioning today.

## LLM token economics

When enabled, the classifier prompt is intentionally tiny:

- closed label set,
- single user turn,
- no transcript.

**Evaluation idea:** compare **cost per 1k sessions** with LLM disabled vs enabled only on `unclear` traffic (measure `fast_path: false` rate from API responses).

## Anti-patterns this stack avoids

- Dumping full message history into the model each turn.
- Letting the model emit arbitrary JSON for routing.
- Unbounded synchronous tool calls on the event loop (runner uses bounded thread pool waits).

## Future work (measurement, not code here)

- OpenTelemetry spans: `http_request` → each graph node → each tool.
- LangSmith project keyed by `script_version` and deployment environment.
