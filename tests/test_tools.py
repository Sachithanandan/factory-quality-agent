import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from qagent.tools import defect_db, sop_search
from qagent.tools.client import ToolClient
from qagent.tools.errors import AUTH, INVALID, NOT_FOUND, TRANSIENT, ToolCallError


@pytest.fixture
def db():
    return ToolClient(defect_db.server, backoff_seconds=0)


def test_get_incident_hides_the_qa_label(db):
    inc = db.call("get_incident", {"incident_id": "INC-0042"})
    assert inc["incident_id"] == "INC-0042"
    assert "qa_label" not in inc


def test_wrong_token_is_an_auth_error_and_not_retried():
    client = ToolClient(defect_db.server, token="wrong", backoff_seconds=0)
    with pytest.raises(ToolCallError) as exc:
        client.call("get_incident", {"incident_id": "INC-0042"})
    assert exc.value.category == AUTH
    assert exc.value.attempts == 1


def test_unknown_incident_is_not_found(db):
    with pytest.raises(ToolCallError) as exc:
        db.call("get_incident", {"incident_id": "INC-9999"})
    assert exc.value.category == NOT_FOUND


@pytest.mark.parametrize("tool,args", [
    ("get_incident", {"incident_id": "42"}),
    ("search_incidents", {"part": "steering_wheel"}),
    ("no_such_tool", {}),
])
def test_bad_arguments_are_invalid(db, tool, args):
    with pytest.raises(ToolCallError) as exc:
        db.call(tool, args)
    assert exc.value.category == INVALID


def _flaky_server(fail_times: int) -> MCPServer:
    srv = MCPServer("flaky", log_level="ERROR")
    state = {"calls": 0}

    @srv.tool()
    def ping(auth_token: str = "") -> dict:
        state["calls"] += 1
        if state["calls"] <= fail_times:
            raise ToolError("TRANSIENT: try again")
        return {"ok": True, "calls": state["calls"]}

    return srv


def test_transient_errors_are_retried_with_backoff():
    client = ToolClient(_flaky_server(fail_times=2), max_attempts=3, backoff_seconds=0)
    assert client.call("ping") == {"ok": True, "calls": 3}
    assert client.log[-1].attempts == 3


def test_gives_up_after_max_attempts():
    client = ToolClient(_flaky_server(fail_times=5), max_attempts=3, backoff_seconds=0)
    with pytest.raises(ToolCallError) as exc:
        client.call("ping")
    assert exc.value.category == TRANSIENT and exc.value.attempts == 3
    assert client.failures()[-1].category == TRANSIENT


def test_server_also_works_as_a_separate_stdio_process():
    import sys

    from mcp import StdioServerParameters

    params = StdioServerParameters(command=sys.executable, args=["-m", "qagent.tools.defect_db"])
    inc = ToolClient(params).call("get_incident", {"incident_id": "INC-0007"})
    assert inc["incident_id"] == "INC-0007"


def test_sop_search_returns_one_hit_per_sop():
    client = ToolClient(sop_search.server)
    hits = client.call("search_sops", {"query": "solder bridge between pins", "k": 5})["hits"]
    ids = [h["sop_id"] for h in hits]
    assert ids[0] == "SOP-005"
    assert len(ids) == len(set(ids))
