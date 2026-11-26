# AI Usage

## Tools Used

- **Antigravity:** Used as an AI coding assistant for implementation support, debugging
- **Developer involvement:** I defined the implementation scope, prioritised business-critical requirements, reviewed generated code, evaluated technical trade-offs and verified the final behaviour against the challenge requirements.

## Development Approach

I started by reviewing the challenge specification and identifying the requirements that were most important within the one-hour time constraint.

I prioritised:
- Multi-tenant isolation and API-key authentication.
- Financial correctness using `Decimal`.
- Database-enforced duplicate detection.
- Atomic transaction processing and partial-success bulk imports.
- Historical balance calculations.
- Basic audit logging and meaningful test coverage.

I used Antigravity to accelerate implementation while retaining responsibility for the overall technical direction and feature prioritisation.

## Key Prompts and AI Assistance

1. Provided the `tenant-ledger-challenge.html` specification and requested a production-minded but realistically scoped implementation.
2. Refined the implementation scope to focus on critical requirements rather than introducing unnecessary infrastructure or abstractions.
3. Used targeted prompts to address transaction processing, tenant isolation, idempotency, bulk imports and historical balances.
4. Used AI assistance to investigate compatibility issues, review implementation decisions and generate test scenarios.

## Developer Review and Engineering Decisions

The following decisions were reviewed during development:

- **Architecture:** Kept the application intentionally compact with a seven-file application structure instead of introducing unnecessary repository and service abstraction layers.
- **Database:** Chose synchronous SQLAlchemy 2.0 and `Numeric(18, 4)` to keep the implementation understandable while maintaining monetary precision.
- **Idempotency:** Used a database-level unique constraint combined with savepoint-based `IntegrityError` handling instead of relying only on application-level duplicate checks.
- **Bulk imports:** Chose independent row-level processing so invalid records would not prevent unrelated valid transactions from being imported.
- **Balance calculation:** Used ledger aggregation instead of maintaining a separately updated account balance.
- **Infrastructure:** Retained SQLite for the time-constrained local implementation and documented PostgreSQL as the intended production database.

## Review, Corrections and Verification

During implementation, particular attention was given to:

- Python 3.10 compatibility, including the use of `datetime.timezone.utc`.
- UTC normalisation to handle SQLite's timezone behaviour when comparing persisted and incoming timestamps.
- Tenant scoping across transaction and account queries.
- Database uniqueness constraints and duplicate-request handling.
- Atomic creation of ledger entries for transfers.
- Independent validation and processing of bulk-import rows.

The implementation was verified using the available SQLite test environment with foreign-key enforcement enabled.

The final test execution was:

`pytest -v`

**Result: 15 passed.**

The seed script was also executed and inspected.

## Known Limitations and Future Improvements

Some features were deliberately left outside the initial scope to prioritise correctness of the core workflows:

- Transaction reversals and correction workflows.
- Monthly financial reporting.
- Audit-history retrieval endpoints.
- PostgreSQL-specific concurrency testing.
- Multiple API credentials and key rotation per firm.

These are documented as potential follow-up improvements rather than being represented as completed features.

## Final Note

AI assistance was used to accelerate implementation, but the engineering scope, prioritisation, architectural trade-offs, review and final verification were treated as developer responsibilities.

The objective was to use AI as a development aid while maintaining an understanding of the financial, security and data-integrity decisions behind the implementation.