import socket
import uuid
from unittest.mock import MagicMock

import pytest
from sqlalchemy import select
from app.db.models import Business, Store, IntegrationConnection
from app.db.session import SessionLocal
from app.services.integrations.endpoint_security import UnsafeEndpoint, public_endpoint, probe_endpoint
from app.services.integrations.engine import create_connection, IntegrationError
from app.services.shared_rate_limit import consume_limits
from app.services.organization_service import append_store_inventory_observation


@pytest.mark.parametrize("url", [
    "https://localhost", "https://127.0.0.1", "https://10.0.0.1",
    "https://[::1]", "https://[fc00::1]", "https://169.254.169.254",
    "https://2130706433", "https://0x7f000001", "https://user@example.com",
    "http://example.com", "https://example.com:8443", "https://example.com/?secret=x",
])
def test_unsafe_endpoints(url, monkeypatch):
    def resolve(host, port, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (host, port))]
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    with pytest.raises(UnsafeEndpoint):
        public_endpoint(url)


def test_dns_pinned_and_redirect_rejected(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))])
    connection = MagicMock()
    connection.getresponse.return_value.status = 302
    factory = MagicMock(return_value=connection)
    monkeypatch.setattr("app.services.integrations.endpoint_security.PinnedHTTPSConnection", factory)
    with pytest.raises(UnsafeEndpoint):
        probe_endpoint("https://example.com")
    factory.assert_called_once_with("example.com", "8.8.8.8")
    connection.close.assert_called_once()


def test_private_dns_rejected(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))])
    with pytest.raises(UnsafeEndpoint):
        public_endpoint("https://example.com")


def test_shared_rate_limit_across_connections():
    key = uuid.uuid4().hex
    for _ in range(15):
        assert consume_limits(key, True, 240) is None
    assert consume_limits(key, True, 240) == "auth"



def test_rejected_auth_attempt_does_not_consume_general_api_limit():
    key = "rate-limit-regression-" + uuid.uuid4().hex

    # Fill the authentication bucket without filling the API bucket.
    for _ in range(15):
        assert consume_limits(key, True, 16) is None

    # The next authentication request is rejected.
    assert consume_limits(key, True, 16) == "auth"

    # That rejection must not consume the remaining general API quota.
    assert consume_limits(key, False, 16) is None
