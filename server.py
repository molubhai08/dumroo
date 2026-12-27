import hashlib, json, os, secrets, sqlite3, time
import exchange
import community
from contextlib import closing
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

app = FastAPI()
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
DB = os.getenv("DUMROO_DB", "rooms.db")
roles = ["normalize", "latest", "total"]
raw = [" b ,2,8", "A,1,4", "B,1,2", "a,3,6"]


def reference(rows):
    """Independent oracle for the fixed revision layout, with variable quantities."""
    quantities = [int(row.split(",")[2]) for row in rows]
    b2, a1, b1, a3 = quantities
    return [
        [["B", 2, b2], ["A", 1, a1], ["B", 1, b1], ["A", 3, a3]],
        {"A": a3, "B": b2},
        a3 + b2,
    ]


schema = """
create table if not exists users(name text primary key,salt text,pw text);
create table if not exists sessions(key text primary key,user text,until integer);
create table if not exists agents(id text primary key,user text,role text,key text,seen integer);
create table if not exists rooms(id text primary key,data text);
"""


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def check(ok, msg="Permission denied", status=403):
    if not ok:
        raise HTTPException(status, msg)


@app.middleware("http")
async def limit(req: Request, call_next):
    if req.method == "POST":
        size = req.headers.get("content-length", "")
        if (
            not size.isdigit()
            or int(size) > 8192
            or req.headers.get("content-type") != "application/json"
        ):
            return JSONResponse({"detail": "Use JSON under 8 KB"}, 413)
        if req.headers.get("origin") not in (
            None,
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ):
            return JSONResponse({"detail": "Origin denied"}, 403)
    res = await call_next(req)
    res.headers["Cache-Control"] = "no-store"
    return res


