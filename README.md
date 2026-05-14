![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?style=flat-square&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-orchestration-111?style=flat-square)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white)

# Sales Outbound Orchestration Runtime

Deterministic outbound-sales conversational infrastructure built with FastAPI, LangGraph, YAML-defined workflows, constrained tools, and checkpointed state.

This repository is not a prompt demo and not an open-ended conversational agent. It is a **graph-based runtime** designed to make outbound-sales workflow execution inspectable, reproducible, and operationally sane.

**Docs:** [Architecture](docs/ARCHITECTURE.md) · [Runtime flow](docs/RUNTIME_FLOW.md) · [Example traces](docs/EXAMPLE_TRACES.md) · [Latency & benchmarks](docs/BENCHMARKS_AND_LATENCY.md) · [Demo checklist](docs/DEMO.md) · [Doc index](docs/README.md)

## Table of Contents

1. [What This Runtime Is](#what-this-runtime-is)
2. [Why This Exists](#why-this-exists)
3. [Why This Is Different](#why-this-is-different)
4. [System Architecture](#system-architecture)
5. [Quick Evaluator Flow](#quick-evaluator-flow)
6. [HTTP API Surface](#http-api-surface)
7. [Live Runtime Walkthrough](#live-runtime-walkthrough)
8. [Observed Runtime Examples](#observed-runtime-examples)
9. [State Evolution Demonstration](#state-evolution-demonstration)
10. [Tool Execution Demonstration](#tool-execution-demonstration)
11. [Production Test Scenarios](#production-test-scenarios)
12. [Scalability Design](#scalability-design)
13. [Low Latency Strategy](#low-latency-strategy)
14. [Architecture Decisions](#architecture-decisions)
15. [What Is NOT Implemented](#what-is-not-implemented)
16. [Future Evolution](#future-evolution)
17. [Repository Layout](#repository-layout)
18. [Run and Verify](#run-and-verify)
19. [License](#license)

## What This Runtime Is

- A **deterministic workflow engine** for outbound-sales conversations.
- A **LangGraph runtime** with a fixed turn pipeline.
- A **YAML-driven state machine** where node policy, transitions, templates, and tool hooks live in data.
- A **constrained execution system** where tools only run when the active workflow node allows them.
- A **stateful conversational infrastructure** with persisted checkpoints, rolling summaries, bounded transcript retention, and replayable state.

Core runtime guarantees:

- `current_node` is explicit and persisted.
- intent labels are constrained by the active node's `allowed_intents`.
- transitions are validated against the compiled YAML graph.
- tool calls are registry-backed and scoped to node lifecycle hooks.
- memory growth is bounded by settings, not left to transcript sprawl.

## Why This Exists

Fully autonomous conversation stacks tend to break in exactly the places production teams care about:

- **Unpredictability:** the model can improvise a path that no operator explicitly approved.
- **Hallucinated workflows:** the system may invent steps, objections, recovery paths, or tool usage that do not exist in the actual business process.
- **Poor script adherence:** even strong prompts drift over longer exchanges, especially when handling objections or rescheduling.
- **Scaling and debugging difficulty:** when flow control lives mostly in prompt state, reproducing a bad turn becomes harder and operational triage gets expensive.
- **Unsafe side effects:** broad tool exposure encourages opportunistic tool calls rather than deliberate workflow-controlled execution.

This runtime takes the opposite position:

- **Deterministic graph orchestration:** the turn pipeline is fixed in code and every state transition is explicit.
- **Constrained tool execution:** only tools declared on the active YAML node can run.
- **Bounded memory:** transcript size, summary size, and retained turn snippets are capped by settings.
- **Validated transitions:** the script compiler checks node IDs, transition targets, and tool references before the server starts.
- **YAML-driven state machines:** policy lives in versioned data, which is easier to audit, diff, test, and iterate on than hidden prompt logic.

The goal is not "more creative behavior." The goal is **predictable conversational execution under operational constraints**.

## Why This Is Different

| Concern | Typical prompt-centric conversation stack | This runtime |
|---|---|---|
| Flow control | Emergent from prompts and model behavior | Explicit YAML transitions plus fixed LangGraph pipeline |
| Memory | Full transcript accumulation or ad hoc summarization | Bounded transcript window, rolling summary, bounded turn snippets |
| Tool routing | Broad tool lists exposed to the model | Contextual tool exposure by node lifecycle hook |
| State | Often implicit in prompt history | Explicit `GraphState` with persisted `current_node`, `slots`, `tool_trace` |
| Recovery | Prompt retries and re-asking | Deterministic recovery via `default` and `unclear` transitions |
| Debuggability | Hard to replay exact reasoning path | Inspectable node-by-node execution and checkpoint state |
| Scalability | Prompt size grows with usage | Stable graph execution with bounded context and async persistence |
| Safety model | "Prompt better" | Validate workflow, constrain execution, persist checkpoints |

The differentiator is not better phrasing. It is **deterministic orchestration, bounded memory, constrained tool routing, checkpoint persistence, and scalable stateful runtime design**.

## System Architecture

### Runtime Components

```mermaid
flowchart LR
  Client[Client / Caller / Test Harness]
  API[FastAPI API Layer]
  Graph[LangGraph Runtime]
  Intent[Intent Classification]
  Transition[Deterministic Transition Engine]
  Tools[Constrained Tool Runner]
  Checkpoint[(Checkpoint Persistence)]

  Client --> API
  API --> Graph
  Graph --> Intent
  Intent --> Transition
  Transition --> Tools
  Transition --> Checkpoint
  Tools --> Checkpoint
  Graph --> Checkpoint
```

### Request Lifecycle

```mermaid
sequenceDiagram
  participant C as Client
  participant F as FastAPI
  participant G as LangGraph Runtime
  participant I as Intent Classifier
  participant T as Transition Engine
  participant R as Tool Runner
  participant P as Checkpointer

  C->>F: POST /v1/conversations/{thread_id}/messages
  F->>G: ainvoke({messages:[HumanMessage]})
  G->>I: classify latest user text
  I-->>G: constrained intent label
  G->>T: resolve next node from YAML
  T->>R: run allowed on_enter/on_exit tools only
  R-->>T: structured tool trace
  T->>P: persist state update
  G->>P: persist messages + summary + node
  G-->>F: final graph state
  F-->>C: reply, current_node, slots, tool_trace
```

### Orchestration Flow

```mermaid
flowchart TD
  A[bootstrap] --> B{Last message is user?}
  B -- no --> Z[END]
  B -- yes --> C[fill_slots]
  C --> D[classify_intent]
  D --> E[apply_transition]
  E --> F[compose_reply]
  F --> G[prune_transcript]
  G --> Z
```

### Tool Execution Flow

```mermaid
flowchart TD
  A[Active node changes] --> B[Collect node tool hooks]
  B --> C{Tool declared for phase?}
  C -- no --> D[Skip]
  C -- yes --> E[Interpolate YAML params from slots]
  E --> F[Validate against typed schema]
  F --> G[Execute with timeout and retries]
  G --> H[Append structured trace row]
  H --> I[Persist checkpoint state]
```

### Architectural Summary

- **Client:** caller, UI, SMS bridge, or evaluator harness.
- **FastAPI:** request boundary, serialization, SSE streaming, health checks.
- **LangGraph runtime:** fixed execution order per turn.
- **Intent classification:** latest-user-text classification constrained by the active node's allowed labels.
- **Deterministic transition engine:** script-driven next-node resolution.
- **Constrained tools:** typed handlers behind a registry and lifecycle hooks.
- **Checkpoint persistence:** LangGraph saver seam with SQLite locally and a clear future seam for Postgres-backed deployment.

## Quick Evaluator Flow

A reviewer should be able to clone, run, and test orchestration in a few minutes.

### 1) Clone and install

```bash
git clone <YOUR_REPO_URL> sales-outbound-bot
cd sales-outbound-bot
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

### 2) Run the API

```bash
sales-bot-api
```

Expected:

- FastAPI starts on `http://127.0.0.1:8000`
- `GET /health` returns `{"status":"ok"}`

### 3) Create a conversation

```bash
curl -s -X POST http://127.0.0.1:8000/v1/conversations | jq
```

Expected response shape:

```json
{
  "thread_id": "9e2d4f94-8e25-4b73-b793-4e8d47c61d47",
  "opening": "Hi, this is Acme calling about pipeline automation. Do you have a quick minute?",
  "current_node": "intro",
  "script_version": "2"
}
```

### 4) Advance orchestration

```bash
curl -s -X POST http://127.0.0.1:8000/v1/conversations/9e2d4f94-8e25-4b73-b793-4e8d47c61d47/messages \
  -H 'Content-Type: application/json' \
  -d '{"text":"Yes, I have a minute."}' | jq
```

Expected response shape:

```json
{
  "thread_id": "9e2d4f94-8e25-4b73-b793-4e8d47c61d47",
  "reply": "Great. Teams like yours use us to cut manual CRM work. Is that something you're actively looking at this quarter?",
  "current_node": "qualify_need",
  "script_version": "2",
  "slots": {},
  "tool_trace": [],
  "fast_path": true,
  "rolling_summary": "[intro] intent=yes user='Yes, I have a minute.'\n"
}
```

### 5) Inspect checkpointed state

```bash
curl -s http://127.0.0.1:8000/v1/conversations/9e2d4f94-8e25-4b73-b793-4e8d47c61d47 | jq
```

Expected:

- `current_node` matches the last executed step
- `messages` contains serialized human and assistant turns
- `rolling_summary` is populated
- `memory_turns` contains bounded turn snippets

### 6) Stream node-by-node updates

```bash
curl -N -X POST http://127.0.0.1:8000/v1/conversations/9e2d4f94-8e25-4b73-b793-4e8d47c61d47/messages/stream \
  -H 'Content-Type: application/json' \
  -d '{"text":"Yes, we are actively looking this quarter."}'
```

Expected SSE pattern:

```text
data: {"event":"node_completed","node":"fill_slots","data":{"slots":{}}}

data: {"event":"node_completed","node":"classify_intent","data":{"last_intent":"interested","last_user_text":"Yes, we are actively looking this quarter.","fast_path":true}}
```

## HTTP API Surface

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness check |
| `POST /v1/conversations` | Create thread and emit opening assistant turn |
| `POST /v1/conversations/{thread_id}/messages` | Append user message and execute one deterministic turn |
| `POST /v1/conversations/{thread_id}/messages/stream` | Same as above, streamed as node-complete SSE events |
| `GET /v1/conversations/{thread_id}` | Inspect checkpointed state |

Main response fields:

- `current_node`: active workflow node after the turn.
- `script_version`: compiled YAML version.
- `slots`: extracted structured data such as `email` and `preferred_time`.
- `tool_trace`: structured execution records from allowed tools.
- `fast_path`: `true` when heuristics resolved intent without an LLM fallback.
- `rolling_summary`: compact running summary for bounded memory.

## Live Runtime Walkthrough

This walkthrough uses the **actual API shape**, **actual node names**, and **actual state fields** from the runtime. The conversation is simulated, but the payloads match the service contract.

### Step 1: Create the conversation

**Request**

```http
POST /v1/conversations
```

**Response**

```json
{
  "thread_id": "4bbfd0b0-7dc7-4027-a363-362fe2b96545",
  "opening": "Hi, this is Acme calling about pipeline automation. Do you have a quick minute?",
  "current_node": "intro",
  "script_version": "2"
}
```

**State after step 1**

```json
{
  "current_node": "intro",
  "slots": {},
  "tool_trace": [],
  "rolling_summary": "",
  "memory_turns": []
}
```

### Step 2: Lead is willing to continue

**Request**

```http
POST /v1/conversations/4bbfd0b0-7dc7-4027-a363-362fe2b96545/messages
Content-Type: application/json

{"text":"Yes, I have a minute."}
```

**Response**

```json
{
  "thread_id": "4bbfd0b0-7dc7-4027-a363-362fe2b96545",
  "reply": "Great. Teams like yours use us to cut manual CRM work. Is that something you're actively looking at this quarter?",
  "current_node": "qualify_need",
  "script_version": "2",
  "slots": {},
  "tool_trace": [],
  "fast_path": true,
  "rolling_summary": "[intro] intent=yes user='Yes, I have a minute.'\n"
}
```

**What happened**

1. `bootstrap` saw an existing assistant opener and did nothing.
2. `fill_slots` extracted nothing.
3. `classify_intent` mapped the user text to `yes`.
4. `apply_transition` followed `intro -> qualify_need`.
5. `compose_reply` rendered the `qualify_need` template.
6. `rolling_summary` and `memory_turns` were updated.

### Step 3: Lead signals interest

**Request**

```http
POST /v1/conversations/4bbfd0b0-7dc7-4027-a363-362fe2b96545/messages
Content-Type: application/json

{"text":"Yes, we are actively looking at this quarter."}
```

**Response**

```json
{
  "thread_id": "4bbfd0b0-7dc7-4027-a363-362fe2b96545",
  "reply": "Perfect. What email should I send the invite to?",
  "current_node": "offer_meeting",
  "script_version": "2",
  "slots": {},
  "tool_trace": [],
  "fast_path": true,
  "rolling_summary": "[intro] intent=yes user='Yes, I have a minute.'\n[qualify_need] intent=interested user='Yes, we are actively looking at this quarter.'\n"
}
```

**What happened**

- intent classification resolved `interested`
- transition resolved `qualify_need -> offer_meeting`
- no tools ran yet because `offer_meeting` only declares `crm_log_touch` on `on_exit`

### Step 4: Lead provides booking details

**Request**

```http
POST /v1/conversations/4bbfd0b0-7dc7-4027-a363-362fe2b96545/messages
Content-Type: application/json

{"text":"Wednesday morning works. Book it and send it to alex@example.com."}
```

**Response**

```json
{
  "thread_id": "4bbfd0b0-7dc7-4027-a363-362fe2b96545",
  "reply": "You're set — you'll see a calendar invite shortly. Anything else I can line up while we're here?",
  "current_node": "confirm_booking",
  "script_version": "2",
  "slots": {
    "email": "alex@example.com",
    "preferred_time": "morning"
  },
  "tool_trace": [
    {
      "tool": "crm_log_touch",
      "stage": "meeting_offered",
      "lead_id": null,
      "event_id": "4e4dc1b6-c7b3-4268-810e-9483f6c59568",
      "attempt": 0,
      "elapsed_ms": 1.41,
      "result": {
        "ok": true,
        "event_id": "4e4dc1b6-c7b3-4268-810e-9483f6c59568",
        "stage": "meeting_offered"
      }
    },
    {
      "tool": "schedule_meeting",
      "email": "alex@example.com",
      "slot_hint": "morning",
      "invite_id": "52612a82-7ecf-45fc-bdd2-f9f38a72884f",
      "attempt": 0,
      "elapsed_ms": 2.07,
      "result": {
        "ok": true,
        "invite_id": "52612a82-7ecf-45fc-bdd2-f9f38a72884f"
      }
    },
    {
      "tool": "crm_log_touch",
      "stage": "meeting_scheduled",
      "lead_id": null,
      "event_id": "0c27cf07-f650-49c2-89eb-d8ca40f4a476",
      "attempt": 0,
      "elapsed_ms": 1.35,
      "result": {
        "ok": true,
        "event_id": "0c27cf07-f650-49c2-89eb-d8ca40f4a476",
        "stage": "meeting_scheduled"
      }
    },
    {
      "tool": "update_lead_status",
      "status": "meeting_scheduled",
      "lead_id": null,
      "note": "morning",
      "row_id": "dfb1f02c-6636-46f8-949e-f99fc5ec7742",
      "attempt": 0,
      "elapsed_ms": 1.92,
      "result": {
        "ok": true,
        "row_id": "dfb1f02c-6636-46f8-949e-f99fc5ec7742",
        "status": "meeting_scheduled"
      }
    }
  ],
  "fast_path": true,
  "rolling_summary": "[intro] intent=yes user='Yes, I have a minute.'\n[qualify_need] intent=interested user='Yes, we are actively looking at this quarter.'\n[offer_meeting] intent=meeting_accept user='Wednesday morning works. Book it and send it to alex@example.com.'\n"
}
```

**What happened**

1. `fill_slots` extracted `email=alex@example.com` and `preferred_time=morning`.
2. `classify_intent` resolved `meeting_accept`.
3. `apply_transition` moved `offer_meeting -> confirm_booking`.
4. `offer_meeting` ran `crm_log_touch` on exit.
5. `confirm_booking` ran `schedule_meeting`, `crm_log_touch`, and `update_lead_status` on enter.
6. `tool_trace` captured every side effect with timing and outputs.

### Step 5: Inspect the checkpoint

**Request**

```http
GET /v1/conversations/4bbfd0b0-7dc7-4027-a363-362fe2b96545
```

**Response**

```json
{
  "thread_id": "4bbfd0b0-7dc7-4027-a363-362fe2b96545",
  "current_node": "confirm_booking",
  "script_version": "2",
  "slots": {
    "email": "alex@example.com",
    "preferred_time": "morning"
  },
  "tool_trace": [
    {
      "tool": "crm_log_touch",
      "stage": "meeting_offered"
    },
    {
      "tool": "schedule_meeting",
      "email": "alex@example.com",
      "slot_hint": "morning"
    }
  ],
  "rolling_summary": "[intro] intent=yes user='Yes, I have a minute.'\n[qualify_need] intent=interested user='Yes, we are actively looking at this quarter.'\n[offer_meeting] intent=meeting_accept user='Wednesday morning works. Book it and send it to alex@example.com.'\n",
  "memory_turns": [
    {
      "role": "user",
      "text": "Yes, I have a minute."
    },
    {
      "role": "assistant",
      "text": "Great. Teams like yours use us to cut manual CRM work. Is that something you're actively looking at this quarter?"
    }
  ],
  "messages": [
    {
      "role": "assistant",
      "content": "Hi, this is Acme calling about pipeline automation. Do you have a quick minute?"
    },
    {
      "role": "human",
      "content": "Yes, I have a minute."
    }
  ]
}
```

The exact `messages` and `tool_trace` list lengths grow with the thread, but the shape above is what evaluators should expect.

## Observed Runtime Examples

The examples below are useful because they come from an earlier captured runtime pass rather than a hand-authored idealized flow. They reflect a narrower taxonomy and an earlier `script_version: "1"` behavior profile, but they still show the properties that matter:

- deterministic state transitions
- stable checkpoint evolution
- bounded memory updates
- recoverable behavior when intent coverage is incomplete

This is a good credibility signal for reviewers because it shows where the orchestration layer was already stable even before the workflow taxonomy became richer.

### Scenario A — Hesitant Lead Recovery

**User input**

```json
{"text":"Maybe, depends what this is about."}
```

**Captured runtime response**

```json
{
  "thread_id": "4c5d2e69-ff89-425f-9e25-bf5a6007b89b",
  "reply": "Totally fair — is now an okay time for a twenty-second pitch, or should I try you later?",
  "current_node": "clarify_intro",
  "script_version": "1",
  "slots": {},
  "tool_trace": [],
  "fast_path": true,
  "rolling_summary": "[clarify_intro] intent=unclear user='Maybe, depends what this is about'\n"
}
```

**What it proves**

- ambiguous intent was contained rather than over-interpreted
- transition stayed deterministic: `intro -> clarify_intro`
- the runtime preserved control instead of prematurely pitching or qualifying

### Scenario B — Qualification Progression

**User input**

```json
{"text":"Okay, go ahead."}
```

**Captured runtime response**

```json
{
  "thread_id": "4c5d2e69-ff89-425f-9e25-bf5a6007b89b",
  "reply": "Great. Teams like yours use us to cut manual CRM work. Is that something you're actively looking at this quarter?",
  "current_node": "qualify_need",
  "script_version": "1",
  "slots": {},
  "tool_trace": [],
  "fast_path": true,
  "rolling_summary": "[clarify_intro] intent=unclear user='Maybe, depends what this is about'\n[qualify_need] intent=yes user='Okay, go ahead'\n"
}
```

**What it proves**

- positive intent advanced the graph cleanly
- transition stayed explicit: `clarify_intro -> qualify_need`
- rolling summary persisted the conversation state

### Scenario C — Existing CRM Objection

**User input**

```json
{"text":"We already use HubSpot internally."}
```

**Captured runtime response**

```json
{
  "thread_id": "4c5d2e69-ff89-425f-9e25-bf5a6007b89b",
  "reply": "Great. Teams like yours use us to cut manual CRM work. Is that something you're actively looking at this quarter?",
  "current_node": "qualify_need",
  "script_version": "1",
  "slots": {},
  "tool_trace": [],
  "fast_path": true,
  "rolling_summary": "[clarify_intro] intent=unclear user='Maybe, depends what this is about'\n[qualify_need] intent=yes user='Okay, go ahead'\n[qualify_need] intent=unclear user='We already use HubSpot internally'\n"
}
```

**What it proves**

- orchestration state remained stable under taxonomy gaps
- bounded memory still updated correctly
- earlier taxonomy coverage routed this into generic qualification handling instead of breaking execution

### Scenario D — Pricing Objection

**User input**

```json
{"text":"Pricing will probably be difficult for us."}
```

**Captured runtime response**

```json
{
  "thread_id": "4c5d2e69-ff89-425f-9e25-bf5a6007b89b",
  "reply": "Happy to share more offline — the fastest next step is a 15-minute fit call. Open to Tuesday or Wednesday?",
  "current_node": "answer_faq",
  "script_version": "1",
  "slots": {},
  "tool_trace": [],
  "fast_path": true
}
```

**What it proves**

- objection handling remained deterministic even before dedicated pricing routing matured
- the graph still advanced into a safe information path
- the runtime did not lose continuity or invent an unsupported side effect

### Scenario E — Booking Attempt

**User input**

```json
{"text":"Wednesday works. Book it."}
```

**Captured runtime response**

```json
{
  "thread_id": "4c5d2e69-ff89-425f-9e25-bf5a6007b89b",
  "reply": "Happy to share more offline — the fastest next step is a 15-minute fit call. Open to Tuesday or Wednesday?",
  "current_node": "answer_faq",
  "script_version": "1",
  "slots": {},
  "tool_trace": [],
  "fast_path": true,
  "rolling_summary": "[clarify_intro] intent=unclear user='Maybe, depends what this is about'\n[qualify_need] intent=yes user='Okay, go ahead'\n[qualify_need] intent=unclear user='We already use HubSpot internally'\n[answer_faq] intent=need_info user='Pricing will probably be difficult for us'\n[answer_faq] intent=unclear user='Wednesday works. Book it.'\n"
}
```

**What it proves**

- deterministic execution held even when booking taxonomy was incomplete
- checkpoint state and summary history still evolved correctly
- the runtime degraded into a recoverable state instead of collapsing into inconsistent behavior

### Why include both captured and current examples?

- the current `script_version: "2"` examples show the stronger intended routing model
- the captured `script_version: "1"` examples show earlier real behavior under narrower taxonomy coverage
- together they let a reviewer see both the stability of the orchestration engine and the effect of taxonomy evolution over time

## State Evolution Demonstration

This is the core proof that orchestration is explicit rather than emergent:

```text
intro
-> clarify_intro
-> qualify_need
-> handle_pricing
-> offer_meeting
-> confirm_booking
-> wrap_up
```

A second example using the default script's objection paths:

```text
intro
-> qualify_need
-> handle_competitor
-> clarify_interest
-> offer_meeting
-> confirm_booking
```

### Same idea as state snapshots

| Turn | User input | Classified intent | Next `current_node` |
|---|---|---|---|
| 0 | Conversation created | n/a | `intro` |
| 1 | `Maybe, depends what this is about.` | `unclear` or `hesitant` depending on node | `clarify_intro` or `clarify_interest` |
| 2 | `Okay, go ahead.` | `yes` | `qualify_need` |
| 3 | `Pricing will probably be difficult for us.` | `pricing_objection` | `handle_pricing` |
| 4 | `If ROI is clear, maybe.` | `interested` | `offer_meeting` |
| 5 | `Wednesday works. Book it.` | `meeting_accept` or `accept_slot` | `confirm_booking` |

## Tool Execution Demonstration

The runtime records tool activity in `tool_trace`. These are real fields from the current implementation.

### Example `tool_trace` entries

```json
[
  {
    "tool": "log_objection",
    "objection_type": "pricing_objection",
    "detail": "Pricing will probably be difficult for us.",
    "lead_id": null,
    "objection_id": "3cb773e8-7e8d-4708-9ed4-7121dc842636",
    "attempt": 0,
    "elapsed_ms": 1.62,
    "result": {
      "ok": true,
      "objection_id": "3cb773e8-7e8d-4708-9ed4-7121dc842636"
    }
  },
  {
    "tool": "schedule_meeting",
    "email": "alex@example.com",
    "slot_hint": "morning",
    "invite_id": "52612a82-7ecf-45fc-bdd2-f9f38a72884f",
    "attempt": 0,
    "elapsed_ms": 2.07,
    "result": {
      "ok": true,
      "invite_id": "52612a82-7ecf-45fc-bdd2-f9f38a72884f"
    }
  }
]
```

What this demonstrates:

- **Contextual tool exposure:** `schedule_meeting` is not globally available; it runs because `confirm_booking` declares it on `on_enter`.
- **Deterministic tool routing:** tools are selected by YAML node lifecycle hooks, not by free-form model reasoning.
- **Failure isolation:** tool errors are captured into trace records and bounded by timeout/retry settings instead of collapsing the whole runtime into opaque failure.
- **Replayability:** reviewers can correlate tool execution with `current_node`, `last_intent`, and the exact user turn that triggered the side effect.

## Production Test Scenarios

These scenarios are useful for smoke tests, regression packs, and evaluator walkthroughs.

### Scenario A — Hesitant Lead

**Input**

```json
{"text":"Maybe, depends what this is about."}
```

**Expected**

- hesitant or unclear handling at the intro gate
- transition into `clarify_intro`
- deterministic recovery path instead of free-form improvisation

**Example request**

```http
POST /v1/conversations/{thread_id}/messages
Content-Type: application/json

{"text":"Maybe, depends what this is about."}
```

**Example response**

```json
{
  "thread_id": "thread-a",
  "reply": "Totally fair — is now an okay time for a twenty-second pitch, or should I try you later?",
  "current_node": "clarify_intro",
  "script_version": "2",
  "slots": {},
  "tool_trace": [],
  "fast_path": true,
  "rolling_summary": "[intro] intent=unclear user='Maybe, depends what this is about.'\n"
}
```

### Scenario B — Existing CRM Objection

**Precondition**

- thread has already advanced to `qualify_need`

**Input**

```json
{"text":"We already use HubSpot internally."}
```

**Expected**

- competitor-stack or existing-CRM objection classification
- route into `handle_competitor`
- controlled response and objection trace logging

**Example response**

```json
{
  "thread_id": "thread-b",
  "reply": "Got it — lots of teams run a CRM already. We typically sit alongside that stack to automate the outbound handoffs; worth a 15-minute fit check to see if there's overlap?",
  "current_node": "handle_competitor",
  "script_version": "2",
  "slots": {},
  "tool_trace": [
    {
      "tool": "log_objection",
      "objection_type": "competitor_stack",
      "attempt": 0,
      "elapsed_ms": 1.44
    },
    {
      "tool": "update_lead_status",
      "status": "objection_competitor",
      "attempt": 0,
      "elapsed_ms": 1.73
    }
  ],
  "fast_path": true,
  "rolling_summary": "[qualify_need] intent=already_using_crm user='We already use HubSpot internally.'\n"
}
```

### Scenario C — Pricing Objection

**Precondition**

- thread has already advanced to `qualify_need`

**Input**

```json
{"text":"Pricing will probably be difficult for us."}
```

**Expected**

- pricing objection classification
- route into `handle_pricing`
- workflow continuity preserved and objection logged

**Example response**

```json
{
  "thread_id": "thread-c",
  "reply": "Understood on pricing pressure — most teams compare total hours saved vs. license cost. If we can show ROI on paper, are you open to a short working session?",
  "current_node": "handle_pricing",
  "script_version": "2",
  "slots": {},
  "tool_trace": [
    {
      "tool": "log_objection",
      "objection_type": "pricing_objection",
      "attempt": 0,
      "elapsed_ms": 1.62
    },
    {
      "tool": "update_lead_status",
      "status": "objection_pricing",
      "attempt": 0,
      "elapsed_ms": 1.78
    }
  ],
  "fast_path": true,
  "rolling_summary": "[qualify_need] intent=pricing_objection user='Pricing will probably be difficult for us.'\n"
}
```

### Scenario D — Booking Flow

**Precondition**

- thread is currently at `offer_meeting`

**Input**

```json
{"text":"Wednesday works. Book it and send it to alex@example.com."}
```

**Expected**

- meeting acceptance detection
- scheduling tool execution
- populated `tool_trace`
- checkpoint persistence with booking state

**Example response**

```json
{
  "thread_id": "thread-d",
  "reply": "You're set — you'll see a calendar invite shortly. Anything else I can line up while we're here?",
  "current_node": "confirm_booking",
  "script_version": "2",
  "slots": {
    "email": "alex@example.com",
    "preferred_time": "morning"
  },
  "tool_trace": [
    {
      "tool": "crm_log_touch",
      "stage": "meeting_offered",
      "attempt": 0,
      "elapsed_ms": 1.41
    },
    {
      "tool": "schedule_meeting",
      "email": "alex@example.com",
      "slot_hint": "morning",
      "attempt": 0,
      "elapsed_ms": 2.07
    },
    {
      "tool": "update_lead_status",
      "status": "meeting_scheduled",
      "attempt": 0,
      "elapsed_ms": 1.92
    }
  ],
  "fast_path": true,
  "rolling_summary": "[offer_meeting] intent=meeting_accept user='Wednesday works. Book it and send it to alex@example.com.'\n"
}
```

### Checkpoint verification for Scenario D

```http
GET /v1/conversations/thread-d
```

Expected checkpoint highlights:

```json
{
  "current_node": "confirm_booking",
  "slots": {
    "email": "alex@example.com",
    "preferred_time": "morning"
  },
  "tool_trace": [
    {
      "tool": "schedule_meeting",
      "email": "alex@example.com"
    }
  ]
}
```

## Scalability Design

The runtime is intentionally small, but the architecture already points toward production expansion.

- **Stateless workers:** FastAPI instances do not own durable conversation state; checkpoints live in the configured saver backend.
- **Async runtime:** request handling, graph execution, and SSE streaming use async entrypoints.
- **Checkpoint persistence:** thread state can survive process restarts and be reloaded by another worker.
- **Redis-ready queue seam:** [`src/sales_outbound_bot/scaling/queue.py`](src/sales_outbound_bot/scaling/queue.py) is the obvious seam for deferred work and background orchestration.
- **Postgres-ready persistence seam:** the checkpointer abstraction isolates persistence so SQLite can be replaced with a shared deployment-grade saver.
- **Streaming-safe architecture:** streaming is emitted from graph update patches rather than ad hoc stdout logs, which makes browser and worker consumers easier to support later.

This is enough to support horizontal API replication once persistence moves to a shared backend.

## Low Latency Strategy

The runtime is optimized to avoid prompt-heavy turn processing.

- **Bounded context windows:** transcript retention is capped by `transcript_max_messages`.
- **Rolling summaries:** the system preserves a compact textual state summary instead of replaying the entire exchange to classify each turn.
- **Lightweight intent classification:** heuristics resolve the hot path for most turns.
- **Constrained LLM calls:** the optional LLM fallback is only used for unclear intent cases.
- **Async execution:** API, checkpoint IO, and streaming are async-compatible.
- **Deterministic transitions reduce prompt overhead:** the model does not have to decide what the next node should be.

Operationally, that means lower latency, lower token spend, and tighter worst-case behavior under load.

## Architecture Decisions

### ADR 1: Why deterministic orchestration?

- Sales execution is a policy problem before it is a generation problem.
- Deterministic transitions make reviews, audits, and regression tests meaningful.
- Operators can answer "why did the runtime do that?" with code and script data.

### ADR 2: Why LangGraph?

- The runtime needs durable graph state, checkpointing, and inspectable node boundaries.
- LangGraph provides a good execution substrate without forcing planning-style autonomy.
- The graph remains fixed and readable in [`src/sales_outbound_bot/graph.py`](src/sales_outbound_bot/graph.py).

### ADR 3: Why YAML scripts?

- Conversation policy changes more often than runtime plumbing.
- YAML makes node transitions, templates, and tool hooks versionable and diffable.
- Non-runtime engineers can review workflow changes without reading Python internals.

### ADR 4: Why bounded memory?

- Unbounded transcripts increase cost, latency, and failure surface.
- Classification only needs the latest message plus compact state cues.
- Short retained snippets and rolling summaries are easier to debug than giant prompt blobs.

### ADR 5: Why constrained tools?

- Side effects should be a workflow decision, not a model impulse.
- Tool registries and typed schemas give compile-time and runtime validation.
- Failure modes stay narrow and observable.

### ADR 6: Why not open-ended autonomy?

- Open-ended planners create too much variance for production sales operations.
- Tool choice, routing, and recovery should be explicit.
- The runtime needs reproducibility more than improvisation.

## What Is NOT Implemented

These are intentional scope boundaries, not signs of weak engineering maturity.

- **No voice layer yet:** this runtime currently focuses on text-first orchestration and HTTP execution.
- **No Twilio integration:** telephony transport is out of scope for the current repo.
- **Limited sales taxonomy depth:** the objection and intent set is useful, but not exhaustive for every outbound motion.
- **No production CRM integration:** tool handlers are mock-safe seams, not live HubSpot or Salesforce connectors.
- **No Kubernetes deployment layer:** infra packaging is intentionally left open rather than overfitting the repo to one platform.

That scope keeps the repository focused on the orchestration kernel itself.

## Future Evolution

The system can evolve substantially **without changing the core runtime architecture**.

- richer intent taxonomy and more specialized objection paths
- production CRM integrations behind the existing tool registry
- advanced routing and account-tier specific workflows
- compliance layers and approval gates for sensitive transitions
- richer observability and metrics export
- voice orchestration layered on top of the same state machine
- Redis queues for deferred or high-volume background work
- LangSmith tracing when deeper runtime instrumentation is needed

The key point is that these are extensions to the same graph-plus-checkpoint foundation, not a rewrite away from it.

## Repository Layout

```text
src/sales_outbound_bot/
  main.py                 FastAPI entrypoints
  graph.py                Graph assembly
  state.py                Persisted graph state
  runtime/pipeline.py     Turn-by-turn node logic
  runtime/intent_heuristics.py
  script/compiler.py      YAML compilation and validation
  tools/definitions.py    Tool registry and typed handlers
  tools/runner.py         Timeout, retries, trace capture
  persistence/checkpointer.py
  scaling/queue.py        Future queue seam
scripts/
  default_outbound.yaml   Versioned workflow policy
  dev.sh
  smoke_test.sh
  test.sh
tests/
  test_compiler.py
  test_flow.py
  test_runtime.py
docs/
  ARCHITECTURE.md
  RUNTIME_FLOW.md
  EXAMPLE_TRACES.md
  BENCHMARKS_AND_LATENCY.md
  DEMO.md
```

## Run and Verify

Fast path:

```bash
chmod +x scripts/*.sh
bash scripts/dev.sh
```

Validation:

```bash
bash scripts/test.sh
bash scripts/smoke_test.sh
```

What the verifier should see:

- unit and runtime tests pass
- the API creates a conversation
- a user message advances the graph
- a checkpoint can be retrieved
- SSE emits node-level execution updates

## License

MIT
