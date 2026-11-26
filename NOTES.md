# Engineering Notes
- **Implemented:** API-key auth (SHA-256 hashed, `read_write`/`read_only`), tenant-scoped queries, `Decimal` ledger (`deposit`, `withdrawal`, `fee`, `transfer`), DB-enforced idempotency `(firm_id, source, external_transaction_id)`, partial-success bulk import (max 100 rows), `as_of` balance calculation, and atomic `AuditEvent` logging.
- **Architecture:** Compact FastAPI + synchronous SQLAlchemy 2.0 + Pydantic v2; append-only `transactions` and `ledger_entries` with balances derived from `SUM(signed_amount)` rather than a mutable balance column.
- **Skipped:** Transaction reversals, monthly financial summaries, audit query endpoints, and per-firm rate limiting—deferred to keep the 1-hour core reliable.
- **Risks:** No insufficient-funds check (accounts can go negative); `Firm` has one key/role per row (no key rotation); unsalted SHA-256 assumes high-entropy API keys; SQLite `Numeric` lacks native fixed-point arithmetic compared to PostgreSQL.
- **100x Load Limits:** Unbounded `SUM(signed_amount)` degrades on high-volume accounts without periodic balance snapshots; SQLite single-writer lock contends under concurrent writes (use PostgreSQL + pooling); per-row bulk commits should be batched or queued.

