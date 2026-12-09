"""RFC 9457-style problem details for API errors (API-CONTRACT)."""

from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse

PROBLEM_CONTENT_TYPE = "application/problem+json"


class ApiProblem(Exception):
    def __init__(self, status_code: int, code: str, title: str, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.title = title
        self.detail = detail


def problem_body(
    request: Request, problem: ApiProblem, extra: dict[str, Any] | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "type": "about:blank",
        "title": problem.title,
        "status": problem.status_code,
        "code": problem.code,
        "detail": problem.detail,
        "correlation_id": getattr(request.state, "correlation_id", "unknown"),
    }
    if extra:
        body.update(extra)
    return body


def problem_response(request: Request, problem: ApiProblem) -> JSONResponse:
    return JSONResponse(
        status_code=problem.status_code,
        content=problem_body(request, problem),
        media_type=PROBLEM_CONTENT_TYPE,
    )
