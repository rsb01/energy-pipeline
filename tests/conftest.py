from __future__ import annotations

import pytest


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class FakeSession:
    """Routes GET requests to canned payloads by URL substring."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        for fragment, payload in self.routes.items():
            if fragment in url:
                return FakeResponse(payload(url, params) if callable(payload) else payload)
        raise AssertionError(f"unexpected URL {url}")


@pytest.fixture
def fake_session():
    return FakeSession
