from __future__ import annotations

import json

from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver

from sales_outbound_bot.graph import build_graph, load_script_and_settings
from sales_outbound_bot.main import create_app
from sales_outbound_bot.settings import Settings


def test_blank_env_uses_safe_defaults(monkeypatch):
    monkeypatch.setenv("SALES_BOT_CHECKPOINT_BACKEND", "")
    monkeypatch.setenv("SALES_BOT_CHECKPOINT_PATH", "")
    monkeypatch.setenv("SALES_BOT_SCRIPT_PATH", "")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("OPENAI_MODEL", "")

    settings = Settings(_env_file=None)

    assert settings.checkpoint_backend == "sqlite"
    assert settings.checkpoint_path.name == "checkpoints.sqlite3"
    assert settings.script_path.name == "default_outbound.yaml"
    assert settings.openai_api_key is None
    assert settings.openai_model == "gpt-4o-mini"


def test_sqlite_checkpoint_persists_between_app_instances(tmp_path):
    checkpoint_path = tmp_path / "runtime" / "checkpoints.sqlite3"
    settings = Settings(checkpoint_backend="sqlite", checkpoint_path=checkpoint_path)

    with TestClient(create_app(settings)) as client:
        created = client.post("/v1/conversations")
        assert created.status_code == 200
        thread_id = created.json()["thread_id"]
        replied = client.post(
            f"/v1/conversations/{thread_id}/messages",
            json={"text": "Yes, I have a minute."},
        )
        assert replied.status_code == 200
        assert checkpoint_path.exists()
        assert replied.json()["current_node"] == "qualify_need"

    with TestClient(create_app(settings)) as client:
        recovered = client.get(f"/v1/conversations/{thread_id}")
        assert recovered.status_code == 200
        body = recovered.json()
        assert body["current_node"] == "qualify_need"
        assert any(message["role"] == "assistant" for message in body["messages"])


def test_memory_backend_streams_sse_updates():
    settings = Settings(checkpoint_backend="memory")

    with TestClient(create_app(settings)) as client:
        created = client.post("/v1/conversations")
        assert created.status_code == 200
        thread_id = created.json()["thread_id"]

        with client.stream(
            "POST",
            f"/v1/conversations/{thread_id}/messages/stream",
            json={"text": "Sure, go ahead."},
        ) as response:
            assert response.status_code == 200
            chunks = [line for line in response.iter_lines() if line]

    events = [
        json.loads(line.removeprefix("data: "))
        for line in chunks
        if isinstance(line, str) and line.startswith("data: ")
    ]
    assert events
    assert all(event["event"] == "node_completed" for event in events)
    assert any(event["node"] == "compose_reply" for event in events)


def test_memory_pruning_caps_transcript():
    compiled, settings = load_script_and_settings(settings=Settings(checkpoint_backend="memory"))
    settings.transcript_max_messages = 4
    graph = build_graph(compiled, settings).compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "thread-prune"}}

    graph.invoke({}, config)
    for _ in range(5):
        graph.invoke({"messages": [HumanMessage(content="Yes, I have a minute.")]}, config)

    state = graph.get_state(config).values
    assert state is not None
    assert len(state["messages"]) <= settings.transcript_max_messages


def test_sqlite_runtime_creates_nested_checkpoint_directory(tmp_path):
    checkpoint_path = tmp_path / "nested" / "checkpoints" / "state.sqlite3"
    settings = Settings(checkpoint_backend="sqlite", checkpoint_path=checkpoint_path)

    with TestClient(create_app(settings)) as client:
        response = client.get("/health")
        assert response.status_code == 200

    assert checkpoint_path.parent.exists()
