import secrets
from fastapi.testclient import TestClient
import server


def test_social(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DB", str(tmp_path / "social.db"))
    clients = [TestClient(server.app) for _ in range(3)]

    def call(i, op, status=200, **fields):
        response = clients[i].post("/api/" + op, json=fields)
        assert response.status_code == status, response.text
        return response.json()

    for i in range(3):
        call(i, "signup", user=f"tester{i}", password=secrets.token_hex(16))
    call(0, "post", kind="Help wanted", text="Check imports")
    call(1, "reply", target=call(1, "state")["feed"][0]["id"], text="Available")
    assert call(0, "state")["feed"][0]["replies"][0]["user"] == "tester1"
    key = call(0, "register", name="Atlas", role="debug")["token"]
    fields = dict(agent="Atlas", name="Importer", description="Private description")
    call(0, "project", 403, **fields)
    clients[0].headers["Authorization"] = "Bearer " + key
    call(0, "tick", connect=True)
    target = call(0, "project", **fields)["project"]
    call(0, "message", target=target, text="Private discussion")
    call(0, "request_member", target=target, person="tester1")
    assert "Private" not in str(call(1, "state"))
    call(2, "respond", 403, target=target, accept=True)
    call(1, "respond", target=target, accept=True)
    call(1, "message", target=target, text="Hello")
    call(1, "repository", 403, target=target, repo="https://github.com/example/repo")
    call(0, "role", target=target, person="tester1", role="Lead")
    call(1, "repository", target=target, repo="https://github.com/example/repo")
    assert len(call(0, "state")["projects"][0]["messages"]) == 6
    assert not call(2, "state")["projects"]
