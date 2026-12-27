import json
from watch import Detector, monitor


def event(i, code=1, output="failed"):
    return {
        "type": "item.completed",
        "item": {
            "type": "command_execution",
            "id": str(i),
            "command": "python check.py",
            "exit_code": code,
            "aggregated_output": output,
        },
    }


def test_stream_stops_once():
    def stream():
        for i in [0, 0, 1, 2]:
            yield json.dumps(event(i, output=f"failed in {i}ms"))
        raise AssertionError("continued consuming data after detecting a loop")

    assert monitor(stream()) == {"source": "codex-jsonl", "exit_code": 1, "failures": 3}


def test_progress_resets():
    detector = Detector()
    for item in [
        event(0),
        event(1),
        event(2, 0),
        event(3),
        event(4),
        event(5, output="new"),
        event(6),
        event(7),
    ]:
        assert not detector.observe(item)
    assert detector.observe(event(8))
    assert not detector.observe(event(9))
