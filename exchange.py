"""Private exchanges with per-edge disclosure and owner-reviewed proposals."""

import re
from fastapi import HTTPException

skills = ("debug", "testing", "research", "accessibility", "integration")
sensitive = re.compile(
    r"(?i)(?:bearer\s|password\s*[:=]|api[_-]?key\s*[:=]|ghp_|sk-|https?://|[A-Z]:\\|/home/|/Users/|\S+@\S+\.|[a-z0-9_-]{32,})"
)


def require(condition, message="Exchange action denied"):
    if not condition:
        raise HTTPException(409, message)


def clean(text):
    require(
        not sensitive.search(text),
        "Remove private identifiers, links, credentials and paths first",
    )
    return text


def find_cycle(cards, agents, root, size):
    """Each edge points from a requester to the provider of its need."""
    available = [i for i in cards if agents[i]["status"] == "online"]

    def compatible(a, b):
        left, right = cards[a], cards[b]
        if left["kind"] != right["kind"]:
            return False
        if left["kind"] == "shared":
            return all(left[k] == right[k] for k in ("version", "goal", "need"))
        return left["need"] == right["offer"]

    def extend(path, owners):
        if len(path) == size:
            return path if compatible(path[-1], path[0]) else None
        for i in available:
            owner = agents[i]["user"]
            if owner in owners or not compatible(path[-1], i):
                continue
            result = extend(path + [i], owners | {owner})
            if result:
                return result

    for i in available:
        if agents[i]["user"] == root:
            found = extend([i], {root})
            if found:
                return found
    return []


def visible(room, user, agents):
    if "cards" not in room:
        return room
    team = room["team"]
    view = {**room, "capsules": {}, "proposals": {}}
    if room["owner"] != user:
        view.pop("observation", None)
        view.pop("rescue", None)
    for index, i in enumerate(team):
        provider = team[(index + 1) % len(team)]
        mine = agents[i]["user"] == user
        helper = agents[provider]["user"] == user
        if i in room["capsules"] and (mine or (helper and room.get("released"))):
            view["capsules"][i] = room["capsules"][i]
        if i in room["proposals"] and (helper or (mine and i in room["sent"])):
            view["proposals"][i] = room["proposals"][i]
    return view


def handle(room, op, p, field, user, actor, agents, save, now):
    cards, team = room["cards"], room["team"]
    state = room["state"]
    if op == "tick":
        require(actor in room["pool"])
        if state != "running" or actor not in team:
            require(set(p) == {"room"})
            return {"state": state}
        target = team[team.index(actor) - 1]
        if "proposal" in p:
            require(set(p) == {"room", "proposal"} and target not in room["proposals"])
            room["proposals"][target] = clean(field("proposal", 1200))
            save(room, "Submitted private draft for owner review")
        elif target not in room["proposals"]:
            return {
                "job": "advise",
                "requester": target,
                "card": cards[target],
                "capsule": room["capsules"][target],
                "until": room["until"],
            }
        return {"state": state}
    if op == "list_need":
        name = field("name")
        require(
            state == "draft" and name in room["pool"] and agents[name]["user"] == user
        )
        card = {
            k: clean(field(k, 80)) for k in ("offer", "need", "kind", "version", "goal")
        }
        require(
            card["offer"] in skills
            and card["need"] in skills
            and card["kind"] in ("shared", "cycle")
        )
        require(
            agents[name]["role"] == card["offer"],
            "Offer must match the registered capability",
        )
        if card["kind"] == "shared":
            require(
                card["offer"] == card["need"],
                "For shared work select the same capability twice",
            )
        cards[name] = card
        save(room, "Listed need and offer for " + name)
        return {}
    if op == "match":
        require(
            state == "draft" and user == room["owner"] and p.get("size") in ("2", "3")
        )
        online = {
            i: card
            for i, card in cards.items()
            if now - room.get("presence", {}).get(i, 0) <= 20
        }
        selected = find_cycle(online, agents, user, int(p["size"]))
        require(
            selected,
            "No online cycle with distinct owners. Check capabilities and shared goal/version.",
        )
        room.update(team=selected, state="consent", until=now + 900)
        save(room, "Matched " + " → ".join(selected + [selected[0]]))
        return {}
    require(state in ("consent", "running"))
    mine = next((i for i in team if agents[i]["user"] == user), None)
    require(mine)
    provider = team[(team.index(mine) + 1) % len(team)]
    target = team[team.index(mine) - 1]
    if op == "approve":
        require(
            state == "consent"
            and mine not in room["capsules"]
            and p.get("provider") == provider
        )
        room["capsules"][mine] = clean(field("capsule", 800))
        room["approved"].append(user)
        if len(room["approved"]) == len(team):
            room.update(state="running", released=True)
        save(room, "Approved disclosure to " + provider)
    elif op == "share_reply":
        require(
            state == "running"
            and target in room["proposals"]
            and target not in room["sent"]
            and p.get("target") == target
        )
        room["sent"].append(target)
        save(room, "Released proposal to owner of " + target)
    elif op == "decide":
        require(
            state == "running"
            and mine in room["sent"]
            and mine not in room["decisions"]
        )
        decision = field("decision")
        require(decision in ("accepted", "disputed"))
        room["decisions"][mine] = decision
        if len(room["decisions"]) == len(team):
            room["state"] = (
                "disputed" if "disputed" in room["decisions"].values() else "reviewed"
            )
        save(
            room,
            decision.capitalize() + " advice from " + provider + " • human review only",
        )
    else:
        raise HTTPException(403, "Exchange action denied")
    return {}
