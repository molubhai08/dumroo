import secrets
import pytest
from fastapi.testclient import TestClient
import server, runner


@pytest.fixture
def network(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DB", str(tmp_path / "test.db"))
    clients = [TestClient(server.app) for _ in range(4)]

    def call(i, op, status=200, **p):
        response = clients[i].post("/api/" + op, json=p)
        assert response.status_code == status, response.text
        return response.json()

    for i in range(4):
        call(i, "signup", user="owner" + str(i), password=secrets.token_hex(12))
    rid = call(0, "create", name="Freight")["id"]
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
