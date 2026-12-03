"""Part 5 tests: in-memory store, HTTP adapter, contracts, and error mapping."""

from __future__ import annotations

import json
import urllib.error
from datetime import datetime, timezone

import pytest

from workflow_controller.controller import WorkflowController
from workflow_controller.errors import (
    PersistenceError,
    RunNotFoundError,
    StateConflictError,
    ValidationError,
)
from workflow_controller.models import (
    CreateRunRequest,
    WorkflowConfig,
    run_to_dict,
)
from workflow_controller.store import (
    HttpResult,
    InMemoryWorkflowStateStore,
    KnowledgeStoreWorkflowStateStore,
    UrllibTransport,
)

FIXED = datetime(2026, 12, 3, 10, 0, 0, tzinfo=timezone.utc)


class ScriptedTransport:
    def __init__(self, responses) -> None:
        self.responses = list(responses)
        self.calls: list[dict] = []

    def request(self, method, url, body, headers=None):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "body": body,
                "headers": headers,
            }
        )
        if not self.responses:
            raise AssertionError(f"unexpected request: {method} {url}")
        result = self.responses.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result


def make_run(run_id: str = "run-1"):
    controller = WorkflowController(
        clock=lambda: FIXED, id_factory=lambda: "generated"
    )
    controller.create_run(
        CreateRunRequest(
            learner_id="learner-1",
            goal_id="goal-1",
            run_id=run_id,
        )
    )
    return controller.get_run(run_id)


def make_http_store(responses, **kwargs) -> tuple:
    transport = ScriptedTransport(responses)
    store = KnowledgeStoreWorkflowStateStore(
        kwargs.pop("base_url", "http://localhost:3000"),
        transport,
        **kwargs,
    )
    return store, transport


# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------


def test_in_memory_save_load_round_trip_is_json_safe() -> None:
    store = InMemoryWorkflowStateStore()
    run = make_run()

    store.save(run)
    loaded = store.load("run-1")

    assert loaded == run
    payload = run_to_dict(loaded)
    assert payload["schema_version"] == "1"
    assert json.loads(json.dumps(payload))["run_id"] == "run-1"


def test_in_memory_store_isolates_callers() -> None:
    store = InMemoryWorkflowStateStore()
    store.save(make_run())

    loaded = store.load("run-1")
    loaded.events.clear()
    loaded.status = "failed"

    restored = store.load("run-1")
    assert len(restored.events) == 1
    assert restored.status == "pending"


def test_controllers_sharing_store_see_same_state() -> None:
    store = InMemoryWorkflowStateStore()
    first = WorkflowController(
        store=store, clock=lambda: FIXED, id_factory=lambda: "x"
    )
    second = WorkflowController(
        store=store, clock=lambda: FIXED, id_factory=lambda: "y"
    )
    first.create_run(
        CreateRunRequest(learner_id="l", goal_id="g", run_id="run-1")
    )
    assert second.get_run("run-1").status == "pending"

    second.start_stage("run-1", "ingestion")
    assert first.get_run("run-1").status == "running"


def test_in_memory_list_exists_and_delete() -> None:
    store = InMemoryWorkflowStateStore()
    first = WorkflowController(
        store=store, clock=lambda: FIXED, id_factory=lambda: "x"
    )
    first.create_run(
        CreateRunRequest(learner_id="l", goal_id="g", run_id="run-b")
    )
    first.create_run(
        CreateRunRequest(learner_id="l", goal_id="g", run_id="run-a")
    )

    assert store.list_ids() == ["run-a", "run-b"]
    assert store.exists("run-a") is True
    assert store.exists("missing") is False
    assert store.delete("run-a") is True
    assert store.delete("run-a") is False
    with pytest.raises(RunNotFoundError):
        store.load("run-a")


# ---------------------------------------------------------------------------
# HTTP happy paths
# ---------------------------------------------------------------------------


