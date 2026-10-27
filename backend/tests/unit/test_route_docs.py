"""Every chat route handler documents itself the Principle X way (FR-027).

A docstring with requirement IDs, a Workflow, every Returns status and Sample request/response blocks.
"""

import re

import pytest
from fastapi.routing import APIRoute

from app.api import chat

CHAT_ROUTES = [route for route in chat.router.routes if isinstance(route, APIRoute)]


def test_both_chat_routes_are_checked() -> None:
    """The stream route and the stop route are both here, so neither can be missed."""
    paths = sorted(route.path for route in CHAT_ROUTES)

    assert paths == ["/api/v1/chat/stream", "/api/v1/threads/{thread_id}/stop"]


@pytest.mark.parametrize("route", CHAT_ROUTES, ids=lambda route: route.path)
def test_route_docstring_has_the_principle_x_sections(route: APIRoute) -> None:
    """The handler's docstring contains Workflow, Returns, Sample and at least one FR- ID."""
    docstring = route.endpoint.__doc__ or ""

    for section in ["Workflow", "Returns", "Sample"]:
        assert section in docstring, f"{route.path}: the docstring has no {section} section"
    assert re.search(r"FR-\d{3}", docstring), f"{route.path}: the docstring names no FR- requirement"
