# Demo readiness

Use this checklist so a **15-minute infra review** or **customer pilot** feels deliberate, not improvised.

## Pre-flight (5 minutes)

- [ ] From repo root: `chmod +x scripts/*.sh` if needed (some git clients drop executable bits).
- [ ] **Option A:** `bash scripts/dev.sh` (creates `.venv`, installs `.[dev]`, copies `.env` if missing, serves on **:8000**).
- [ ] **Option B:** `python3 -m venv .venv && source .venv/bin/activate` then `pip install -e ".[dev]"` and `sales-bot-api`.
- [ ] `curl -s http://127.0.0.1:8000/health` returns `{"status":"ok"}` when the API is up.
- [ ] Optional regression: `bash scripts/smoke_test.sh` (starts API on **:8001** by default so it can run beside dev).
- [ ] Terminal width ≥ 100 cols for `jq` output.

## Narrative arc (10 minutes)

1. **Positioning (30 s):** “Deterministic orchestration runtime — YAML owns policy; graph owns procedure; LLM is optional intent assist only.”
2. **Show policy (1 min):** Open `scripts/default_outbound.yaml` — point to `allowed_intents` + `transitions` on `intro` and `offer_meeting`.
3. **Live API (3 min):** Run curls from [README.md](../README.md#curl-examples) — create thread, send “yes”, show `current_node` and `fast_path`.
4. **Auditability (2 min):** `GET /v1/conversations/{id}` — scroll `tool_trace` after a path that books a meeting.
5. **Streaming (2 min):** SSE endpoint — explain each `node_completed` event as an observability hook for evals.
6. **Scale story (1 min):** Stateless replicas + shared checkpointer + future Redis queue (no code walk required).

## Backup slides (if asked)

- **Architecture:** diagram in root `README.md`.
- **Latency story:** [BENCHMARKS_AND_LATENCY.md](BENCHMARKS_AND_LATENCY.md).
- **Traces:** [EXAMPLE_TRACES.md](EXAMPLE_TRACES.md).

## What *not* to claim

- Do not imply Twilio or voice is bundled.
- Do not imply autonomous goal-seeking beyond the YAML script.
- Do not promise specific millisecond latencies without your own benchmarks.

## Optional “wow” (if network allowed)

Enable the LLM extra and show `fast_path: false` only on an ambiguous utterance you craft — proves the **constrained** model path.
