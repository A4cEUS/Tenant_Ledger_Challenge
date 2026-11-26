from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, LedgerEntry


def test_successful_deposit(client: TestClient, seeded_tenants: dict, db_session: Session) -> None:
    resp = client.post(
        "/api/v1/transactions",
        headers=seeded_tenants["alpha_rw"],
        json={
            "client_ref": "ALPHA-1",
            "transaction_type": "deposit",
            "amount": "1500.25",
            "currency": "USD",
            "source": "custodian",
            "external_transaction_id": "tx-dep-1",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert Decimal(data["amount"]) == Decimal("1500.25")
    assert data["transaction_type"] == "deposit"

    audits = db_session.scalars(select(AuditEvent)).all()
    assert len(audits) == 1
    assert audits[0].action == "transaction.created"
    assert "alpha-rw-key" not in audits[0].actor


def test_successful_withdrawal(client: TestClient, seeded_tenants: dict) -> None:
    resp = client.post(
        "/api/v1/transactions",
        headers=seeded_tenants["alpha_rw"],
        json={
            "client_ref": "ALPHA-1",
            "transaction_type": "withdrawal",
            "amount": "250.00",
            "currency": "USD",
            "source": "custodian",
            "external_transaction_id": "tx-wd-1",
        },
    )
    assert resp.status_code == 201
    bal = client.get("/api/v1/accounts/ALPHA-1/balance", headers=seeded_tenants["alpha_rw"])
    assert bal.status_code == 200
    assert Decimal(bal.json()["balance"]) == Decimal("-250.00")


def test_successful_fee(client: TestClient, seeded_tenants: dict) -> None:
    resp = client.post(
        "/api/v1/transactions",
        headers=seeded_tenants["alpha_rw"],
        json={
            "client_ref": "ALPHA-1",
            "transaction_type": "fee",
            "amount": "12.50",
            "currency": "USD",
            "source": "billing",
            "external_transaction_id": "tx-fee-1",
        },
    )
    assert resp.status_code == 201
    bal = client.get("/api/v1/accounts/ALPHA-1/balance", headers=seeded_tenants["alpha_rw"])
    assert Decimal(bal.json()["balance"]) == Decimal("-12.50")


def test_successful_transfer(client: TestClient, seeded_tenants: dict, db_session: Session) -> None:
    client.post(
        "/api/v1/transactions",
        headers=seeded_tenants["alpha_rw"],
        json={
            "client_ref": "ALPHA-1",
            "transaction_type": "deposit",
            "amount": "1000.00",
            "currency": "USD",
            "source": "custodian",
            "external_transaction_id": "tx-seed-1",
        },
    )
    resp = client.post(
        "/api/v1/transactions",
        headers=seeded_tenants["alpha_rw"],
        json={
            "client_ref": "ALPHA-1",
            "target_client_ref": "ALPHA-2",
            "transaction_type": "transfer",
            "amount": "300.50",
            "currency": "USD",
            "source": "internal",
            "external_transaction_id": "tx-tr-1",
        },
    )
    assert resp.status_code == 201
    tx_id = resp.json()["id"]

    entries = db_session.scalars(select(LedgerEntry).where(LedgerEntry.transaction_id == tx_id)).all()
    assert len(entries) == 2
    assert sum(Decimal(e.signed_amount) for e in entries) == Decimal("0")

    b1 = client.get("/api/v1/accounts/ALPHA-1/balance", headers=seeded_tenants["alpha_rw"]).json()
    b2 = client.get("/api/v1/accounts/ALPHA-2/balance", headers=seeded_tenants["alpha_rw"]).json()
    assert Decimal(b1["balance"]) == Decimal("699.50")
    assert Decimal(b2["balance"]) == Decimal("300.50")


def test_negative_amount_rejected(client: TestClient, seeded_tenants: dict) -> None:
    resp = client.post(
        "/api/v1/transactions",
        headers=seeded_tenants["alpha_rw"],
        json={
            "client_ref": "ALPHA-1",
            "transaction_type": "deposit",
            "amount": "-50.00",
            "currency": "USD",
            "source": "api",
            "external_transaction_id": "tx-neg-1",
        },
    )
    assert resp.status_code == 422


def test_invalid_currency_rejected(client: TestClient, seeded_tenants: dict) -> None:
    resp = client.post(
        "/api/v1/transactions",
        headers=seeded_tenants["alpha_rw"],
        json={
            "client_ref": "ALPHA-1",
            "transaction_type": "deposit",
            "amount": "50.00",
            "currency": "XYZ",
            "source": "api",
            "external_transaction_id": "tx-cur-1",
        },
    )
    assert resp.status_code == 422


def test_future_date_and_self_transfer_rejected(client: TestClient, seeded_tenants: dict) -> None:
    future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    r1 = client.post(
        "/api/v1/transactions",
        headers=seeded_tenants["alpha_rw"],
        json={
            "client_ref": "ALPHA-1",
            "transaction_type": "deposit",
            "amount": "10.00",
            "currency": "USD",
            "source": "api",
            "external_transaction_id": "tx-fut-1",
            "occurred_at": future,
        },
    )
    assert r1.status_code == 422

    r2 = client.post(
        "/api/v1/transactions",
        headers=seeded_tenants["alpha_rw"],
        json={
            "client_ref": "ALPHA-1",
            "target_client_ref": "ALPHA-1",
            "transaction_type": "transfer",
            "amount": "10.00",
            "currency": "USD",
            "source": "api",
            "external_transaction_id": "tx-self-1",
        },
    )
    assert r2.status_code == 422


def test_duplicate_idempotent_returns_existing(client: TestClient, seeded_tenants: dict) -> None:
    payload = {
        "client_ref": "ALPHA-1",
        "transaction_type": "deposit",
        "amount": "100.00",
        "currency": "USD",
        "source": "custodian",
        "external_transaction_id": "tx-dup-1",
        "occurred_at": "2026-01-15T12:00:00Z",
    }
    r1 = client.post("/api/v1/transactions", headers=seeded_tenants["alpha_rw"], json=payload)
    r2 = client.post("/api/v1/transactions", headers=seeded_tenants["alpha_rw"], json=payload)
    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]

    bal = client.get("/api/v1/accounts/ALPHA-1/balance", headers=seeded_tenants["alpha_rw"]).json()
    assert Decimal(bal["balance"]) == Decimal("100.00")


def test_duplicate_with_conflicting_data_rejected(client: TestClient, seeded_tenants: dict) -> None:
    base = {
        "client_ref": "ALPHA-1",
        "transaction_type": "deposit",
        "amount": "100.00",
        "currency": "USD",
        "source": "custodian",
        "external_transaction_id": "tx-conflict-1",
        "occurred_at": "2026-01-15T12:00:00Z",
    }
    r1 = client.post("/api/v1/transactions", headers=seeded_tenants["alpha_rw"], json=base)
    assert r1.status_code == 201

    conflicting = {**base, "amount": "200.00"}
    r2 = client.post("/api/v1/transactions", headers=seeded_tenants["alpha_rw"], json=conflicting)
    assert r2.status_code == 409


def test_balance_multiple_entries_and_as_of(client: TestClient, seeded_tenants: dict) -> None:
    txs = [
        ("tx-h1", "deposit", "1000.00", "2026-01-01T10:00:00Z"),
        ("tx-h2", "withdrawal", "200.00", "2026-02-01T10:00:00Z"),
        ("tx-h3", "fee", "25.50", "2026-03-01T10:00:00Z"),
        ("tx-h4", "deposit", "500.00", "2026-04-01T10:00:00Z"),
    ]
    for ext_id, tx_type, amount, occurred_at in txs:
        r = client.post(
            "/api/v1/transactions",
            headers=seeded_tenants["alpha_rw"],
            json={
                "client_ref": "ALPHA-1",
                "transaction_type": tx_type,
                "amount": amount,
                "currency": "USD",
                "source": "custodian",
                "external_transaction_id": ext_id,
                "occurred_at": occurred_at,
            },
        )
        assert r.status_code == 201

    current = client.get("/api/v1/accounts/ALPHA-1/balance", headers=seeded_tenants["alpha_rw"]).json()
    assert Decimal(current["balance"]) == Decimal("1274.50")

    q1 = client.get(
        "/api/v1/accounts/ALPHA-1/balance",
        params={"as_of": "2026-03-15T00:00:00Z"},
        headers=seeded_tenants["alpha_rw"],
    ).json()
    assert Decimal(q1["balance"]) == Decimal("774.50")

