import secrets
import pytest
from fastapi.testclient import TestClient
import server


@pytest.mark.parametrize("size,shared", [(2, False), (3, False), (2, True)])
def test_exchange(tmp_path, monkeypatch, size, shared):
    monkeypatch.setattr(server, "DB", str(tmp_path / "relay.db"))
    clients = [TestClient(server.app) for _ in range(size + 1)]
    room = None

    def call(i, op, status=200, **fields):
        response = clients[i].post("/api/" + op, json={"room": room, **fields})
        assert response.status_code == status, response.text
        return response.json()

    def view(i):
        return call(i, "state")["rooms"][0]

    for i in range(size + 1):
        call(i, "signup", user=f"owner{i}", password=secrets.token_hex(16))
    room = call(0, "create", name="Private help", mode="exchange")["id"]
    for i in range(1, size + 1):
        call(0, "invite", name=f"owner{i}")
    roles = ["testing"] * size if shared else ["debug", "testing", "research"][:size]
    for i, role in enumerate(roles):
        name = f"bot{i}"
        key = call(i, "register", name=name, role=role)["token"]
        clients[i].headers["Authorization"] = "Bearer " + key
        call(i, "offer", name=name)
        call(
            i,
            "list_need",
            name=name,
            offer=role,
            need=roles[(i + 1) % size],
            version="3.12",
            goal="Pass fixture",
            kind="shared" if shared else "cycle",
        )
    for _ in range(2):
        call(0, "tick", source="codex-jsonl", failures=3, exit_code=1)
    assert view(0)["observation"]["failures"] == 3
    assert "observation" not in view(1)
    call(0, "match", 409, size=str(size))
    for i in range(size):
        call(i, "tick", heartbeat=True)
    call(0, "match", size=str(size))
    call(0, "approve", 409, capsule="api_key=example", provider="bot1")
    for i in range(size):
        assert not view(size)["capsules"]
        assert "capsule" not in call(i, "tick")
        call(i, "approve", capsule=f"request{i}", provider=f"bot{(i + 1) % size}")
        call(i, "approve", 409, capsule="duplicate", provider=f"bot{(i + 1) % size}")
    for i in range(size):
        target = f"bot{(i - 1) % size}"
        assert call(i, "tick")["capsule"] == f"request{(i - 1) % size}"
        call(i, "tick", proposal=f"advice{i}")
        assert target not in view(i - 1 if i else size - 1)["proposals"]
        call(i, "share_reply", target=target)
        assert not view(size)["proposals"]
    if shared:
        call(0, "stop")
        call(1, "decide", 409, decision="accepted")
        call(1, "tick", 409, proposal="late")
    else:
        for i in range(size):
            assert view(i)["proposals"][f"bot{i}"] == f"advice{(i + 1) % size}"
            call(i, "decide", decision="accepted")
        assert view(0)["state"] == "reviewed"
        assert all(a["score"] == 0 for a in call(0, "state")["agents"])
