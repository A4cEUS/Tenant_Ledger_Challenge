from fastapi.testclient import TestClient


def test_tenant_a_cannot_read_tenant_b_transaction(client: TestClient, seeded_tenants: dict) -> None:
    created = client.post(
        "/api/v1/transactions",
        headers=seeded_tenants["beta_rw"],
        json={
            "client_ref": "BETA-1",
            "transaction_type": "deposit",
            "amount": "500.00",
            "currency": "USD",
            "source": "custodian",
            "external_transaction_id": "beta-tx-1",
        },
    )
    assert created.status_code == 201
    beta_tx_id = created.json()["id"]

    # Alpha cannot fetch Beta's transaction by ID
    r_detail = client.get(f"/api/v1/transactions/{beta_tx_id}", headers=seeded_tenants["alpha_rw"])
    assert r_detail.status_code == 404

    # Alpha's transaction list does not include Beta's transaction
    r_list = client.get("/api/v1/transactions", headers=seeded_tenants["alpha_rw"])
    assert r_list.status_code == 200
    assert all(tx["id"] != beta_tx_id for tx in r_list.json())


def test_tenant_a_cannot_access_tenant_b_account(client: TestClient, seeded_tenants: dict) -> None:
    r_bal = client.get("/api/v1/accounts/BETA-1/balance", headers=seeded_tenants["alpha_rw"])
    assert r_bal.status_code == 404

    r_post = client.post(
        "/api/v1/transactions",
        headers=seeded_tenants["alpha_rw"],
        json={
            "client_ref": "BETA-1",
            "transaction_type": "deposit",
            "amount": "100.00",
            "currency": "USD",
            "source": "api",
            "external_transaction_id": "cross-tenant-1",
        },
    )
    assert r_post.status_code == 404


def test_read_only_key_cannot_create_transactions(client: TestClient, seeded_tenants: dict) -> None:
    r_single = client.post(
        "/api/v1/transactions",
        headers=seeded_tenants["alpha_ro"],
        json={
            "client_ref": "ALPHA-1",
            "transaction_type": "deposit",
            "amount": "100.00",
            "currency": "USD",
            "source": "api",
            "external_transaction_id": "ro-tx-1",
        },
    )
    assert r_single.status_code == 403

    r_bulk = client.post(
        "/api/v1/transactions/bulk",
        headers=seeded_tenants["alpha_ro"],
        json={
            "transactions": [
                {
                    "client_ref": "ALPHA-1",
                    "transaction_type": "deposit",
                    "amount": "100.00",
                    "currency": "USD",
                    "source": "api",
                    "external_transaction_id": "ro-bulk-1",
                }
            ]
        },
    )
    assert r_bulk.status_code == 403