def test_http_save_sends_put_contract_and_headers() -> None:
    run = make_run()
    store, transport = make_http_store(
        [HttpResult(201, run_to_dict(run))],
        base_url="http://localhost:3000/",
        headers={"Authorization": "Bearer token"},
    )

    store.save(run)

    call = transport.calls[0]
    assert call["method"] == "PUT"
    assert (
        call["url"]
        == "http://localhost:3000/api/v1/workflow-runs/run-1"
    )
    assert call["body"] == run_to_dict(run)
    assert call["headers"] == {"Authorization": "Bearer token"}


def test_http_load_parses_state() -> None:
    run = make_run()
    store, transport = make_http_store([HttpResult(200, run_to_dict(run))])

    loaded = store.load("run-1")

    assert loaded == run
    assert transport.calls[0]["method"] == "GET"
    assert transport.calls[0]["url"].endswith(
        "/api/v1/workflow-runs/run-1"
    )


def test_http_exists_and_delete() -> None:
    run = make_run()
    exists_store, _ = make_http_store(
        [
            HttpResult(200, run_to_dict(run)),
            HttpResult(404, {"error": {"code": "NOT_FOUND"}}),
        ]
    )
    assert exists_store.exists("run-1") is True
    assert exists_store.exists("missing") is False

    delete_store, _ = make_http_store(
        [HttpResult(200, {"ok": True}), HttpResult(404, {})]
    )
    assert delete_store.delete("run-1") is True
    assert delete_store.delete("run-1") is False


@pytest.mark.parametrize(
    "body",
    [
        {"runs": None},
    ],
)
def test_http_list_rejects_null_runs(body: dict) -> None:
    store, _ = make_http_store([HttpResult(200, body)])
    with pytest.raises(PersistenceError):
        store.list_ids()


@pytest.mark.parametrize(
    "body",
    [
        {"runs": [run_to_dict(make_run())]},
        [run_to_dict(make_run())],
    ],
)
def test_http_list_accepts_wrapped_and_bare_lists(body) -> None:
    store, transport = make_http_store([HttpResult(200, body)])
    assert store.list_ids() == ["run-1"]
    assert transport.calls[0]["url"].endswith("/api/v1/workflow-runs")


def test_http_run_id_is_url_encoded() -> None:
    run = make_run(run_id="run/with space")
    store, transport = make_http_store([HttpResult(200, run_to_dict(run))])

    store.save(run)

    assert (
        transport.calls[0]["url"]
        == "http://localhost:3000/api/v1/workflow-runs/run%2Fwith%20space"
    )


# ---------------------------------------------------------------------------
# HTTP error mapping
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (404, RunNotFoundError),
        (400, ValidationError),
        (422, ValidationError),
        (409, StateConflictError),
        (500, PersistenceError),
    ],
)
def test_http_load_maps_status_errors(status: int, expected) -> None:
    store, _ = make_http_store(
        [HttpResult(status, {"error": {"message": "nope"}})]
    )
    with pytest.raises(expected):
        store.load("run-1")


@pytest.mark.parametrize(
    ("status", "expected"),
    [(409, StateConflictError), (500, PersistenceError), (400, ValidationError)],
)
def test_http_save_maps_status_errors(status: int, expected) -> None:
    run = make_run()
    store, _ = make_http_store([HttpResult(status, {"error": {"message": "no"}})])
    with pytest.raises(expected):
        store.save(run)


def test_http_delete_maps_server_error() -> None:
    store, _ = make_http_store([HttpResult(500, {"error": {"message": "down"}})])
    with pytest.raises(PersistenceError):
        store.delete("run-1")


@pytest.mark.parametrize(
    "body",
    [None, [], {"learner_id": "l"}],
)
def test_http_load_rejects_malformed_or_incomplete_payload(body) -> None:
    store, _ = make_http_store([HttpResult(200, body)])
    with pytest.raises((PersistenceError, ValidationError)):
        store.load("run-1")


def test_http_load_rejects_wrong_schema_version() -> None:
    run = make_run()
    payload = run_to_dict(run)
    payload["schema_version"] = "2"
    store, _ = make_http_store([HttpResult(200, payload)])
    with pytest.raises(ValidationError):
        store.load("run-1")


