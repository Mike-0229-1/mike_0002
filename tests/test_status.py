"""GET /api/status: what the settings screen reads. The Instruction line is gone (docs/adr/0004)."""

from clients import this_computer


def test_status_has_no_instruction_line():
    body = this_computer().get("/api/status").json()
    assert "instruction" not in body
    assert {"mock", "logged_in", "base_url", "email", "space_id", "app_id"} <= body.keys()
