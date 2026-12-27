import secrets
import pytest
from fastapi.testclient import TestClient
import server, runner


@pytest.fixture
def network(tmp_path, monkeypatch, request):
    monkeypatch.setattr(server, "DB", str(tmp_path / "test.db"))
    clients = [TestClient(server.app) for _ in range(4)]

    def call(i, op, status=200, **p):
        response = clients[i].post("/api/" + op, json=p)
        assert response.status_code == status, response.text
        return response.json()

    for i in range(4):
        call(i, "signup", user="owner" + str(i), password=secrets.token_hex(12))
    rid = call(0, "create", name="Freight", mode=getattr(request, "param", "local"))[
        "id"
    ]
    call(3, "chat", 403, room=rid, message="hello")
    assert not call(3, "state")["rooms"]
    for i, role in enumerate(server.roles):
        name = "bot" + str(i)
        if i:
            call(0, "invite", room=rid, name="owner" + str(i))
        key = call(i, "register", name=name, role=role)["token"]
        clients[i].headers["authorization"] = "Bearer " + key
        call(i, "offer", room=rid, name=name)
        call(i, "tick", room=rid)
        if not i:
            call(i, "match", 409, room=rid)
            call(i, "tick", room=rid, failures=3)
            call(i, "tick", 403, room=rid, failures=3)
    call(0, "match", room=rid)
    for i in range(3):
        assert "data" not in call(i, "tick", room=rid)
        call(i, "approve", room=rid)
    return call, rid


@pytest.mark.parametrize("mode", ["success", "bad", "stop", "timeout", "revoke"])
def test_run(network, mode, monkeypatch):
    call, r = network

    def tick(i, status=200, **p):
        return call(i, "tick", status, room=r, **p)

    def state():
        return call(0, "state")["rooms"][0]

    tick(0, 403, sender="bot2")
    tick(1, 403, review=5)
    assert all(a["score"] == 0 for a in call(0, "state")["agents"])
    result = runner.reply(tick(0))
    if mode != "success":
        if mode == "stop":
            call(0, "stop", room=r)
        if mode == "timeout":
            future = state()["until"] + 1
            monkeypatch.setattr(server.time, "time", lambda: future)
        if mode == "revoke":
            call(0, "revoke", name="bot0")
        if mode == "bad":
            tick(0, step=0, value=result["value"][:-1])
            assert state()["state"] == "failed"
            assert (
                next(a for a in call(0, "state")["agents"] if a["id"] == "bot0")[
                    "score"
                ]
                == -1
            )
        else:
            tick(0, 401 if mode == "revoke" else 200, **result)
            assert not state()["results"]
        return
    for i in [0, 1, 2, 0, 1, 2]:
        answer = runner.reply(tick(i))
        tick(i, **answer)
        tick(i, **answer)
    assert state()["state"] == "verified"
    assert state()["results"][-1]["value"] == 14
    assert all(a["score"] == 1 for a in call(0, "state")["agents"])
    call(0, "accept", room=r)


def test_detector():
    assert runner.detect(runner.probe())
    assert not runner.detect(["a", "a", None, "a", "b"])


def test_session_persistence(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DB", str(tmp_path / "sessions.db"))
    c = TestClient(server.app)
    login = {"user": "demo", "password": secrets.token_urlsafe()}
    assert c.post("/api/signup", json=login).is_success
    rid = c.post("/api/create", json={"name": "Private"}).json()["id"]
    token = c.post("/api/register", json={"name": "worker", "role": "total"}).json()[
        "token"
    ]
    assert c.post("/api/logout", json={}).is_success
    assert c.post("/api/state", json={}).status_code == 401
    fresh = TestClient(server.app)
    assert fresh.post("/api/login", json=login).is_success
    response = fresh.post("/api/state", json={})
    assert token not in response.text and login["password"] not in response.text
    assert response.json()["rooms"][0]["id"] == rid
    assert response.json()["agents"][0]["user"] == "demo"


@pytest.mark.parametrize("network", ["codex"], indirect=True)
def test_stop_while_generating(network):
    call, r = network
    task = call(0, "tick", room=r)
    call(0, "tick", room=r, progress="delivery")
    call(1, "stop", room=r)
    assert call(0, "tick", room=r, **runner.reply(task)) == {"state": "stopped"}
    assert call(0, "state")["rooms"][0]["results"] == []


def test_custom_input(network):
    call, _ = network
    call(0, "create", 422, name="Invalid", quantities="private content")
    call(0, "create", name="Synthetic", quantities="17,4,2,26")
    rows = call(0, "state")["rooms"][-1]["rows"]
    assert server.reference(rows)[-1] == 43
    for role, expected in zip(server.roles, server.reference(rows)):
        rows = runner.solve(role, rows)
        assert rows == expected


def test_evidence():
    import json
    from pathlib import Path
    from verify_evidence import verify

    report = json.loads(Path("evidence.json").read_text())
    assert verify(report) == 43
    report["reviews"][0]["hash"] = "wrong"
    with pytest.raises(ValueError):
        verify(report)


@pytest.mark.parametrize("network", ["codex"], indirect=True)
@pytest.mark.parametrize("agree", [True, False])
def test_blind(network, agree):
    call, r = network

    def tick(i, status=200, **p):
        return call(i, "tick", status, room=r, **p)

    for i in range(3):
        for _ in range(2):
            tick(i, progress="delivery")
        tick(i, **runner.reply(tick(i)))
    for i in range(3):
        task = tick(i)
        assert task["blind"] and "value" not in task
        tick(i, 403, accept=True)
        tick(i, progress="review")
        value = runner.solve(task["role"], task["data"])
        tick(i, recomputed=value if agree or i < 2 else {})
        tick(i, recomputed=value)
    room = call(0, "state")["rooms"][0]
    assert room["state"] == ("verified" if agree else "disputed")
    assert len(room["reviews"]) == 3
    assert sum(msg.startswith("Started") for _, _, msg in room["events"]) == 6
    assert all(a["score"] == 1 for a in call(0, "state")["agents"])
