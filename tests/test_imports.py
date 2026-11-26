from decimal import Decimal

from fastapi.testclient import TestClient


def test_bulk_import_partial_success(client: TestClient, seeded_tenants: dict) -> None:
    resp = client.post(
        "/api/v1/transactions/bulk",
        headers=seeded_tenants["alpha_rw"],
        json={
            "transactions": [
                {
                    "client_ref": "ALPHA-1",
                    "transaction_type": "deposit",
                    "amount": "400.00",
                    "currency": "USD",
                    "source": "csv",
                    "external_transaction_id": "bulk-1",
                },
                {
                    "client_ref": "ALPHA-1",
                    "transaction_type": "deposit",
                    "amount": "-10.00",
                    "currency": "USD",
                    "source": "csv",
                    "external_transaction_id": "bulk-bad-amt",
                },
                {
                    "client_ref": "UNKNOWN-CLIENT",
                    "transaction_type": "deposit",
                    "amount": "50.00",
                    "currency": "USD",
                    "source": "csv",
                    "external_transaction_id": "bulk-bad-acct",
                },
                {
                    "client_ref": "ALPHA-1",
                    "transaction_type": "fee",
                    "amount": "20.00",
                    "currency": "USD",
                    "source": "csv",
                    "external_transaction_id": "bulk-2",
                },
            ]
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 4
    assert body["successful"] == 2
    assert body["invalid"] == 2
    assert body["duplicate"] == 0
    assert body["failed"] == 0
    assert [r["status"] for r in body["results"]] == ["success", "invalid", "invalid", "success"]

    bal = client.get("/api/v1/accounts/ALPHA-1/balance", headers=seeded_tenants["alpha_rw"]).json()
    assert Decimal(bal["balance"]) == Decimal("380.00")


def test_bulk_import_handles_duplicates(client: TestClient, seeded_tenants: dict) -> None:
    row = {
        "client_ref": "ALPHA-1",
        "transaction_type": "deposit",
        "amount": "125.00",
        "currency": "USD",
        "source": "csv",
        "external_transaction_id": "bulk-dup-1",
        "occurred_at": "2026-02-10T09:00:00Z",
    }
    resp = client.post(
        "/api/v1/transactions/bulk",
        headers=seeded_tenants["alpha_rw"],
        json={
            "transactions": [
                row,
                row,
                {**row, "amount": "999.00"},  # conflicting duplicate
            ]
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 3
    assert body["successful"] == 1
    assert body["duplicate"] == 1
    assert body["failed"] == 1
    assert [r["status"] for r in body["results"]] == ["success", "duplicate", "failed"]

    bal = client.get("/api/v1/accounts/ALPHA-1/balance", headers=seeded_tenants["alpha_rw"]).json()
    assert Decimal(bal["balance"]) == Decimal("125.00")

