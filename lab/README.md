# TOCTOU Shopping-Cart Lab

Standalone local demonstration with no third-party dependencies and no network traffic.

```bash
python3 race_lab.py
python3 race_lab.py --mode vulnerable
python3 race_lab.py --mode safe
```

The vulnerable flow reads `90` in both workers, checks `+10 <= 100`, and then performs two separate increments, resulting in **110**. A `threading.Barrier` makes the stale reads reproducible. The safe flow uses a single atomic conditional SQL `UPDATE` and results in **100**; only one request is accepted.

The displayed `200` / `409` strings are **local function outputs**, not HTTP server responses. The independent Oracle is a new SQL query after both workers finish.

Each run uses its own temporary SQLite database, which is deleted automatically.
