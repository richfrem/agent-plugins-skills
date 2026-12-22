"""One immutable database or private PostgreSQL schema per scoped release."""

import json
import os
import sqlite3
import sys
import unicodedata
from pathlib import Path

_BUILDING_SCRIPTS = Path(__file__).resolve().parents[2] / "building-ontologies" / "scripts"
if _BUILDING_SCRIPTS.is_dir() and str(_BUILDING_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_BUILDING_SCRIPTS))

from constants import EXCHANGE_DSN

DDL = """
CREATE TABLE snapshot(version integer primary key, metadata text not null);
CREATE TABLE terms(id text primary key, payload text not null);
CREATE TABLE labels(term text references terms, normalized text not null);
CREATE INDEX alias_idx ON labels(normalized);
CREATE TABLE edges(id text primary key references terms, origin text references terms, target text references terms);
CREATE INDEX outgoing ON edges(origin);
CREATE INDEX incoming ON edges(target);
CREATE TABLE claims(id text primary key, payload text not null);
CREATE TABLE sources(id text primary key, payload text not null);
CREATE TABLE evidence(claim text references claims, source text references sources, primary key(claim,source));
CREATE INDEX by_source ON evidence(source)
"""
TABLES = ("terms", "claims", "sources")


def normalize(s):
    return unicodedata.normalize("NFKC", s).casefold().strip()


def query(db, sql, *args):
    if not isinstance(db, sqlite3.Connection):
        sql = sql.replace("?", "%s")
    return db.execute(sql, args)


def read(db):
    model = json.loads(db.execute("SELECT metadata FROM snapshot").fetchone()[0])
    for table in TABLES:
        model[table] = {
            k: json.loads(v)
            for k, v in db.execute(f"SELECT id,payload FROM {table} ORDER BY id")
        }
    return model


def lookup(db, kind, value):
    if kind == "alias":
        return list(
            query(
                db,
                "SELECT DISTINCT term FROM labels WHERE normalized=? ORDER BY term",
                normalize(value),
            )
        )
    if kind == "neighbors":
        return list(
            query(
                db,
                "SELECT origin,id,target FROM edges WHERE origin=? OR target=? ORDER BY id",
                value,
                value,
            )
        )
    return [
        (k, json.loads(c), sid, json.loads(s))
        for k, c, sid, s in query(
            db,
            "SELECT c.id,c.payload,s.id,s.payload FROM evidence e JOIN claims c ON c.id=e.claim JOIN sources s ON s.id=e.source WHERE c.id=? ORDER BY s.id",
            value,
        )
    ]


def populate(db, m):
    for stmt in DDL.split(";"):
        db.execute(stmt)
    query(
        db,
        "INSERT INTO snapshot VALUES (?,?)",
        m["version"],
        json.dumps({k: v for k, v in m.items() if k not in TABLES}),
    )
    for table in TABLES:
        for key, row in m[table].items():
            query(
                db,
                f"INSERT INTO {table} VALUES (?,?)",
                key,
                json.dumps(row, sort_keys=True),
            )
    for key, t in m["terms"].items():
        for label in [*t["labels"].values(), *(a["text"] for a in t["aliases"])]:
            query(db, "INSERT INTO labels VALUES (?,?)", key, normalize(label))
        if "from" in t:
            query(db, "INSERT INTO edges VALUES (?,?,?)", key, t["from"], t["to"])
    for key, c in m["claims"].items():
        for sid in c["evidence"]:
            query(db, "INSERT INTO evidence VALUES (?,?)", key, sid)
    parity(db, m)


def parity(db, m):
    if read(db) != m:
        raise ValueError("snapshot mismatch")
    aliases = {}
    edges = []
    for k, t in m["terms"].items():
        for name in list(t["labels"].values()) + [a["text"] for a in t["aliases"]]:
            aliases.setdefault(normalize(name), set()).add(k)
        if "from" in t:
            edges.append((t["from"], k, t["to"]))
    for name, keys in aliases.items():
        if lookup(db, "alias", name) != sorted((k,) for k in keys):
            raise ValueError("alias mismatch")
    if sorted(db.execute("SELECT origin,id,target FROM edges")) != sorted(edges):
        raise ValueError("edge mismatch")
    for k, c in m["claims"].items():
        if lookup(db, "evidence", k) != [
            (k, c, s, m["sources"][s]) for s in c["evidence"]
        ]:
            raise ValueError("source mismatch")


def sqlite(path, m):
    db = sqlite3.connect(path)
    try:
        with db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN")
            populate(db, m)
    finally:
        db.close()


def postgres(m, checksum, request=None):
    import psycopg
    from psycopg import sql

    schema = "ontology_" + checksum[:48]
    with psycopg.connect(os.environ[EXCHANGE_DSN]) as db:
        if request is None:
            db.execute(
                sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema))
            )
            db.execute(
                sql.SQL("REVOKE ALL ON SCHEMA {} FROM PUBLIC").format(
                    sql.Identifier(schema)
                )
            )
        else:
            db.execute("SET TRANSACTION READ ONLY")
        db.execute(
            sql.SQL("SET LOCAL search_path TO {}, pg_temp").format(
                sql.Identifier(schema)
            )
        )
        if request is not None:
            return lookup(db, *request)
        if db.execute("SELECT to_regclass('snapshot')").fetchone()[0] is None:
            populate(db, m)
        else:
            parity(db, m)
        db.execute(
            sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA {} FROM PUBLIC").format(
                sql.Identifier(schema)
            )
        )
    return schema
