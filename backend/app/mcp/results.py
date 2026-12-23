"""Only allowlisted fields and fixed messages may leave the tool boundary."""

import json

from mcp.types import CallToolResult, TextContent
from pydantic import ValidationError

from app.commerce_schemas import Violation


def result(payload: dict, *, error: bool = False) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(text=json.dumps(payload, ensure_ascii=False, separators=(",", ":")))],
        structured_content=payload, is_error=error,
    )


def failure(issue: Violation) -> CallToolResult:
    return result(issue.model_dump(exclude_none=True), error=True)


def invalid_arguments(exc: ValidationError, fields: set[str]) -> CallToolResult:
    # Even an unknown field name can contain a secret. Echo only known schema names.
    first = exc.errors(include_input=False, include_context=False, include_url=False)[0]
    location = first["loc"]
    if location and location[0] in fields:
        message = f"Check {location[0]} against the input schema."
    elif first["type"] == "extra_forbidden":
        message = "Remove unexpected arguments."
    else:
        message = "Check the argument combination against the tool description."
    return failure(Violation(code="invalid_arguments", message=message))
