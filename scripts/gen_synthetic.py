"""Generate synthetic enterprise documents and commit them as JSON.

Deterministic (seeded) so the corpus is reproducible and the RLM payment-failure demo
is stable — no LLM key required to (re)generate.
# ponytail: deterministic templating instead of LLM generation; swap to an LLM
# generator only if richer prose is needed for the demo.

Run:  uv run python scripts/gen_synthetic.py
Output: data/synthetic/documents.json
"""
from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 42
OUT = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "documents.json"

DEPARTMENTS = ["payments", "infra", "security"]
ACCESS = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}

# Shared root causes for the payment-failure cluster (the RLM demo target).
PAYMENT_ROOT_CAUSES = [
    "DB connection pool exhaustion",
    "upstream gateway timeout",
    "expired TLS certificate",
]
PAYMENT_SERVICES = ["checkout-api", "payment-gateway", "ledger-service", "settlement-worker"]


def _date(rng: random.Random, days_back_max: int = 360) -> str:
    return (date.today() - timedelta(days=rng.randint(1, days_back_max))).isoformat()


def _doc(doc_id, title, dept, dtype, access, created, text) -> dict:
    return {
        "source_doc_id": doc_id,
        "title": title,
        "department": dept,
        "document_type": dtype,
        "access_level": access,
        "access_level_num": ACCESS[access],
        "created_date": created,
        "text": text,
    }


def _payment_incidents(rng: random.Random) -> list[dict]:
    docs = []
    for i in range(1, 19):  # 18 payment-failure incidents across the year
        cause = PAYMENT_ROOT_CAUSES[i % len(PAYMENT_ROOT_CAUSES)]
        svc = rng.choice(PAYMENT_SERVICES)
        created = _date(rng)
        text = (
            f"Incident INC-PAY-{i:03d}: Payment processing failures observed on {svc}. "
            f"Customers experienced declined transactions and elevated latency. "
            f"Impact: ~{rng.randint(2, 45)} minutes of degraded payment throughput, "
            f"affecting roughly {rng.randint(100, 9000)} transactions. "
            f"Root cause: {cause}. "
            f"Resolution: failover to standby {svc} and remediation of the {cause.lower()}. "
            f"Follow-up: add alerting and capacity headroom to prevent recurrence."
        )
        docs.append(
            _doc(
                f"INC-PAY-{i:03d}",
                f"Payment failure on {svc} ({cause})",
                "payments",
                "incident_report",
                rng.choice(["internal", "confidential"]),
                created,
                text,
            )
        )
    return docs


def _other_incidents(rng: random.Random) -> list[dict]:
    docs = []
    topics = [
        ("infra", "Kubernetes node pressure caused pod evictions", "node memory pressure"),
        ("infra", "DNS resolution failures in us-east-1", "misconfigured DNS zone"),
        ("security", "Suspicious login burst flagged by SIEM", "credential stuffing attempt"),
        ("security", "Outdated dependency with known CVE", "unpatched library"),
    ]
    for i in range(1, 13):
        dept, title, cause = rng.choice(topics)
        created = _date(rng)
        text = (
            f"Incident INC-{dept.upper()}-{i:03d}: {title}. Root cause: {cause}. "
            f"Resolution applied and verified. Duration ~{rng.randint(5, 90)} minutes."
        )
        docs.append(
            _doc(
                f"INC-{dept.upper()}-{i:03d}",
                title,
                dept,
                "incident_report",
                rng.choice(["internal", "confidential"]),
                created,
                text,
            )
        )
    return docs


def _runbooks(rng: random.Random) -> list[dict]:
    specs = [
        ("payments", "Payment gateway failover runbook",
         "Steps to fail over from primary to standby payment-gateway, validate health "
         "checks, drain connections, and restore traffic. Includes TLS cert rotation."),
        ("infra", "Database connection pool tuning runbook",
         "How to detect and remediate DB connection pool exhaustion: inspect pool metrics, "
         "raise max connections, recycle leaked connections, and add backpressure."),
        ("infra", "Kubernetes node recovery runbook",
         "Procedure to cordon, drain, and replace an unhealthy node and reschedule pods."),
        ("security", "Incident response runbook",
         "Triage, contain, eradicate, and recover from a security incident; evidence capture."),
    ]
    return [
        _doc(f"RB-{i:03d}", title, dept, "runbook", "internal", _date(rng), text)
        for i, (dept, title, text) in enumerate(specs, 1)
    ]


def _architecture(rng: random.Random) -> list[dict]:
    specs = [
        ("payments", "Payments platform architecture",
         "checkout-api fronts payment-gateway, which calls ledger-service and "
         "settlement-worker. Data flows through an event bus; idempotency keys dedupe retries."),
        ("infra", "Service mesh and networking design",
         "East-west traffic via service mesh with mTLS; north-south via API gateway. "
         "Multi-AZ deployment with autoscaling."),
        ("security", "Identity and access architecture",
         "OIDC-based SSO, short-lived tokens, RBAC at service boundaries, audit logging."),
    ]
    return [
        _doc(f"ARCH-{i:03d}", title, dept, "architecture_doc", "internal", _date(rng), text)
        for i, (dept, title, text) in enumerate(specs, 1)
    ]


def _product_specs(rng: random.Random) -> list[dict]:
    specs = [
        ("payments", "Instant payouts product spec",
         "Feature for sub-minute payouts. SLA: 99.95% availability, p99 < 2s. "
         "Supports refunds and reversals."),
        ("payments", "Subscription billing spec",
         "Recurring billing with retries on soft declines and dunning workflows."),
        ("infra", "Observability platform spec",
         "Tracing, metrics, and structured logs with per-tenant dashboards."),
    ]
    return [
        _doc(f"SPEC-{i:03d}", title, dept, "product_spec", "public", _date(rng), text)
        for i, (dept, title, text) in enumerate(specs, 1)
    ]


def _policies(rng: random.Random) -> list[dict]:
    specs = [
        ("security", "Data classification policy",
         "Defines public/internal/confidential/restricted tiers and handling rules."),
        ("security", "Access control policy",
         "Least-privilege, role-based access, periodic access reviews."),
    ]
    return [
        _doc(f"POL-{i:03d}", title, dept, "policy", "internal", _date(rng), text)
        for i, (dept, title, text) in enumerate(specs, 1)
    ]


def generate() -> list[dict]:
    rng = random.Random(SEED)
    docs: list[dict] = []
    docs += _payment_incidents(rng)
    docs += _other_incidents(rng)
    docs += _runbooks(rng)
    docs += _architecture(rng)
    docs += _product_specs(rng)
    docs += _policies(rng)
    return docs


def main() -> None:
    docs = generate()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(docs, indent=2), encoding="utf-8")
    by_type: dict[str, int] = {}
    for d in docs:
        by_type[d["document_type"]] = by_type.get(d["document_type"], 0) + 1
    print(f"Wrote {len(docs)} documents to {OUT}")
    for t, n in sorted(by_type.items()):
        print(f"  {t}: {n}")


if __name__ == "__main__":
    main()
