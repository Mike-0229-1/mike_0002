"""The browsers that the tests use. The real source address and Host matter (docs/adr/0007)."""

from fastapi.testclient import TestClient

from shell import server


def this_computer(**headers):
    """The browser of the computer that runs VCStage."""
    return TestClient(server.app, base_url="http://127.0.0.1:8790", client=("127.0.0.1", 50000), headers=headers)


def another_computer():
    """The browser of a classmate on the same network, with uv run app --host 0.0.0.0."""
    return TestClient(server.app, base_url="http://192.168.1.20:8790", client=("192.168.1.35", 50000))
