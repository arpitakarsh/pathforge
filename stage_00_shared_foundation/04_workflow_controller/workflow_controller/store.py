"""State-store port and the default in-memory implementation.

The controller never owns database access. Run state is saved through this
port; production persistence is the ``01_knowledge_store`` HTTP adapter added in
Part 5. The in-memory store deep-copies via serialization so callers cannot
mutate stored state by reference.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from typing import NamedTuple, Optional, Protocol
from urllib.parse import quote

from .errors import (
    PersistenceError,
    RunNotFoundError,
    StateConflictError,
    ValidationError,
    WorkflowError,
)
from .models import WorkflowRun, run_from_dict, run_to_dict


class WorkflowStateStore(Protocol):
    def save(self, run: WorkflowRun) -> None: ...

    def load(self, run_id: str) -> WorkflowRun: ...

    def exists(self, run_id: str) -> bool: ...

    def delete(self, run_id: str) -> bool: ...

    def list_ids(self) -> list[str]: ...


class InMemoryWorkflowStateStore:
    """Thread-safe, process-local store used by tests and single-process runs."""

    def __init__(self) -> None:
        self._runs: dict[str, dict] = {}
        self._lock = threading.RLock()

    def save(self, run: WorkflowRun) -> None:
        if not isinstance(run, WorkflowRun):
            raise TypeError("save() expects a WorkflowRun")
        payload = run_to_dict(run)
        with self._lock:
            self._runs[run.run_id] = payload

    def load(self, run_id: str) -> WorkflowRun:
        with self._lock:
            payload = self._runs.get(run_id)
            if payload is None:
                raise RunNotFoundError(run_id)
        return run_from_dict(payload)

    def exists(self, run_id: str) -> bool:
        with self._lock:
            return run_id in self._runs

    def delete(self, run_id: str) -> bool:
        with self._lock:
            return self._runs.pop(run_id, None) is not None

    def list_ids(self) -> list[str]:
        with self._lock:
            return sorted(self._runs)


class HttpResult(NamedTuple):
    status: int
    body: dict | list | None


class HttpTransport(Protocol):
    def request(
        self,
        method: str,
        url: str,
        body: dict | None,
        headers: Optional[dict[str, str]] = None,
    ) -> HttpResult: ...


class UrllibTransport:
    """Default transport using ``urllib.request`` with a 10 second timeout."""

    def __init__(self, timeout: float = 10.0) -> None:
        if not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ValidationError("timeout must be a positive number")
        self.timeout = float(timeout)

    def request(
        self,
        method: str,
        url: str,
        body: dict | None,
        headers: Optional[dict[str, str]] = None,
    ) -> HttpResult:
        encoded = None
        request_headers = {"Content-Type": "application/json"}
        if headers:
            request_headers.update(headers)
        if body is not None:
            try:
                encoded = json.dumps(body).encode("utf-8")
            except (TypeError, ValueError) as exc:
                raise PersistenceError(
                    f"request body is not JSON-serializable: {exc}"
                ) from exc
        request = urllib.request.Request(
            url, data=encoded, method=method, headers=request_headers
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
                parsed = _parse_json_body(raw)
                return HttpResult(int(response.status), parsed)
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                parsed = _parse_json_body(raw)
            except PersistenceError:
                parsed = None
            return HttpResult(int(exc.code), parsed)
        except urllib.error.URLError as exc:
            raise PersistenceError(f"state store request failed: {exc}") from exc
        except TimeoutError as exc:
            raise PersistenceError(f"state store request timed out: {exc}") from exc


def _parse_json_body(raw: bytes) -> dict | list | None:
    if not raw:
        return None
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PersistenceError(f"state store returned malformed JSON: {exc}") from exc
    if not isinstance(parsed, (dict, list)):
        raise PersistenceError("state store response must be a JSON object or list")
    return parsed


class KnowledgeStoreWorkflowStateStore:
    """Persist run state through the ``01_knowledge_store`` HTTP/JSON contract.

    Endpoints (all under ``/api/v1``):
      PUT    /workflow-runs/:run_id   -> 200/201 stored state
      GET    /workflow-runs/:run_id   -> 200 state | 404
      GET    /workflow-runs           -> 200 list or {"runs": [...]}
      DELETE /workflow-runs/:run_id   -> 200 | 404
    """

    def __init__(
        self,
        base_url: str,
        transport: Optional[HttpTransport] = None,
        headers: Optional[dict[str, str]] = None,
    ) -> None:
        if not isinstance(base_url, str) or not base_url.strip():
            raise ValidationError("base_url must be a non-empty string")
        if headers is not None and not isinstance(headers, dict):
            raise ValidationError("headers must be a dict[str, str] or None")
        self._base_url = base_url.rstrip("/")
        self._transport = transport or UrllibTransport()
        self._headers = dict(headers or {})

    def _url(self, path: str) -> str:
        return f"{self._base_url}/api/v1{path}"

    def _request(
        self,
        method: str,
        url: str,
        body: Optional[dict] = None,
    ) -> HttpResult:
        try:
            return self._transport.request(
                method, url, body, headers=dict(self._headers)
            )
        except WorkflowError:
            raise
        except Exception as exc:  # transport-specific failures
            raise PersistenceError(
                f"state store transport failed: {exc}"
            ) from exc

    def _error_message(self, result: HttpResult) -> str:
        if isinstance(result.body, dict):
            error = result.body.get("error")
            if isinstance(error, dict) and isinstance(error.get("message"), str):
                return error["message"]
            if isinstance(result.body.get("message"), str):
                return result.body["message"]
        return f"HTTP {result.status}"

    def _handle(
        self,
        result: HttpResult,
        *,
        run_id: str,
        expected_version: int = 0,
        allow_not_found: bool = False,
    ) -> None:
        if result.status in (200, 201):
            return
        if result.status == 404:
            if allow_not_found:
                return
            raise RunNotFoundError(run_id)
        if result.status == 409:
            raise StateConflictError(run_id, expected_version)
        if result.status in (400, 422):
            raise ValidationError(self._error_message(result))
        raise PersistenceError(
            f"state store returned {self._error_message(result)}"
        )

    def save(self, run: WorkflowRun) -> None:
        if not isinstance(run, WorkflowRun):
            raise TypeError("save() expects a WorkflowRun")
        url = self._url(f"/workflow-runs/{quote(run.run_id, safe='')}")
        result = self._request("PUT", url, run_to_dict(run))
        self._handle(result, run_id=run.run_id, expected_version=run.version)

    def load(self, run_id: str) -> WorkflowRun:
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValidationError("run_id must be a non-empty string")
        url = self._url(f"/workflow-runs/{quote(run_id, safe='')}")
        result = self._request("GET", url)
        self._handle(result, run_id=run_id)
        if not isinstance(result.body, dict):
            raise PersistenceError("state store returned no run payload")
        return run_from_dict(result.body)

    def exists(self, run_id: str) -> bool:
        try:
            self.load(run_id)
        except RunNotFoundError:
            return False
        return True

    def delete(self, run_id: str) -> bool:
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValidationError("run_id must be a non-empty string")
        url = self._url(f"/workflow-runs/{quote(run_id, safe='')}")
        result = self._request("DELETE", url)
        if result.status == 404:
            return False
        self._handle(result, run_id=run_id)
        return True

    def list_ids(self) -> list[str]:
        result = self._request("GET", self._url("/workflow-runs"))
        self._handle(result, run_id="")
        body = result.body
        if isinstance(body, dict):
            body = body.get("runs")
        if not isinstance(body, list):
            raise PersistenceError("state store returned no run list")
        run_ids: list[str] = []
        for item in body:
            if not isinstance(item, dict) or not isinstance(
                item.get("run_id"), str
            ):
                raise PersistenceError(
                    "state store run list contains malformed entries"
                )
            run_ids.append(item["run_id"])
        return sorted(run_ids)
