"""Loopback-only FastAPI adapter for an educational, fictional TOCTOU lab.

This is NOT a production service. The vulnerable route intentionally breaks a
basket quantity invariant. Only run it on localhost.
"""
import sqlite3
import tempfile
import threading
from pathlib import Path
from contextlib import closing

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

LIMIT = 100
OWNER = "lab-account-a"
ITEM = 1
START = 90


class Increment(BaseModel):
    delta: int = Field(default=10, ge=1, le=10)


def connect(path):
    connection = sqlite3.connect(path, timeout=10.0, isolation_level=None)
    connection.execute("PRAGMA busy_timeout=10000")
    return connection


def create_app(database_path=None):
    """Create isolated application + SQLite DB. Tests pass a temporary DB path."""
    if database_path is None:
        workdir = Path(tempfile.mkdtemp(prefix="appsec-http-race-"))
        database_path = str(workdir / "basket.sqlite3")
    app = FastAPI(title="Fictional E-commerce TOCTOU Lab", version="2.0")
    barrier = threading.Barrier(2)
    admin_lock = threading.Lock()
    with closing(connect(database_path)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS cart_items (id INTEGER PRIMARY KEY, owner_id TEXT NOT NULL, quantity INTEGER NOT NULL)")
        db.execute("INSERT OR IGNORE INTO cart_items(id, owner_id, quantity) VALUES (?, ?, ?)", (ITEM, OWNER, START))

    @app.get("/basket")
    def basket():
        # This GET is the independent state Oracle. It reads a fresh connection.
        with closing(connect(database_path)) as db:
            quantity = db.execute("SELECT quantity FROM cart_items WHERE id=? AND owner_id=?", (ITEM, OWNER)).fetchone()[0]
        return {"item_id": ITEM, "owner": OWNER, "quantity": quantity, "limit": LIMIT,
                "invariant": "VIOLATED" if quantity > LIMIT else "RESPECTED"}

    @app.post("/lab/reset")
    def reset():
        # Call only between scenarios; do not reset while requests are in flight.
        with admin_lock:
            with closing(connect(database_path)) as db:
                db.execute("UPDATE cart_items SET quantity=? WHERE id=? AND owner_id=?", (START, ITEM, OWNER))
            barrier.reset()
        return {"quantity": START, "limit": LIMIT}

    @app.post("/basket/increment/vulnerable")
    def vulnerable(body: Increment):
        if body.delta != 10:
            raise HTTPException(422, "This synchronized demo requires delta=10")
        with closing(connect(database_path)) as db:
            current = db.execute("SELECT quantity FROM cart_items WHERE id=? AND owner_id=?", (ITEM, OWNER)).fetchone()[0]
            allowed = current + body.delta <= LIMIT
            try:
                # Intentionally synchronize two independent reads: a deterministic stale-check race.
                barrier.wait(timeout=5)
            except threading.BrokenBarrierError:
                raise HTTPException(503, "Send exactly two concurrent vulnerable requests")
            if not allowed:
                raise HTTPException(409, "Quantity limit exceeded")
            db.execute("UPDATE cart_items SET quantity=quantity+? WHERE id=? AND owner_id=?", (body.delta, ITEM, OWNER))
            return {"accepted": True, "validated_quantity": current}

    @app.post("/basket/increment/safe")
    def safe(body: Increment):
        with closing(connect(database_path)) as db:
            result = db.execute(
                "UPDATE cart_items SET quantity=quantity+? "
                "WHERE id=? AND owner_id=? AND quantity+?<=?",
                (body.delta, ITEM, OWNER, body.delta, LIMIT),
            )
        if result.rowcount != 1:
            raise HTTPException(409, "Quantity limit exceeded")
        return {"accepted": True}

    return app


app = create_app()
