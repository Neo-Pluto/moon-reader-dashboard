"""Tiny HTTP primitives shared by the server and the API handlers."""
from __future__ import annotations

import json
import re


class Response:
    def __init__(self, body=b"", status: int = 200,
                 content_type: str = "application/json; charset=utf-8",
                 headers: list | None = None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.body = body
        self.status = status
        self.content_type = content_type
        self.headers = headers or []


def json_response(data, status: int = 200) -> Response:
    return Response(json.dumps(data, ensure_ascii=False).encode("utf-8"), status)


ROUTES: list[tuple[str, re.Pattern, object]] = []


def route(method: str, pattern: str):
    def deco(fn):
        ROUTES.append((method, re.compile(f"^{pattern}$"), fn))
        return fn

    return deco
