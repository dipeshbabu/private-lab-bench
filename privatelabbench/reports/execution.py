"""Offline, challenge-bound operator declarations for approved evaluation receipts."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from pathlib import Path

from privatelabbench.reports.integrity import verify_payload
from privatelabbench.reports.receipt import validate_receipt_shape
from privatelabbench.reports.trust import sign_artifact

SCHEMA = "execution-evidence/v1"
_DIGEST = re.compile(r"[0-9a-f]{64}")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,99}")
_CONTEXT = {
    "nonce",
    "run_id",
    "model_sha256",
    "protocol_sha256",
    "runtime_sha256",
    "policy_sha256",
    "scorer",
    "scorer_version",
    "signer_id",
    "key_id",
    "policy_id",
}
_FIELDS = {
    "schema_version",
    "context",
    "input_commitment",
    "output_commitment",
    "receipt_sha256",
    "started_at",
    "finished_at",
    "signer_statement",
    "integrity",
}


class EvidenceError(ValueError):
    """A public failure code suitable for an offline verification report."""


def _require(condition, reason):
    if not condition:
        raise EvidenceError(reason)


def _context(context):
    _require(type(context) is dict and context.keys() == _CONTEXT, "invalid_context")
    for name, value in context.items():
        pattern = (
            _DIGEST if name.endswith("_sha256") or name in {"nonce", "run_id"} else _ID
        )
        _require(isinstance(value, str) and pattern.fullmatch(value), "invalid_context")
    return dict(context)


def _receipt_digest(receipt, context, trust_store):
    _require(isinstance(receipt, dict), "invalid_receipt")
    validate_receipt_shape(receipt)
    _require(
        receipt["schema_version"] == "evaluation-receipt/v1"
        and receipt["scope"] == "shareable"
        and "local" not in receipt,
        "approved_receipt_required",
    )
    result = verify_payload(
        receipt,
        trust_store=trust_store,
        require_trusted_signer=True,
        expected_protocol_sha256=context["protocol_sha256"],
    )
    _require(result["valid"], "untrusted_receipt")
    shared = receipt["shareable"]
    evaluation = shared["evaluation"]
    release = shared["privacy"]["release"]
    statement = receipt["signer_statement"]
    _require(
        release["schema_version"] == "release-policy/v1"
        and release["decision"] == "allow"
        and release["publishable"] is True
        and release["policy_id"] == context["policy_id"]
        and evaluation["protocol"]["sha256"] == context["protocol_sha256"]
        and evaluation["external_validation"]["model"]["artifact_sha256"]
        == context["model_sha256"]
        and all(statement[k] == context[k] for k in ("signer_id", "key_id")),
        "receipt_context_mismatch",
    )
    encoded = json.dumps(
        receipt,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def snapshot_commitment(key: bytes, nonce: str, role: str, snapshot: bytes) -> str:
    """Bind the exact bytes consumed or emitted, with a fresh verifier challenge."""
    _require(isinstance(key, bytes) and len(key) >= 32, "invalid_commitment_key")
    _require(isinstance(nonce, str) and _DIGEST.fullmatch(nonce), "invalid_nonce")
    _require(
        role in ("input", "output") and isinstance(snapshot, bytes), "invalid_snapshot"
    )
    digest = hmac.new(key, f"{SCHEMA}/{role}/{nonce}/".encode(), "sha256")
    digest.update(snapshot)
    return digest.hexdigest()


def _times(started, finished, max_age):
    _require(
        type(started) is int
        and type(finished) is int
        and type(max_age) is int
        and max_age > 0
        and 0 <= started <= finished <= int(time.time()) < started + max_age,
        "invalid_or_expired_execution_window",
    )


def sign_execution_evidence(
    receipt,
    *,
    context,
    signer,
    trust_store,
    commitment_key,
    input_bytes,
    output_bytes,
    started_at,
    finished_at,
    max_age=3600,
):
    """Sign a local operator statement. Callers supply the exact in-memory run snapshots."""
    context = _context(context)
    _times(started_at, finished_at, max_age)
    payload = {
        "schema_version": SCHEMA,
        "context": context,
        "started_at": started_at,
        "finished_at": finished_at,
        "receipt_sha256": _receipt_digest(receipt, context, trust_store),
        "input_commitment": snapshot_commitment(
            commitment_key, context["nonce"], "input", input_bytes
        ),
        "output_commitment": snapshot_commitment(
            commitment_key, context["nonce"], "output", output_bytes
        ),
    }
    _require(
        all(signer[k] == context[k] for k in ("signer_id", "key_id")), "wrong_signer"
    )
    signed = sign_artifact(
        payload, {k: signer[k] for k in ("signer_id", "key_id", "private_key")}
    )
    _require(
        verify_payload(signed, trust_store=trust_store, require_trusted_signer=True)[
            "valid"
        ],
        "untrusted_evidence",
    )
    return signed


def verify_execution_evidence(
    evidence,
    receipt,
    *,
    expected,
    trust_store,
    replay_directory,
    max_age=3600,
    snapshots=None,
):
    """Consume a nonce once, after checking both signatures and the verifier's context."""
    failure = {
        "valid": False,
        "execution_verified": False,
        "science_valid": None,
        "evidence_level": "invalid_execution_evidence",
    }
    try:
        _require(
            isinstance(evidence, dict) and evidence.get("schema_version") == SCHEMA,
            "unsupported_execution_evidence",
        )
        _require(evidence.keys() == _FIELDS, "invalid_execution_fields")
        context = _context(evidence["context"])
        _require(context == _context(expected), "unexpected_context")
        for name in ("receipt_sha256", "input_commitment", "output_commitment"):
            _require(
                isinstance(evidence[name], str) and _DIGEST.fullmatch(evidence[name]),
                "invalid_execution_digest",
            )
        _times(evidence["started_at"], evidence["finished_at"], max_age)
        _require(
            evidence["receipt_sha256"]
            == _receipt_digest(receipt, context, trust_store),
            "receipt_digest_mismatch",
        )
        statement = evidence["signer_statement"]
        _require(
            set(statement)
            == {
                "schema_version",
                "signer_id",
                "key_id",
                "evaluation_code",
                "provenance",
            }
            and all(statement[k] == context[k] for k in ("signer_id", "key_id")),
            "wrong_signer",
        )
        integrity = evidence["integrity"]
        _require(
            set(integrity)
            == {
                "algorithm",
                "payload_sha256",
                "signed",
                "signature_algorithm",
                "signature",
            }
            and integrity["algorithm"] == "sha256"
            and integrity["signed"] is True
            and integrity["signature_algorithm"] == "ed25519",
            "invalid_signature_metadata",
        )
        checked = verify_payload(
            evidence, trust_store=trust_store, require_trusted_signer=True
        )
        _require(checked["valid"], "untrusted_evidence")
        if snapshots is not None:
            _require(
                isinstance(snapshots, dict)
                and snapshots.keys() == {"key", "input", "output"},
                "invalid_snapshot_context",
            )
            for role in ("input", "output"):
                digest = snapshot_commitment(
                    snapshots["key"], context["nonce"], role, snapshots[role]
                )
                _require(
                    hmac.compare_digest(digest, evidence[f"{role}_commitment"]),
                    "snapshot_mismatch",
                )
        marker = Path(replay_directory) / context["nonce"]
        with marker.open("xb") as record:
            record.write(checked["payload_sha256"].encode("ascii"))
    except FileExistsError:
        return {**failure, "reason": "nonce_already_used"}
    except OSError:
        return {**failure, "reason": "replay_storage_unavailable"}
    except EvidenceError as exc:
        return {**failure, "reason": str(exc)}
    except (
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        OverflowError,
        RecursionError,
    ):
        return {**failure, "reason": "invalid_evidence_or_context"}
    return {
        "valid": True,
        "reason": "ok",
        "evidence_level": "runtime_bound_operator_statement",
        "execution_verified": False,
        "science_valid": None,
        "signer_trusted": True,
        "nonce_consumed": True,
        "snapshots_matched": snapshots is not None,
    }


def _unique_object(pairs):
    result = {}
    for name, value in pairs:
        _require(name not in result, "duplicate_json_field")
        result[name] = value
    return result


def verify_command(args):
    def read(path):
        return json.loads(
            Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_object
        )

    try:
        result = verify_execution_evidence(
            read(args.evidence),
            read(args.receipt),
            expected=read(args.context),
            trust_store=read(args.trust_store),
            replay_directory=args.replay_directory,
            max_age=args.max_age,
        )
    except (OSError, ValueError, RecursionError):
        result = {
            "valid": False,
            "execution_verified": False,
            "reason": "invalid_input_file",
        }
    print(json.dumps(result, sort_keys=True))
    return 0 if result["valid"] else 1
