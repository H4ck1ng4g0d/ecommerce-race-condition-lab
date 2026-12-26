#!/usr/bin/env python3
"""Local-only educational TOCTOU laboratory. Python stdlib only.

Two concurrent increments of +10 begin at 90, with a cap of 100.
Vulnerable path: separate read/check and increment, synchronized to exhibit TOCTOU.
Safe path: one conditional UPDATE with owner check, run on the same initial state.
"""
import argparse
import os
import sqlite3
import tempfile
import threading
from pathlib import Path

LIMIT = 100
OWNER = "lab-account-a"
ITEM = 1


def connect(path):
    con = sqlite3.connect(path, timeout=10.0, isolation_level=None)
    con.execute("PRAGMA busy_timeout=10000")
    return con


def initialize(path):
    with connect(path) as con:
        con.execute("CREATE TABLE cart_items (id INTEGER PRIMARY KEY, owner_id TEXT NOT NULL, quantity INTEGER NOT NULL)")
        con.execute("INSERT INTO cart_items(id, owner_id, quantity) VALUES (?, ?, ?)", (ITEM, OWNER, 90))


def oracle(path):
    with connect(path) as con:
        row = con.execute("SELECT quantity FROM cart_items WHERE id=? AND owner_id=?", (ITEM, OWNER)).fetchone()
        return row[0]


def vulnerable_worker(path, barrier, results, index):
    with connect(path) as con:
        current = con.execute("SELECT quantity FROM cart_items WHERE id=? AND owner_id=?", (ITEM, OWNER)).fetchone()[0]
        permitted = current + 10 <= LIMIT
        # Synchronize AFTER the independent reads; both have observed the same old value.
        barrier.wait(timeout=10)
        if permitted:
            # The increment is individually atomic, but the prior limit check is stale.
            con.execute("UPDATE cart_items SET quantity=quantity+10 WHERE id=? AND owner_id=?", (ITEM, OWNER))
            results[index] = "200 accepted (validated stale quantity=%d)" % current
        else:
            results[index] = "409 denied"


def safe_worker(path, barrier, results, index):
    with connect(path) as con:
        barrier.wait(timeout=10)
        cursor = con.execute(
            "UPDATE cart_items SET quantity=quantity+10 "
            "WHERE id=? AND owner_id=? AND quantity+10<=?",
            (ITEM, OWNER, LIMIT),
        )
        results[index] = "200 accepted" if cursor.rowcount == 1 else "409 denied"


def run(mode):
    with tempfile.TemporaryDirectory(prefix="appsec-race-lab-") as directory:
        path = str(Path(directory) / "lab.sqlite3")
        initialize(path)
        before = oracle(path)
        barrier = threading.Barrier(2)
        results = [None, None]
        fn = vulnerable_worker if mode == "vulnerable" else safe_worker
        threads = [threading.Thread(target=fn, args=(path, barrier, results, i)) for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)
        if any(t.is_alive() for t in threads):
            raise RuntimeError("Unexpected thread deadlock")
        after = oracle(path)
        print("mode=%s; baseline=%d; limit=%d; requests=+10,+10" % (mode, before, LIMIT))
        for i, result in enumerate(results, start=1):
            print("request_%s: %s" % (i, result))
        print("independent_oracle=%d; invariant=%s" % (after, "VIOLATED" if after > LIMIT else "RESPECTED"))
        return after


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("vulnerable", "safe", "both"), default="both")
    args = parser.parse_args()
    if args.mode == "both":
        assert run("vulnerable") == 110
        print("---")
        assert run("safe") == 100
    else:
        expected = 110 if args.mode == "vulnerable" else 100
        assert run(args.mode) == expected
