# Measured CPU evaluation on AWS Nitro Enclaves

This design for [#125](https://github.com/dipeshbabu/private-lab-bench/issues/125)
selects one candidate backend for a hardware trial. Implementation and
independent review are pending. No current verifier grants an attested
execution level.

## Scope and trust roots

Run a fixed CPU evaluator in a reproducible enclave image on a supported
Nitro Enclaves parent instance. The measured application must generate its
own ephemeral Ed25519 key, validate the authorized request, evaluate the
approved model on the exact input snapshot, enforce the release policy and
sign the approved receipt inside the enclave. A parent that sends a completed
receipt for blind signing would defeat the intended boundary.

Pin the partition-specific AWS Nitro Attestation PKI root through a trusted
administrative channel. Maintain a versioned measurement allowlist for the
image (PCR0), kernel and bootstrap (PCR1), and application (PCR2). Pin
expected values from a reviewed build independent of the parent. Reject
debug or zero measurements. Parent identity and role measurements can reveal
infrastructure identity and require a separate need and disclosure decision.

The verifier trusts the AWS hardware and attestation service, the measured
application, the build process behind approved measurements, its own clock
and local trust policy. The parent controls input choice, scheduling, I/O
and availability. Even a verified execution leaves dataset authenticity,
training overlap, scientific validity, data quality, availability and side
channels outside the guarantee.

## Provider contract

The optional provider receives the original COSE document, a verifier-issued
challenge, the signed request, the full signed execution evidence and receipt,
and an independently pinned policy. Return a typed rejection or a verified
binding with an explicit provider, policy revision, measurement set and
freshness decision. Unsupported or unavailable providers reject a requested
attestation. Ordinary offline receipt verification stays available separately.

1. Require a random single-use challenge with an expiry. Resolve the signer
   and request issuer from local policy. Validate the request's model,
   protocol, runtime, release-policy and scope digests before evaluation.
2. Generate a new key in the enclave. The measured application must have no
   general-purpose signing or attestation endpoint. Bind only the actual
   outputs from this run. Keep private input and output commitments keyed
   and scoped to the challenge.
3. Request an attestation document with the challenge bytes in `nonce`,
   the DER SubjectPublicKeyInfo of the ephemeral key in `public_key`, and
   SHA-256 of a canonical envelope in `user_data`. Use the declared
   scheme `plb-nitro-binding/v1` and the full signed request, execution
   evidence and receipt SHA-256 digests as named fields. Use UTF-8, sorted
   keys, lowercase hex digests and compact JSON with no trailing newline.
   Freeze canonical vectors with the execution-evidence specification before
   implementing this provider. Keep the quote detached to avoid a digest cycle.
4. Use a maintained, reviewed COSE and X.509 implementation. Enforce
   document size, types, unambiguous decoding and the supported signature
   profile. Validate the certificate chain to the configured root and the
   signature over the original bytes. Reject expired or denied credentials
   and stale or unavailable required revocation information. Treat a root
   supplied in the document as untrusted. A local denylist needs a named
   operator, update source and maximum age.
5. Match the timestamp, nonce, approved measurements, key and envelope.
   Verify both signed artifacts with the attested key and verify the
   independently authorized request. A key supplied only by a receipt never
   establishes endorsement. The policy must authorize this ephemeral key
   for this challenge and this execution only.
6. Atomically consume the challenge in the verifier's protected replay
   store after all checks. Concurrent acceptance must have one winner.
   Return the measured-execution level only once. Deny on storage failure.
   Restoring verifier state or trusting an operator-controlled clock can
   invalidate freshness.

Raw quotes may expose module identifiers, certificates and timing. Keep
them in the verifier's local review boundary. Before retaining or sharing
any evidence, review linkage risk, intended recipients, retention and
redaction. An aggregate summary alone cannot reproduce quote verification.

## Hardware acceptance run

Record the source SHA, measured build, verifier dependencies and pinned
trust-policy revision. Use public synthetic inputs and independently
recompute the reference output. Validate the following on the actual backend.

| Trial | Required observation |
| --- | --- |
| Reviewed CPU image and fresh challenge | One accepted binding, numerical parity, and matching signer and context |
| Debug image, changed bootstrap or scorer, unapproved PCR | Reject the measurement |
| Expired chain, revoked key, unknown root or stale policy | Reject trust or freshness |
| Wrong nonce, expired request, repeated or concurrent challenge | Reject incorrect and stale attempts, accept an eligible challenge at most once |
| Swapped request, receipt, runtime, evidence or signing key | Reject the binding even when the replacement verifies separately |
| Malformed document, unknown provider, missing optional dependency | Reject the requested level with a bounded error |
| Core-only installation | Existing receipt verification works offline |

Retain the actual results, failures and reviewer disposition. An independent
review must cover the measured code, credential lifecycle, replay storage,
transport and disclosure boundaries before enabling support.

## Provider references

- [AWS Nitro Enclaves overview](https://docs.aws.amazon.com/enclaves/latest/user/nitro-enclave.html)
- [AWS measurement semantics](https://docs.aws.amazon.com/enclaves/latest/user/set-up-attestation.html)
- [AWS attestation document and trust-root verification](https://docs.aws.amazon.com/enclaves/latest/user/verify-root.html)
