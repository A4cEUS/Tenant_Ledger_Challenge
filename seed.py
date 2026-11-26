"""Seed script to populate sample firms and client accounts for local testing."""

from sqlalchemy import select

from app.auth import hash_api_key
from app.database import SessionLocal, init_db
from app.models import Account, Firm

SAMPLE_FIRMS = [
    {
        "name": "Northbridge Advisory",
        "api_key": "nb-rw-secret-key-001",
        "access_role": "read_write",
        "accounts": [("NB-CLIENT-001", "USD"), ("NB-CLIENT-002", "USD")],
    },
    {
        "name": "Northbridge Advisory (Read-Only)",
        "api_key": "nb-ro-secret-key-001",
        "access_role": "read_only",
        "accounts": [],
    },
    {
        "name": "Oakwood Wealth",
        "api_key": "ow-rw-secret-key-002",
        "access_role": "read_write",
        "accounts": [("OW-CLIENT-001", "USD"), ("OW-CLIENT-002", "EUR")],
    },
]


def seed() -> None:
    init_db()
    with SessionLocal() as db:
        for spec in SAMPLE_FIRMS:
            key_hash = hash_api_key(spec["api_key"])
            firm = db.scalar(select(Firm).where(Firm.api_key_hash == key_hash))
            if firm is None:
                firm = Firm(
                    name=spec["name"],
                    api_key_hash=key_hash,
                    access_role=spec["access_role"],
                )
                db.add(firm)
                db.flush()

            for client_ref, currency in spec["accounts"]:
                existing = db.scalar(
                    select(Account).where(
                        Account.firm_id == firm.id,
                        Account.client_ref == client_ref,
                    )
                )
                if existing is None:
                    db.add(Account(firm_id=firm.id, client_ref=client_ref, currency=currency))

        db.commit()

    print("Seeded sample firms and accounts:")
    for spec in SAMPLE_FIRMS:
        print(f"  - {spec['name']} ({spec['access_role']}): X-API-Key={spec['api_key']}")


if __name__ == "__main__":
    seed()

