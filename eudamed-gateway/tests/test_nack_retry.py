"""Idempotency after a NACK: replay only ACK/in-flight submissions, a failed attempt is followed by a new attempt."""

import json

from tests.conftest import wait_final


def body(payload, correlation_id="CASE-NACK-1"):
    return {"reportType": "MIR_INITIAL", "jurisdiction": "EU", "channel": "EUDAMED", "payload": payload, "correlationId": correlation_id}


async def _pushes(client) -> int:
    inbox = (await client.get("/sim/admin/inbox")).json()
    return inbox["total"]


async def test_nack_leads_to_new_attempt(client, payloads):
    req = body(payloads["MIR_INITIAL"]())
    await client.post("/sim/admin/faults/scenario", json={"scenario": "reject"})
    first = (await client.post("/gateway/submissions", json=req)).json()
    nack = await wait_final(client, first["submissionId"])
    assert nack["status"] == "FAILED" and nack["ackCode"] == "ERROR" and nack["attempt"] == 1
    await client.delete("/sim/admin/faults")

    resp = await client.post("/gateway/submissions", json=req)  # unchanged report, same version
    assert resp.status_code == 202, resp.text
    second = resp.json()
    assert second["idempotentReplay"] is False and second["attempt"] == 2
    assert second["submissionId"] != first["submissionId"] and second["messageId"] != first["messageId"]
    assert second["previousSubmissionId"] == first["submissionId"]

    ack = await wait_final(client, second["submissionId"])
    assert ack["status"] == "ACKNOWLEDGED" and ack["ackCode"] == "SUCCESS"
    assert await _pushes(client) == 2
    link = next(e for e in ack["evidence"] if e["type"] == "PREVIOUS_ATTEMPT")
    data = json.loads((await client.get(f"/gateway/submissions/{ack['submissionId']}/evidence/{link['name']}")).content)
    assert data["previousSubmissionId"] == first["submissionId"] and data["previousAckCode"] == "ERROR"
    assert data["previousEvidence"] and all(len(e["sha256"]) == 64 for e in data["previousEvidence"])

    # the failed attempt is unchanged and can no longer be resent in place
    old = (await client.get(f"/gateway/submissions/{first['submissionId']}")).json()
    assert old["status"] == "FAILED" and old["ackCode"] == "ERROR"


async def test_ack_replays_without_second_transmission(client, payloads):
    req = body(payloads["MIR_INITIAL"](), "CASE-ACK-1")
    first = (await client.post("/gateway/submissions", json=req)).json()
    ack = await wait_final(client, first["submissionId"])
    assert ack["status"] == "ACKNOWLEDGED"

    resp = await client.post("/gateway/submissions", json=req)
    assert resp.status_code == 200
    replay = resp.json()
    assert replay["idempotentReplay"] is True and replay["submissionId"] == first["submissionId"] and replay["attempt"] == 1
    assert await _pushes(client) == 1
    listing = (await client.get("/gateway/submissions", params={"correlationId": "CASE-ACK-1"})).json()
    assert listing["total"] == 1


async def test_acknowledged_attempt_wins_over_later_failure(client, payloads):
    """An accepted report is never sent twice, even if a later attempt for the same key failed."""
    req = body(payloads["MIR_INITIAL"](), "CASE-ACK-2")
    first = (await client.post("/gateway/submissions", json=req)).json()
    await wait_final(client, first["submissionId"])
    rt = client._transport.app.state.runtime
    failed = dict(rt.repo.get(first["submissionId"]), submissionId="later", messageId="later-msg", status="FAILED", ackCode="ERROR",
                  createdAt="2999-01-01T00:00:00.000Z")
    rt.repo.insert(failed)
    replay = (await client.post("/gateway/submissions", json=req)).json()
    assert replay["submissionId"] == first["submissionId"] and replay["idempotentReplay"] is True
    assert await _pushes(client) == 1
