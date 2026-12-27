"""Check internal consistency and the shipment-v1 reference. No network or model use."""

import json, sys
from pathlib import Path
from server import reference, roles, digest


def verify(report):
    results = report["results"]
    agents = [r["agent"] for r in results]
    if len(results) != 3 or len(set(agents)) != 3 or len(report["reviews"]) != 3:
        raise ValueError("Expected three contributors and reviews")
    expected = reference(report["rows"])
    if "rescue" in report:
        attempts = report["attempts"]
        if len(attempts) != 3 or report["rescue"]["failures"] != len(attempts):
            raise ValueError("Missing rescue attempt")
        if any(
            a["passed"]
            or a["value"] == expected[1]
            or a["value"] != attempts[0]["value"]
            for a in attempts
        ):
            raise ValueError("No repeated mismatch")
    for i, role in enumerate(roles):
        result = results[i]
        reviewer = agents[(i + 1) % 3]
        checksum = digest(json.dumps(expected[i], sort_keys=True))
        if (
            result["role"] != role
            or not result["pass"]
            or result["hash"] != checksum
            or digest(json.dumps(result["value"], sort_keys=True)) != checksum
        ):
            raise ValueError("Invalid artifact for " + role)
        if {
            "role": role,
            "reviewer": reviewer,
            "hash": checksum,
            "accepted": True,
        } not in report["reviews"]:
            raise ValueError("Invalid review for " + role)
        calls = report["agents"][agents[i]]
        if [(c["phase"], c["role"]) for c in calls] != [
            (role, role),
            ("check", roles[i - 1]),
        ]:
            raise ValueError("Invalid role history")
    return expected[-1]


if __name__ == "__main__":
    print(
        "Three reference checks and three peer hashes match. Total",
        verify(
            json.loads(
                Path(sys.argv[1] if len(sys.argv) > 1 else "evidence.json").read_text()
            )
        ),
    )
