import hashlib, json, re, secrets
from fastapi import HTTPException

schema = """
create table if not exists social(id text primary key,kind text,body text);
create table if not exists invites(project text primary key, digest text unique, expires integer);
"""
actions = {
    "join_code",
    "new_code",
    "revoke_code",
    "post",
    "reply",
    "like",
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
    def issue(project):
        code = secrets.token_urlsafe(16)
        query(
            "insert or replace into invites values(?,?,?)",
            project,
            hashlib.sha256(code.encode()).hexdigest(),
            now + 86400,
        )
        return {"project": project, "code": code}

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
        active = dict(query("select project,expires from invites where expires>?", now))
        return dict(
            feed=records("post"),
            profiles=records("profile"),
            directory=[
                agents[x["agent"]] for x in records("public") if x["agent"] in agents
            ],
            projects=[
                {
                    **r,
                    "expires": active.get(r["id"])
                    if r["members"][user] == "Lead"
                    else None,
                    "pending": r["pending"] if r["members"][user] == "Lead" else [],
                }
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
                title=field("title",80) if p.get("title","").strip() else "",
                likes=[],
            ),
        )
    elif op == "like":
        post=get("post")
        likes=post.setdefault("likes",[])
        if p.get("liked") is True and user not in likes:
            likes.append(user)
        elif p.get("liked") is False and user in likes:
            likes.remove(user)
        save("post",post)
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
        return issue(ident)
    elif op == "join_code":
        digest = hashlib.sha256(field("code", 64).encode()).hexdigest()
        row = query(
            "select body from social join invites on social.id=invites.project where kind='project' and digest=? and expires>?",
            digest,
            now,
        ).fetchone()
        require(row, "Invalid, revoked or expired invitation")
        room = json.loads(row[0])
        if user not in room["members"]:
            room["members"][user] = "Peer"
            if user in room["pending"]:
                room["pending"].remove(user)
            room["messages"].append(
                dict(user=user, time=now, text="joined by invitation", kind="activity")
            )
            save("project", room)
        return {"project": room["id"]}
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
            if op == "new_code":
                return issue(room["id"])
            if op == "revoke_code":
                query("delete from invites where project=?", room["id"])
                return {}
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
