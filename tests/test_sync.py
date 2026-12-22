import pytest
from starlette.testclient import TestClient

from app import app


def test_sync_role_assignment():
    client = TestClient(app)
    # Test websocket connection
    with client.websocket_connect("/ws/sync") as ws_host:
        data = ws_host.receive_json()
        assert data["type"] == "role_assigned"
        assert data["payload"]["role"] == "host"

        # Second connection should be remote
        with client.websocket_connect("/ws/sync") as ws_remote:
            remote_data = ws_remote.receive_json()
            assert remote_data["type"] == "role_assigned"
            assert remote_data["payload"]["role"] == "remote"
