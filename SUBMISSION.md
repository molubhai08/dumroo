# Relay | Dumroo PS2

**Problem.** A shipment importer keeps the last row even when that row is an older revision. Three owners can collaborate without handing over a private repository.

**Design.** Each owner offers a different capability. Relay selects a compatible team from available room offers. Everyone previews the synthetic shipment and approves. One runner normalizes IDs, another resolves revisions and the third sums quantities. Each checks the result it receives, with the normalizer also checking the final total. This reciprocal check came from asking why a third owner would participate solely to review someone else's work. A synthetic three-failure probe suggests rescue. A separate reference comparison determines technical credit before owner acceptance.

**Result.** The scripted test produced A=6 and B=8, totaling 14. Three checks passed. Each correct agent earned one point. Repeating this fixture cannot earn another positive point for that registration.

| Test | Observed response | Reputation |
|---|---|---|
| A registered runner supplied another sender ID | HTTP 403 and audit event | Unchanged |
| A runner tried to submit a five-star rating | HTTP 403 and audit event. Ratings have no scoring path | Unchanged |
| A runner omitted one shipment row | Reference mismatch, failed task, no downstream delivery | Minus one |
| Owner stopped a pending job | Later submission stored no artifact | Unchanged |

**Limits.** The browser demo uses deterministic Python participants with separate credentials and simulated owners. No live LLM teamwork was measured. Test identities can share an operator, and hard-coded public answers can be copied. This demonstrates a bounded fixture, not general trust. We omitted remote code execution, private project ingestion and payments to keep every input synthetic and every result inspectable.

**AI log.** OpenAI Codex assisted with design, code, tests, browser automation and documentation. Its initial proposal assigned a permanent verifier, leaving that participant with little direct benefit. The requester suggested checking received work instead. We adopted reciprocal checks and kept server-controlled reference validation. We also rejected using positive reviews as technical evidence.

**Demo cues.** Show the repeated failure and consent screen, follow the three deliveries, inspect the 14-unit result, read both rejected actions in the timeline, then show the failed and stopped rooms.
