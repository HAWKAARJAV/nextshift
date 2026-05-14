# Example execution traces

Synthetic but **realistic** traces for evaluation packets and design reviews. Field ordering is illustrative; your JSON may differ slightly.

## Trace A — Happy path through qualification

### 1) `POST /v1/conversations`

**Response (abbreviated):**

```json
{
  "thread_id": "8f2c1b0a-…",
  "opening": "Hi, this is Acme calling about pipeline automation. Do you have a quick minute?",
  "current_node": "intro",
  "script_version": "1"
}
```

**Checkpoint highlights:** one `AIMessage`; `current_node: intro`.

### 2) `POST /v1/conversations/{id}/messages`

**Request:**

```json
{"text": "Yes, I have a minute."}
```

**Response (abbreviated):**

```json
{
  "thread_id": "8f2c1b0a-…",
  "reply": "Great. Teams like yours use us to cut manual CRM work. Is that something you're actively looking at this quarter?",
  "current_node": "qualify_need",
  "script_version": "1",
  "slots": {},
  "tool_trace": [],
  "fast_path": true,
  "rolling_summary": "[intro] intent=yes user='Yes, I have a minute.'\n"
}
```

**Interpretation:** Heuristic intent `yes` hit `allowed_intents`; no LLM; transition `intro → qualify_need`.

### 3) Continue same thread

**Request:**

```json
{"text": "Yes, we are actively looking at this quarter."}
```

**Expected:** `current_node` advances toward `offer_meeting` (per `default_outbound.yaml`); `fast_path` likely `true` (`interested` heuristic).

---

## Trace B — Meeting booking with tools

After the dialogue reaches `offer_meeting` and the user supplies an email in one utterance:

**Request:**

```json
{"text": "Sounds good — send it to alex@example.com for Tuesday morning."}
```

**Response patterns to assert in tests:**

- `slots.email == "alex@example.com"`
- `current_node == "confirm_booking"`
- `tool_trace` contains an entry with `"tool": "schedule_meeting"` and an `"invite_id"` (mock UUID in current handlers).

**Checkpoint:** `GET /v1/conversations/{id}` should return serialized `messages`, `memory_turns`, and growing `rolling_summary` capped by settings.

---

## Trace C — SSE framing (conceptual)

For `POST .../messages/stream`, clients receive lines like:

```text
data: {"event":"node_completed","node":"fill_slots","data":{"slots":{"email":"alex@example.com"}}}

data: {"event":"node_completed","node":"classify_intent","data":{"last_intent":"accept_slot","fast_path":true}}
```

Use these events to compute **segment latency** (wall time between consecutive `data:` lines).

---

## Using traces in evaluation

1. **Golden paths:** Freeze `script_version` and assert `(user_text, current_node_in, current_node_out, intent, tools_called)`.
2. **Regression:** When YAML changes, replay stored transcripts and diff `tool_trace` and terminal `current_node`.
3. **Safety:** Assert no `tool_trace` entry appears unless the YAML node at that phase declared the tool.