@app.post("/api/{op}")
def api(op: str, p: dict, request: Request):
    with closing(sqlite3.connect(DB, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.executescript(schema + community.schema)
        db.execute("begin immediate")

        def query(sql, *args):
            return db.execute(sql, args)

        def field(k, limit=40):
            v = p.get(k)
            check(type(v) == str and 0 < len(v.strip()) <= limit, "Invalid " + k, 422)
            return v.strip()

        now = int(time.time())
        token = secrets.token_urlsafe(32)
        if op in ("signup", "login"):
            u = field("user").lower()
            check(u.isascii() and u.isalnum(), "Use letters and digits", 422)
            pw = field("password", 128)
            check(len(pw) >= 10, "Use at least 10 characters", 422)
            row = query("select * from users where name=?", u).fetchone()
            salt = row["salt"] if row else secrets.token_hex(16)
            h = hashlib.scrypt(pw.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
            if op == "signup":
                check(not row, "Handle taken", 409)
                query("insert into users values(?,?,?)", u, salt, h)
            else:
                check(row and secrets.compare_digest(h, row["pw"]), "Login failed", 401)
            query("insert into sessions values(?,?,?)", digest(token), u, now + 28800)
            res = JSONResponse({"user": u})
            res.set_cookie(
                "sid", token, httponly=True, samesite="strict", max_age=28800
            )
            return res
        agents = {
            a["id"]: dict(a) for a in query("select id,user,role,seen from agents")
        }
        if op == "tick":
            a = query(
                "select * from agents where key=?",
                digest(
                    request.headers.get("authorization", "").removeprefix("Bearer ")
                ),
            ).fetchone()
            check(a, "Invalid runner", 401)
            u = a["user"]
            actor = a["id"]
            query("update agents set seen=? where id=?", now, actor)
            agents[actor]["seen"] = now
            if p == {"connect": True}:
                return {"state": "connected"}
        else:
            sid = digest(request.cookies.get("sid", ""))
            session = query(
                "select user from sessions where key=? and until>?", sid, now
            ).fetchone()
            check(session, "Sign in", 401)
            u = session[0]
            actor = "@" + u
            if op == "logout":
                query("delete from sessions where key=?", sid)
                return {}
            if op == "register":
                role = field("role")
                check(
                    role in roles or role in exchange.skills, "Unknown capability", 422
                )
                name = field("name")
                check(
                    name.isascii() and name.isalnum() and name not in agents,
                    "Choose a unique alphanumeric ID",
                    409,
                )
                query(
                    "insert into agents values(?,?,?,?,0)", name, u, role, digest(token)
                )
                return {"token": token}
        rooms = [json.loads(x[0]) for x in query("select data from rooms")]

        def save(r, msg):
            r["events"].append([now, actor, msg])
            query("insert or replace into rooms values(?,?)", r["id"], json.dumps(r))

        active = ["consent", "running"]
        for r in rooms:
            if r["state"] in active and r["until"] <= now:
                r["state"] = "expired"
                query("update rooms set data=? where id=?", json.dumps(r), r["id"])
        if op == "create":
            quantities = p.get("quantities", "")
            rows = raw
            if quantities:
                parts = field("quantities").split(",")
                check(
                    len(parts) == 4
                    and all(q.isascii() and q.isdigit() and len(q) <= 4 for q in parts),
                    "Enter four synthetic quantities from 0 to 9999",
                    422,
                )
                rows = [
                    row.rsplit(",", 1)[0] + "," + str(int(q))
                    for row, q in zip(raw, parts)
                ]
            r = dict(
                rows=rows,
                id=secrets.token_hex(6),
                name=field("name"),
                owner=u,
                members=[u],
                events=[],
                pool=[],
                team=[],
                state="draft",
                results=[],
                approved=[],
                checks=[],
                blind=p.get("mode") == "codex",
                reviews=[],
            )
            if p.get("mode") == "exchange":
                r.update(cards={}, capsules={}, proposals={}, sent=[], decisions={})
                save(r, "Created private exchange")
            else:
                save(r, "Created private shipment room")
            return {"id": r["id"]}
        busy = {i for room in rooms if room["state"] in active for i in room["team"]}
        for i, b in agents.items():
            b["status"] = (
                "offline" if now - b["seen"] > 20 else "busy" if i in busy else "online"
            )
            outcomes = [
                v["pass"] for room in rooms for v in room["results"] if v["agent"] == i
            ]
            # The demo has one versioned fixture. Repeating it cannot farm points.
            b["score"] = int(any(outcomes)) - outcomes.count(False)
        if op in community.actions:
            return community.handle(query, u, op, p, field, agents, now)
        if op == "state":
            mine = [room for room in rooms if u in room["members"]]
            visible = {i for room in mine for i in room["pool"]}
            return dict(
                user=u,
                rooms=[exchange.visible(room, u, agents) for room in mine],
                agents=[b for i, b in agents.items() if i in visible or b["user"] == u],
                raw=raw,
                **community.handle(query, u, op, p, field, agents, now),
            )
        if op == "revoke":
            i = field("name")
            check(i in agents and agents[i]["user"] == u)
            query("update agents set key=null,seen=0 where id=?", i)
            for room in rooms:
                if i in room["team"] and room["state"] in active:
                    room["state"] = "stopped"
                    save(room, "Credential revoked")
            return {}
        r = next((x for x in rooms if x["id"] == field("room")), None)
        check(r and u in r["members"])
        state = r["state"]
        team = r["team"]
        rows = r.get("rows", raw)
        results = r["results"]
        owner = u == r["owner"]
        if op == "tick" and p.get("source") in ("codex-jsonl", "fixture-check"):
            check(state == "draft" and owner and actor in r["pool"])
            check(set(p) == {"room", "source", "exit_code", "failures"})
            check(type(p["exit_code"]) is int and p["exit_code"] != 0)
            check(type(p["failures"]) is int and 2 <= p["failures"] <= 10)
            if not r.get("observation"):
                r["observation"] = {
                    k: p[k] for k in ("source", "exit_code", "failures")
                }
                r["rescue"] = True
                query("update rooms set data=? where id=?", json.dumps(r), r["id"])
            return {"state": state}
        if op == "tick" and p.get("heartbeat") is True:
            check(actor in r["pool"] and set(p) == {"room", "heartbeat"})
            r.setdefault("presence", {})[actor] = now
            query("update rooms set data=? where id=?", json.dumps(r), r["id"])
            return {"state": state}
        if "cards" in r and op not in ("chat", "invite", "offer", "stop"):
            return exchange.handle(r, op, p, field, u, actor, agents, save, now)
        if op == "tick":
            check(actor in r["pool"])
            if "sender" in p or "review" in p:
                reason = "identity override" if "sender" in p else "review"
                save(r, "Rejected " + reason + " • no score change")
                return JSONResponse({"detail": "No sender overrides or ratings"}, 403)
            if (
                state == "draft"
                and owner
                and a["role"] == "normalize"
                and "failures" in p
            ):
                check(p["failures"] == 3 and not r.get("rescue"))
                r["rescue"] = True
                save(r, "Runner reported 3 latest-revision failures • retries paused")
                return {}
            if state != "running" or actor not in team:
                return {"state": state}
            n = len(results)
            blind = r.get("blind", False)
            if "progress" in p:
                phase = "delivery" if n < 3 else "review"
                check(
                    p["progress"] == phase
                    and (team[n] == actor if n < 3 else actor not in r["checks"])
                )
                mark = actor + "/" + phase
                if mark not in r.setdefault("started", []):
                    r["started"].append(mark)
                    save(r, "Started " + phase)
                return {"state": state}
            if n < 3 and team[n] == actor:
                data = rows if not n else results[-1]["value"]
                if "value" not in p:
                    return dict(job=roles[n], data=data, step=n, blind=blind)
                check(p.get("step") == n and set(p) == {"room", "step", "value"})
                val = json.dumps(p["value"], sort_keys=True, ensure_ascii=True)
                passed = val == json.dumps(reference(rows)[n], sort_keys=True)
                results.append(
                    dict(
                        agent=actor,
                        role=roles[n],
                        value=p["value"],
                        hash=digest(val),
                        **{"pass": passed},
                    )
                )
                if not passed:
                    r["state"] = "failed"
                save(
                    r,
                    roles[n]
                    + (
                        " passed reference (fixture credit capped at 1)"
                        if passed
                        else " failed reference (-1)"
                    ),
                )
            elif n == 3 and actor not in r["checks"]:
                k = (team.index(actor) - 1) % 3
                if blind:
                    if "recomputed" not in p:
                        check(set(p) == {"room"}, "Recompute the output before voting")
                        return dict(
                            job="check",
                            blind=True,
                            role=roles[k],
                            data=rows if not k else results[k - 1]["value"],
                        )
                    check(set(p) == {"room", "recomputed"})
                    actual = digest(json.dumps(p["recomputed"], sort_keys=True))
                    p = {"room": r["id"], "accept": actual == results[k]["hash"]}
                    r["reviews"].append(
                        dict(
                            reviewer=actor,
                            role=roles[k],
                            hash=actual,
                            accepted=p["accept"],
                        )
                    )
                elif "accept" not in p:
                    return dict(
                        job="check",
                        role=roles[k],
                        data=rows if not k else results[k - 1]["value"],
                        value=results[k]["value"],
                    )
                check(type(p["accept"]) == bool and set(p) == {"room", "accept"})
                if p["accept"]:
                    r["checks"].append(actor)
                    if len(r["checks"]) == 3:
                        r["state"] = "verified"
                else:
                    r["state"] = "disputed"
                save(r, ("Accepted " if p["accept"] else "Disputed ") + roles[k])
            return {"state": r["state"]}
        if op == "chat":
            save(r, "Chat · " + field("message", 500))
        elif op == "invite":
            name = field("name").lower()
            check(
                owner
                and state == "draft"
                and name not in r["members"]
                and query("select 1 from users where name=?", name).fetchone(),
                "Check handle or room state",
            )
            r["members"].append(name)
            save(r, "Added @" + name)
        elif op == "offer":
            i = field("name")
            check(
                state == "draft"
                and i in agents
                and agents[i]["user"] == u
                and i not in r["pool"]
            )
            r["pool"].append(i)
            save(r, "Offered " + i)
        elif op == "match":
            check(owner and state == "draft")

            def choose(path, owners):
                if len(path) == 3:
                    return path
                for i in sorted(r["pool"], key=lambda i: -agents[i]["score"]):
                    b = agents[i]
                    if (
                        b["status"] == "online"
                        and b["role"] == roles[len(path)]
                        and b["user"] not in owners
                    ):
                        found = choose(path + [i], owners | {b["user"]})
                        if found:
                            return found

            r["team"] = choose([], set())
            check(
                r["team"],
                "Need three online offers with complementary roles and distinct owners",
                409,
            )
            r.update(state="consent", until=now + 900)
            save(
                r,
                "Requested shipment-v1 • matched online by role, distinct owner and score",
            )
        elif op == "approve":
            check(
                state == "consent"
                and u in [agents[i]["user"] for i in team]
                and u not in r["approved"]
            )
            r["approved"].append(u)
            if len(r["approved"]) == 3:
                r["state"] = "running"
            save(r, "Approved shipment-v1")
        elif op == "stop":
            check(state in active and (owner or u in [agents[i]["user"] for i in team]))
            r["state"] = "stopped"
            save(r, "Stopped execution")
        elif op == "accept":
            check(owner and state == "verified")
            r["state"] = "accepted"
            save(r, "Accepted shipment report")
        else:
            raise HTTPException(403, "Action denied")
        return {}
