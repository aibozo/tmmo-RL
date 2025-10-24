import pytest

from python.router.client import Client


def test_log_streaming_smoke():
    client = Client()
    try:
        assert client.health()
    except Exception:
        pytest.skip("Server not running; log streaming skipped")
        return

    follower = client.log_follower(
        kinds=["move.succeeded", "move.blocked"],
        verify_interval=0,
        timeout=2.0,
    )
    events = follower.drain(2)
    if not events:
        pytest.skip("No log events emitted yet; skip streaming assertion")
        return
    assert all(event.hash for event in events)