@pytest.mark.parametrize(
    "body",
    [None, {"runs": [{"foo": "bar"}]}, {"runs": "nope"}, {}],
)
def test_http_list_rejects_malformed_payload(body) -> None:
    store, _ = make_http_store([HttpResult(200, body)])
    with pytest.raises(PersistenceError):
        store.list_ids()


@pytest.mark.parametrize(
    "response",
    [
        urllib.error.URLError("down"),
        TimeoutError("timed out"),
        RuntimeError("boom"),
    ],
)
def test_transport_exceptions_become_persistence_errors(response) -> None:
    store, _ = make_http_store([response])
    with pytest.raises(PersistenceError) as excinfo:
        store.load("run-1")
    assert "transport failed" in str(excinfo.value)


def test_conflict_reports_expected_version() -> None:
    run = make_run()
    store, _ = make_http_store([HttpResult(409, {"error": {"message": "stale"}})])
    with pytest.raises(StateConflictError) as excinfo:
        store.save(run)
    assert excinfo.value.expected_version == run.version
    assert excinfo.value.run_id == run.run_id


# ---------------------------------------------------------------------------
# Failure atomicity
# ---------------------------------------------------------------------------


class BackendTransport:
    """Minimal in-memory HTTP backend to exercise save-failure atomicity."""

    def __init__(self) -> None:
        self.runs: dict[str, dict] = {}
        self.fail = False

    def request(self, method, url, body, headers=None):
        if self.fail:
            return HttpResult(500, {"error": {"message": "backend down"}})
        base = "/api/v1/workflow-runs"
        if method == "GET" and url.endswith(base):
            return HttpResult(200, {"runs": list(self.runs.values())})
        run_id = url.rsplit("/", 1)[-1]
        if method == "PUT":
            self.runs[run_id] = body
            return HttpResult(200, body)
        if method == "DELETE":
            if run_id not in self.runs:
                return HttpResult(404, {})
            del self.runs[run_id]
            return HttpResult(200, {"ok": True})
        if method == "GET":
            if run_id not in self.runs:
                return HttpResult(404, {})
            return HttpResult(200, self.runs[run_id])
        return HttpResult(405, {})


def test_save_failure_leaves_controller_state_unchanged() -> None:
    backend = BackendTransport()
    store = KnowledgeStoreWorkflowStateStore(
        "http://localhost:3000", transport=backend
    )
    controller = WorkflowController(
        store=store, clock=lambda: FIXED, id_factory=lambda: "x"
    )
    controller.create_run(
        CreateRunRequest(learner_id="l", goal_id="g", run_id="run-1")
    )

    backend.fail = True
    with pytest.raises(PersistenceError):
        controller.start_stage("run-1", "ingestion")

    backend.fail = False
    restored = controller.get_run("run-1")
    assert restored.version == 1
    assert restored.status == "pending"
    assert restored.stage_attempts == {}


# ---------------------------------------------------------------------------
# Public API and transport construction
# ---------------------------------------------------------------------------


def test_public_api_exports_store_and_controller() -> None:
    import workflow_controller as package

    assert package.WorkflowController is WorkflowController
    assert package.InMemoryWorkflowStateStore is InMemoryWorkflowStateStore
    assert (
        package.KnowledgeStoreWorkflowStateStore
        is KnowledgeStoreWorkflowStateStore
    )
    assert package.HttpResult is HttpResult


@pytest.mark.parametrize("timeout", [0, -1, "10"])
def test_urllib_transport_rejects_invalid_timeout(timeout) -> None:
    with pytest.raises(ValidationError):
        UrllibTransport(timeout=timeout)  # type: ignore[arg-type]


def test_http_store_rejects_invalid_base_url() -> None:
    with pytest.raises(ValidationError):
        KnowledgeStoreWorkflowStateStore("   ")
    with pytest.raises(ValidationError):
        KnowledgeStoreWorkflowStateStore(
            "http://localhost", headers="nope"  # type: ignore[arg-type]
        )
