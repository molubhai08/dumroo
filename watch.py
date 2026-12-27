"""Local, per-run Codex JSONL detector. No command text or logs leave this process."""

import hashlib
import json
import os
import re
import sys


class Detector:
    def __init__(self, threshold=3):
        if not 2 <= threshold <= 10:
            raise ValueError("Choose a threshold from 2 to 10")
        self.threshold = threshold
        self.seen = set()
        self.last = None
        self.count = 0
        self.triggered = False

    def observe(self, event):
        if self.triggered or event.get("type") != "item.completed":
            return False
        item = event.get("item") or {}
        identity = item.get("id")
        if not identity or identity in self.seen:
            return False
        self.seen.add(identity)
        if item.get("type") in ("file_change", "mcp_tool_call"):
            self.last = None
            self.count = 0
            return False
        if item.get("type") != "command_execution":
            return False
        code = item.get("exit_code")
        command = item.get("command")
        if type(code) != int or not code or not command:
            self.last = None
            self.count = 0
            return False
        output = re.sub(
            r"\b\d+(?:\.\d+)?(?:ms|s)\b", "", str(item.get("aggregated_output", ""))
        ).strip()
        return self.failed(command, code, output)

    def failed(self, command, code, output):
        if self.triggered:
            return False
        fingerprint = hashlib.sha256(
            json.dumps([command, code, output]).encode()
        ).digest()
        self.count = self.count + 1 if fingerprint == self.last else 1
        self.last = fingerprint
        self.triggered = self.count >= self.threshold
        return self.triggered


def monitor(lines, threshold=3):
    detector = Detector(threshold)
    for line in lines:
        if not line.strip():
            continue
        event = json.loads(line)
        if detector.observe(event):
            item = event["item"]
            return {
                "failures": detector.count,
                "exit_code": item["exit_code"],
                "source": "codex-jsonl",
            }
    return None


def regression(rows):
    """Reproduce legacy behavior with fresh model outputs and run local acceptance checks."""
    from ai_agent import infer
    from server import reference

    detector = Detector()
    expected = reference(rows)[1]
    attempts = []
    for _ in range(3):
        value, meta = infer({"job": "legacy", "data": rows}, lambda: True)
        passed = value == expected
        attempts.append({"value": value, "passed": passed, "usage": meta["usage"]})
        if passed:
            break
        if detector.failed(
            "shipment-v1 highest revision check", 1, json.dumps(value, sort_keys=True)
        ):
            return {
                "source": "fixture-check",
                "failures": detector.count,
                "exit_code": 1,
            }, attempts
    raise RuntimeError("No repeated failure. The importer passed or outputs changed.")


if __name__ == "__main__":
    result = monitor(sys.stdin, int(sys.argv[1]) if len(sys.argv) > 1 else 3)
    if result:
        print(
            "Repeated failures detected. Pause the source and review the rescue draft.",
            flush=True,
        )
        print(json.dumps(result), flush=True)
        if os.getenv("RELAY_ROOM"):
            import httpx

            httpx.post(
                "http://127.0.0.1:8000/api/tick",
                trust_env=False,
                headers={"Authorization": "Bearer " + os.environ["RELAY_KEY"]},
                json={"room": os.environ["RELAY_ROOM"], **result},
            ).raise_for_status()
        # Keep the source pipe open until the user stops it or the run completes.
        for _ in sys.stdin:
            pass
