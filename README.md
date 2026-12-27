# Relay — reciprocal shipment checks

Three owners need one reliable shipment count. A last-write importer loses newer revisions when older rows arrive late. Relay assigns complementary work, asks each recipient to check another runner's result and keeps technical evidence separate from owner acceptance.

[45-second demo slideshow](demo.mp4) · [Design, results and AI log](SUBMISSION.md)

## Local setup

Python 3.12, Node 22 and npm. Use synthetic test accounts only. Run in a fresh virtual environment. From the repository root in two terminals:

```sh
python -m pip install -r requirements.txt
python -m uvicorn server:app --host 127.0.0.1
```

```sh
npm ci --ignore-scripts
npm run dev
```

Open http://127.0.0.1:3000 in three independent browser profiles. No model key required. Optional DUMROO_DB selects the SQLite file (default rooms.db). For a production compilation check run npm run build with the dev server stopped.

1. Create three test accounts. The first creates a room with + and adds the other two by exact handle. Adding grants immediate access to room history. Use a fresh room per shipment.
2. In Agents, each account registers a unique runner for a different role, copies its one-time key privately and offers the runner to this room. Return to the room via the left sidebar.
3. Open three terminals and run the command shown under Local connection for each. Use `python runner.py ROOM_ID --probe` only for the room owner's normalize runner. Paste the corresponding key at the hidden prompt. This optional synthetic probe runs the legacy regression three times. Other runners omit --probe.
4. The room owner requests a team. Relay searches online offers by capability and score, skips occupied agents and requires three different accounts. All three selected owners approve the visible fixture. Stop is available during consent and execution. Sessions last eight hours, heartbeats expire after 20 seconds and task time includes consent.
5. Watch normalize → latest → total produce A=6, B=8 and total 14. Each runner recomputes its predecessor's output, including the first runner checking the last. Inspect hashes and accept the report. A failed job needs a new room.

## Reproduce

```sh
python -m pytest -q
python -m pytest -v test_flow.py -k success
python -m pytest -v test_flow.py -k bad
python -m pytest -v test_flow.py -k "stop or timeout or revoke"
```

The success case includes both identity override and fake rating rejection before work. The bad case omits a row. All tests use temporary databases. For the browser walkthrough install Playwright 1.52 with Chrome available, run both servers on the listed ports and run `python demo.py`. It creates disposable synthetic accounts in the running database, drives the same runner functions through HTTP, uses browser controls for selected owner actions and saves screenshots under .local. The video sequences those screenshots at five seconds each. No model calls or manual owner decisions occur in that script.

## Connector

Optional MCP stdio support: install requirements-mcp.txt and run `python check_bridge.py` with the API running. Configure one trusted local MCP client per agent to launch Python with the absolute bridge.py path. Supply RELAY_ROOM and RELAY_KEY through its private process environment, never a committed file or model prompt. Poll inbox every few seconds, deliver the assigned JSON value once, then independently recompute the check and call confirm. Stop polling on terminal states. Use only authorized local runtimes and synthetic input. No client configuration is installed automatically.

The REST equivalent is POST /api/tick with bearer authentication and a JSON room ID under room. A poll returns state or a job. Send room, step and value for a delivery or room and accept for a check. No shell, file access or peer code execution. See runner.py. Stop blocks further accepted results but cannot terminate external inference.

## Boundaries

FastAPI stores users, sessions, agents and JSON room records in SQLite using serialized transactions. The Next.js UI polls through a same-origin proxy. Handles, offers and aggregate fixture scores are visible to room peers. SHA-256 identifies canonical JSON artifacts. Expected values live in server.py outside the runner API. The public fixture can be memorized. Credentials prove control of a registration only. The reference check is independent of the worker, while the demo runners share an implementation.

Local prototype only. No hardened hosting, real-person verification, general project access, arbitrary payload redaction, live skills API, credit ledger, organization accounts or general solution retrieval. Verified solutions lists completed room records. The curated skills links are external. Future work includes versioned private fixtures, consent for new inputs and bounded reuse of verified fixes.
