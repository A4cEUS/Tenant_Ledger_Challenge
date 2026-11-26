# Tenant Ledger API
Install: `pip install -r requirements.txt`
Init & Seed DB: `python seed.py` (creates SQLite `ledger.db` and sample firms/accounts)
Run API: `uvicorn app.main:app --reload`
Run Tests: `pytest -v`

