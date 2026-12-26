import base64
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path

import jsonschema
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from privatelabbench.cli import main
from privatelabbench.reports.execution import (
    sign_execution_evidence,
    snapshot_commitment,
    verify_execution_evidence,
)
from privatelabbench.reports.trust import sign_artifact


@pytest.fixture
def case(tmp_path):
    source = json.loads(
        Path("examples/caco2_case/approved/proxy-candidate.json").read_text()
    )
    source.pop("integrity")
    source.pop("signer_statement")
    key = Ed25519PrivateKey.generate()
    path = tmp_path / "operator.pem"
    path.write_bytes(
        key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    )
    signer = {"signer_id": "operator", "key_id": "key-1", "private_key": path}
    trust = {
        "schema_version": "receipt-trust-store/v1",
        "keys": {
            "key-1": {
                "signer_id": "operator",
                "public_key": base64.b64encode(
                    key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
                ).decode(),
            }
        },
    }
    receipt = sign_artifact(source, signer)
    evaluation = receipt["shareable"]["evaluation"]
    context = {
        "scorer": "reference",
        "scorer_version": "1.0",
        "signer_id": "operator",
        "key_id": "key-1",
        "policy_id": "reviewed-caco2-case-v1",
        "nonce": "a" * 64,
        "run_id": "b" * 64,
        "model_sha256": evaluation["external_validation"]["model"]["artifact_sha256"],
        "protocol_sha256": evaluation["protocol"]["sha256"],
        "runtime_sha256": "c" * 64,
        "policy_sha256": "d" * 64,
    }
    now = int(time.time())
    evidence = sign_execution_evidence(
        receipt,
        context=context,
        signer=signer,
        trust_store=trust,
        commitment_key=bytes(range(32)),
        input_bytes=b"synthetic",
        output_bytes=b"private-result",
        started_at=now - 10,
        finished_at=now,
    )
    return dict(
        evidence=evidence,
        receipt=receipt,
        expected=context,
        trust_store=trust,
        replay_directory=tmp_path,
    )


def test_execution_schema_and_commitment_vector(case):
    schema = Path("privatelabbench/data/schemas/execution-evidence-v1.schema.json")
    evidence = case["evidence"]
    jsonschema.validate(evidence, json.loads(schema.read_text()))
    assert (
        evidence["input_commitment"]
        == "ea556aff986be23af90bb96093aa1546dfa6df914fd1f86afb8586afd6b81402"
    )
    assert "private-result" not in json.dumps(evidence)
    assert (
        snapshot_commitment(bytes(range(32)), "a" * 64, "output", b"synthetic")
        != evidence["input_commitment"]
    )
    result = verify_execution_evidence(**case)
    assert (
        result["valid"]
        and result["evidence_level"] == "runtime_bound_operator_statement"
    )
    assert not result["execution_verified"] and result["science_valid"] is None
    assert verify_execution_evidence(**case)["reason"] == "nonce_already_used"


@pytest.mark.parametrize(
    "field",
    [
        "model_sha256",
        "runtime_sha256",
        "policy_sha256",
        "protocol_sha256",
        "nonce",
        "run_id",
        "signer_id",
        "key_id",
        "scorer",
        "scorer_version",
        "policy_id",
    ],
)
def test_execution_context_is_independently_pinned(case, field):
    altered = deepcopy(case)
    altered["expected"][field] = "e" * 64
    assert not verify_execution_evidence(**altered)["valid"]
    altered["evidence"]["context"][field] = "e" * 64
    assert not verify_execution_evidence(**altered)["valid"]
    assert verify_execution_evidence(**case)["valid"]


@pytest.mark.parametrize(
    "field",
    [
        "input_commitment",
        "output_commitment",
        "receipt_sha256",
        "schema_version",
        "unexpected",
    ],
)
def test_invalid_evidence_does_not_consume_nonce(case, field):
    evidence = {**case["evidence"], field: "e" * 64}
    assert not verify_execution_evidence(**{**case, "evidence": evidence})["valid"]
    assert verify_execution_evidence(**case)["valid"]


def test_unauthorized_rotated_expired_and_missing_evidence(case):
    for key_change in (
        {"revoked": True},
        {"expires_at": "2000-01-01T00:00:00Z"},
        {"public_key": base64.b64encode(bytes(32)).decode()},
    ):
        changed = deepcopy(case)
        changed["trust_store"]["keys"]["key-1"].update(key_change)
        assert not verify_execution_evidence(**changed)["valid"]
    assert not verify_execution_evidence(**case, max_age=5)["valid"]
    altered = deepcopy(case)
    altered["receipt"]["receipt_id"] = "other"
    assert not verify_execution_evidence(**altered)["valid"]
    malformed = deepcopy(case)
    malformed["evidence"]["integrity"] = None
    assert not verify_execution_evidence(**malformed)["valid"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: verify_execution_evidence(**case), range(4)))
    assert sum(r["valid"] for r in results) == 1


def test_snapshot_recomputation_and_failure_codes(case):
    snapshots = {
        "key": bytes(range(32)),
        "input": b"synthetic",
        "output": b"private-result",
    }
    for role in ("input", "output"):
        result = verify_execution_evidence(
            **case, snapshots={**snapshots, role: b"changed"}
        )
        assert result["reason"] == "snapshot_mismatch"
    other = {**case["evidence"], "schema_version": "execution-evidence/v2"}
    result = verify_execution_evidence(**{**case, "evidence": other})
    assert result["reason"] == "unsupported_execution_evidence"
    assert verify_execution_evidence(**case, snapshots=snapshots)["snapshots_matched"]


def test_offline_execution_cli_rejects_duplicate_keys_then_accepts_once(
    case, monkeypatch, capsys
):
    folder = case["replay_directory"]
    paths = {}
    for name in ("evidence", "receipt", "expected", "trust_store"):
        paths[name] = folder / (name + ".json")
        paths[name].write_text(json.dumps(case[name]), encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "plb",
            "verify-execution",
            str(paths["evidence"]),
            "--receipt",
            str(paths["receipt"]),
            "--context",
            str(paths["expected"]),
            "--trust-store",
            str(paths["trust_store"]),
            "--replay-directory",
            str(folder),
        ],
    )
    paths["expected"].write_text('{"nonce":null,"nonce":true}', encoding="utf-8")
    assert main() == 1
    assert json.loads(capsys.readouterr().out)["reason"] == "invalid_input_file"
    paths["expected"].write_text(json.dumps(case["expected"]), encoding="utf-8")
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["valid"]
    assert main() == 1
    assert json.loads(capsys.readouterr().out)["reason"] == "nonce_already_used"
