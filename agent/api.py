"""The single boundary for calls to the UnderCover backend."""

from __future__ import annotations

from typing import Any, Protocol, cast

import httpx

BACKEND_URL = "http://localhost:8000"
TIMEOUT = 30


class HttpResponse(Protocol):
    """The part of an HTTP response the backend API uses."""

    @property
    def is_success(self) -> bool: ...

    @property
    def status_code(self) -> int: ...

    @property
    def text(self) -> str: ...

    def json(self) -> Any: ...


class HttpClient(Protocol):
    """The part of an HTTP client the backend API uses."""

    def request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
    ) -> HttpResponse: ...


class ApiError(Exception):
    """An error response from the UnderCover backend."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"Error {status_code}: {detail}")


class Backend:
    """Call the UnderCover backend API."""

    def __init__(
        self,
        http_client: HttpClient | None = None,
        base_url: str = BACKEND_URL,
    ) -> None:
        self.http_client = http_client
        self.base_url = base_url

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        if self.http_client is not None:
            response = self.http_client.request(method, path, **kwargs)
        else:
            with httpx.Client(base_url=self.base_url, timeout=TIMEOUT) as client:
                response = client.request(method, path, **kwargs)
        if response.is_success:
            return response.json()
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise ApiError(response.status_code, str(detail))

    def list_claims(self) -> list[dict[str, Any]]:
        """Return every claim in the queue."""
        return cast(list[dict[str, Any]], self._request("GET", "/api/claims"))

    def get_claim(self, claim_id: str) -> dict[str, Any]:
        """Return one claim in full."""
        return cast(dict[str, Any], self._request("GET", f"/api/claims/{claim_id}"))

    def get_instructions(self) -> dict[str, str]:
        """Return the queue and claim instructions."""
        return cast(dict[str, str], self._request("GET", "/api/instructions"))

    def list_document_sections(self, document: str) -> dict[str, Any]:
        """Return the sections of one document."""
        return cast(
            dict[str, Any],
            self._request("GET", f"/api/documents/{document}/sections"),
        )

    def search_document_sections(self, query: str) -> dict[str, Any]:
        """Search the documents for matching sections."""
        return cast(
            dict[str, Any],
            self._request("GET", "/api/documents/search", params={"query": query}),
        )

    def get_document_section(self, document: str, section_id: str) -> dict[str, Any]:
        """Return one section of one document."""
        return cast(
            dict[str, Any],
            self._request("GET", f"/api/documents/{document}/sections/{section_id}"),
        )

    def start_claim(self, claim_id: str) -> dict[str, Any]:
        """Start a waiting claim."""
        return cast(
            dict[str, Any], self._request("POST", f"/api/claims/{claim_id}/start")
        )

    def add_claim_activity(self, claim_id: str, note: str) -> dict[str, Any]:
        """Record one step on a claim."""
        return cast(
            dict[str, Any],
            self._request(
                "POST", f"/api/claims/{claim_id}/activity", json={"note": note}
            ),
        )

    def record_claim_reading(
        self, claim_id: str, document: str, section_id: str
    ) -> dict[str, Any]:
        """Record that a claim read one document section."""
        return cast(
            dict[str, Any],
            self._request(
                "POST",
                f"/api/claims/{claim_id}/readings",
                json={"document": document, "section_id": section_id},
            ),
        )

    def record_claim_failure(self, claim_id: str, note: str) -> dict[str, Any]:
        """Count a failed attempt before a decision."""
        return cast(
            dict[str, Any],
            self._request(
                "POST", f"/api/claims/{claim_id}/failure", json={"note": note}
            ),
        )

    def record_claim_decision(
        self,
        claim_id: str,
        decision: str,
        payout: float,
        reason: str,
        policy_section: str,
    ) -> dict[str, Any]:
        """Record the decision, payout, reason and policy section for a claim."""
        return cast(
            dict[str, Any],
            self._request(
                "POST",
                f"/api/claims/{claim_id}/decision",
                json={
                    "decision": decision,
                    "payout": payout,
                    "reason": reason,
                    "policy_section": policy_section,
                },
            ),
        )

    def pay_claim(self, claim_id: str, amount: float) -> dict[str, Any]:
        """Pay an approved claim."""
        return cast(
            dict[str, Any],
            self._request(
                "POST", f"/api/claims/{claim_id}/payment", json={"amount": amount}
            ),
        )

    def start_run(self, cap: int) -> dict[str, Any]:
        """Start a new run."""
        return cast(
            dict[str, Any], self._request("POST", "/api/runs", json={"cap": cap})
        )

    def get_current_run(self) -> dict[str, Any]:
        """Return the current run with its to-do items."""
        return cast(dict[str, Any], self._request("GET", "/api/runs/current"))

    def plan_run_todos(
        self, run_id: int, items: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Set the ordered to-do items for a run."""
        return cast(
            dict[str, Any],
            self._request("POST", f"/api/runs/{run_id}/todos", json={"items": items}),
        )

    def add_run_todo(self, run_id: int, claim_id: str, title: str) -> dict[str, Any]:
        """Add one missed waiting claim to a run."""
        return cast(
            dict[str, Any],
            self._request(
                "POST",
                f"/api/runs/{run_id}/todos/{claim_id}",
                json={"title": title},
            ),
        )

    def update_run_todo(
        self, run_id: int, claim_id: str, status: str
    ) -> dict[str, Any]:
        """Set the status of one to-do item in a run."""
        return cast(
            dict[str, Any],
            self._request(
                "POST",
                f"/api/runs/{run_id}/todos/{claim_id}/status",
                json={"status": status},
            ),
        )

    def finish_run(self, run_id: int, summary: str) -> dict[str, Any]:
        """Store a run's summary and finish it."""
        return cast(
            dict[str, Any],
            self._request(
                "POST", f"/api/runs/{run_id}/finish", json={"summary": summary}
            ),
        )


backend = Backend()
