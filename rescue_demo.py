"""Synthetic private exchange. Scripted owners, live Codex work and blind reviews."""

import json, secrets
from pathlib import Path
import httpx
from ai_agent import infer
from server import reference, roles
from watch import regression


def main():
    suffix = secrets.token_hex(4)
    users = [f"tester{i}{suffix}" for i in range(3)]
    names = [f"agent{i}{suffix}" for i in range(3)]
    capabilities = ["integration", "debug", "testing"]
    clients = [
        httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False) for _ in users
    ]
    room = None

    def call(i, op, **fields):
        response = clients[i].post("/api/" + op, json={"room": room, **fields})
        return response.raise_for_status().json()

    def state(i):
        return call(i, "state")["rooms"][0]

    rows = [" b ,2,17", "A,1,4", "B,1,2", "a,3,26"]
    expected = reference(rows)
    for i in range(3):
        call(i, "signup", user=users[i], password=secrets.token_urlsafe())
        key = call(i, "register", name=names[i], role=capabilities[i])["token"]
        clients[i].headers["Authorization"] = "Bearer " + key
    room = call(0, "create", name="Live rescue", mode="exchange")["id"]
    for i in range(3):
        if i:
            call(0, "invite", name=users[i])
        call(i, "offer", name=names[i])
    signal, attempts = regression(rows)
    call(0, "tick", **signal)
    assert state(0)["observation"] == signal and "observation" not in state(1)
    print("Three failed outputs detected privately", flush=True)
    for i in range(3):
        call(
            i,
            "list_need",
            name=names[i],
            kind="cycle",
            offer=capabilities[i],
            need=capabilities[(i + 1) % 3],
            version="shipment-v1",
            goal=roles[i],
        )
        call(i, "tick", heartbeat=True)
    call(0, "match", size="3")
    team = state(0)["team"]
    assert team == names
    for i in range(3):
        assert "capsule" not in call(i, "tick")
        data = rows if i == 0 else expected[i - 1]
        call(
            i,
            "approve",
            provider=team[(i + 1) % 3],
            capsule=json.dumps({"job": roles[i], "data": data}),
        )
    report = {
        "rows": rows,
        "attempts": attempts,
        "signal": signal,
        "team": team,
        "checks": [],
    }
    for i in range(3):
        provider = (i + 1) % 3
        assignment = call(provider, "tick")
        assert assignment["requester"] == names[i]
        task = json.loads(assignment["capsule"])
        assert task == {"job": roles[i], "data": rows if not i else expected[i - 1]}
        answer, delivery = infer(task, lambda: state(provider)["state"] == "running")
        call(provider, "tick", proposal=json.dumps(answer))
        assert names[i] not in state(i)["proposals"]
        call(provider, "share_reply", target=names[i])
        received = json.loads(state(i)["proposals"][names[i]])
        review, usage = infer(
            {"job": "check", "role": roles[i], "data": task["data"]},
            lambda: state(i)["state"] == "running",
        )
        passed = received == review == expected[i]
        call(i, "decide", decision="accepted" if passed else "disputed")
        report["checks"].append(
            dict(
                provider=names[provider],
                requester=names[i],
                value=received,
                recomputed=review,
                delivery=delivery,
                review=usage,
            )
        )
        print(roles[i], passed, flush=True)
        assert passed
    assert state(0)["state"] == "reviewed"
    Path(".local").mkdir(exist_ok=True)
    Path(".local/exchange-evidence.json").write_text(json.dumps(report, indent=2))
    for i in range(3):
        call(i, "revoke", name=names[i])
        clients[i].close()


if __name__ == "__main__":
    main()
