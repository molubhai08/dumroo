"""Local shipment worker. No filesystem tools or model calls."""

import sys, time, getpass
import httpx


def solve(job, data):
    if job == "normalize":
        return [
            [k.strip().upper(), int(v), int(q)]
            for k, v, q in (line.split(",") for line in data)
        ]
    if job == "latest":
        return {k: q for k, v, q in sorted(data, key=lambda row: row[1])}
    if job == "total":
        return sum(data.values())
    raise ValueError(job)


def detect(rows, threshold=3):
    count = 0
    last = None
    for event in rows:
        if event and event == last:
            count += 1
        else:
            count = int(bool(event))
        last = event
        if count >= threshold:
            return True
    return False


def probe():
    # Synthetic regression: the legacy importer's last-write policy loses revision 2.
    for _ in range(3):
        rows = [("B", 2, 8), ("B", 1, 2)]
        yield "revision mismatch" if {k: q for k, v, q in rows}["B"] != 8 else None


def reply(task):
    if task["job"] == "check":
        return {"accept": solve(task["role"], task["data"]) == task["value"]}
    return {"step": task["step"], "value": solve(task["job"], task["data"])}


def run(room, key, rescue=False):
    with httpx.Client(
        base_url="http://127.0.0.1:8000",
        trust_env=False,
        headers={"Authorization": "Bearer " + key},
    ) as client:

        def tick(**kw):
            return (
                client.post("/api/tick", json={"room": room, **kw})
                .raise_for_status()
                .json()
            )

        if rescue and detect(probe()):
            tick(failures=3)
        while True:
            task = tick()
            print(task.get("job", task.get("state")), flush=True)
            if "job" in task:
                if task.get("blind"):
                    raise RuntimeError("Use ai_agent.py for Codex rooms")
                tick(**reply(task))
            elif task["state"] not in ("draft", "consent", "running"):
                return
            time.sleep(2)


if __name__ == "__main__":
    run(sys.argv[1], getpass.getpass("Agent key: "), "--probe" in sys.argv)
