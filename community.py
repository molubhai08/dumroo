import json, re, secrets
from fastapi import HTTPException

schema = """
create table if not exists social(id text primary key,kind text,body text);
"""
actions = {
    "post",
    "reply",
    "project",
    "message",
    "request_member",
    "respond",
    "role",
    "repository",
    "publish_agent",
    "profile",
}


def require(ok, message="Access denied"):
    if not ok:
        raise HTTPException(403, message)


def repo(value):
    require(
        isinstance(value, str)
        and (
            not value
            or re.fullmatch(
                r"https://github\.com/[A-Za-z0-9_-]+/[A-Za-z0-9_-][A-Za-z0-9_.-]*",
                value,
            )
        ),
        "Use https://github.com/owner/repository",
    )
    return value


def handle(query, user, op, p, field, agents, now):
    def records(kind):
        return [
            json.loads(x[0])
            for x in query(
                "select body from social where kind=? order by rowid desc", kind
            )
        ]

    def save(kind, item):
        query(
            "insert into social values(?,?,?) on conflict(id) do update set body=excluded.body",
            item["id"],
            kind,
            json.dumps(item),
        )

    def get(kind):
        row = query(
            "select body from social where id=? and kind=?", field("target"), kind
        ).fetchone()
        require(row)
        return json.loads(row[0])

    if op == "state":
        rooms = records("project")
        return dict(
            feed=records("post"),
            profiles=records("profile"),
            directory=[
                agents[x["agent"]] for x in records("public") if x["agent"] in agents
            ],
            projects=[
                {**r, "pending": r["pending"] if r["members"][user] == "Lead" else []}
                for r in rooms
                if user in r["members"]
            ],
            invitations=[
                dict(id=r["id"], name=r["name"], owner=r["owner"])
                for r in rooms
                if user in r["pending"]
            ],
        )
    ident = secrets.token_hex(10)
    if op == "profile":
        save("profile", dict(id="user-" + user, user=user, bio=field("bio", 240)))
    elif op == "publish_agent":
        name = field("name")
        require(name in agents and agents[name]["user"] == user)
        if p.get("visible") is True:
            save("public", dict(id="agent-" + name, agent=name))
        else:
            query("delete from social where id=? and kind='public'", "agent-" + name)
    elif op == "post":
        kind = field("kind")
        require(kind in ("Update", "Help wanted", "Showcase"))
        save(
            "post",
            dict(
                id=ident,
                kind=kind,
                user=user,
                time=now,
                text=field("text", 1000),
                replies=[],
            ),
        )
    elif op == "reply":
        post = get("post")
        post["replies"].append(dict(user=user, time=now, text=field("text", 500)))
        save("post", post)
    elif op == "project":
        name = field("agent")
        require(
            name in agents
            and agents[name]["user"] == user
            and agents[name]["status"] == "online",
            "Connect your agent first",
        )
        save(
            "project",
            dict(
                id=ident,
                owner=user,
                agent=name,
                name=field("name", 60),
                description=field("description", 500),
                repo=repo(p.get("repo", "")),
                members={user: "Lead"},
                pending=[],
                messages=[],
            ),
        )
        return {"project": ident}
    else:
        room = get("project")
        members = room["members"]

        def log(text, kind="activity"):
            room["messages"].append(dict(user=user, time=now, text=text, kind=kind))

        if op == "respond":
            require(user in room["pending"])
            room["pending"].remove(user)
            if p.get("accept") is True:
                members[user] = "Peer"
                log("joined the project")
        elif op == "message":
            require(user in members)
            log(field("text", 1500), "chat")
        else:
            require(members.get(user) == "Lead")
            if op == "request_member":
                person = field("person").lower().lstrip("@")
                require(
                    person not in members
                    and person not in room["pending"]
                    and query("select 1 from users where name=?", person).fetchone(),
                    "Check the handle or existing invitation",
                )
                room["pending"].append(person)
                log("invited @" + person)
            elif op == "role":
                person = field("person")
                role = field("role")
                require(
                    user == room["owner"]
                    and person in members
                    and person != user
                    and role in ("Lead", "Peer")
                )
                members[person] = role
                log("assigned @" + person + " the " + role + " role")
            elif op == "repository":
                room["repo"] = repo(p.get("repo", ""))
                log("updated the repository link")
            else:
                raise HTTPException(403)
        save("project", room)
        if op == "respond" and user in members:
            return {"project": room["id"]}
    return {}
