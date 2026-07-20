"""
Thin data-access layer over the metadata SQLite database.

Keeping all SQL in one place makes it easy to swap SQLite for a real
warehouse (Postgres/SQL Server) later without touching parser or
reporting code.
"""
import json
import sqlite3
from contextlib import contextmanager

from src.db.schema import init_db


class MetadataRepository:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.execute("PRAGMA foreign_keys = ON;")
        init_db(self.conn)

    def close(self):
        self.conn.close()

    # ---------------------------------------------------------------- objects
    def upsert_object(self, object_name, object_type, source_path=None,
                       schema_name=None, parameters=None, description=None):
        cur = self.conn.cursor()
        cur.execute(
            """
            INSERT INTO objects (object_name, object_type, source_path, schema_name, parameters, description)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(object_name, object_type) DO UPDATE SET
                source_path = excluded.source_path,
                schema_name = excluded.schema_name,
                parameters = excluded.parameters,
                description = excluded.description
            """,
            (object_name, object_type, source_path, schema_name,
             json.dumps(parameters or []), description),
        )
        self.conn.commit()
        return self.get_object_id(object_name, object_type)

    def get_object_id(self, object_name, object_type):
        cur = self.conn.cursor()
        cur.execute(
            "SELECT object_id FROM objects WHERE object_name = ? AND object_type = ?",
            (object_name, object_type),
        )
        row = cur.fetchone()
        return row[0] if row else None

    def get_or_create_object(self, object_name, object_type, **kwargs):
        obj_id = self.get_object_id(object_name, object_type)
        if obj_id:
            return obj_id
        return self.upsert_object(object_name, object_type, **kwargs)

    def all_objects(self):
        cur = self.conn.cursor()
        cur.execute("SELECT object_id, object_name, object_type, source_path, schema_name, parameters, description FROM objects")
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    # ---------------------------------------------------------------- columns
    def add_column(self, object_id, column_name, is_sensitive=False, sensitivity_tag=None):
        cur = self.conn.cursor()
        cur.execute(
            """
            INSERT INTO columns (object_id, column_name, is_sensitive, sensitivity_tag)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(object_id, column_name) DO UPDATE SET
                is_sensitive = excluded.is_sensitive,
                sensitivity_tag = excluded.sensitivity_tag
            """,
            (object_id, column_name, int(is_sensitive), sensitivity_tag),
        )
        self.conn.commit()

    def columns_for_object(self, object_id):
        cur = self.conn.cursor()
        cur.execute(
            "SELECT column_name, is_sensitive, sensitivity_tag FROM columns WHERE object_id = ?",
            (object_id,),
        )
        return [
            {"column_name": r[0], "is_sensitive": bool(r[1]), "sensitivity_tag": r[2]}
            for r in cur.fetchall()
        ]

    # ------------------------------------------------------------ dependencies
    def add_dependency(self, source_object_id, target_object_id, relationship_type, evidence=None):
        cur = self.conn.cursor()
        cur.execute(
            """
            INSERT INTO dependencies (source_object_id, target_object_id, relationship_type, evidence)
            VALUES (?, ?, ?, ?)
            """,
            (source_object_id, target_object_id, relationship_type, evidence),
        )
        self.conn.commit()

    def all_dependencies(self):
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT d.dependency_id,
                   so.object_name AS source_name, so.object_type AS source_type,
                   to_.object_name AS target_name, to_.object_type AS target_type,
                   d.relationship_type, d.evidence
            FROM dependencies d
            JOIN objects so ON so.object_id = d.source_object_id
            JOIN objects to_ ON to_.object_id = d.target_object_id
            """
        )
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    # -------------------------------------------------------------- sensitive
    def add_sensitive_flow(self, object_id, column_name, sensitivity_tag, direction):
        cur = self.conn.cursor()
        cur.execute(
            """
            INSERT INTO sensitive_flows (object_id, column_name, sensitivity_tag, direction)
            VALUES (?, ?, ?, ?)
            """,
            (object_id, column_name, sensitivity_tag, direction),
        )
        self.conn.commit()

    def all_sensitive_flows(self):
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT o.object_name, o.object_type, sf.column_name, sf.sensitivity_tag, sf.direction
            FROM sensitive_flows sf
            JOIN objects o ON o.object_id = sf.object_id
            """
        )
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    # ---------------------------------------------------------------- errors
    def log_parse_error(self, source_path, object_type, error_message):
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO parse_errors (source_path, object_type, error_message) VALUES (?, ?, ?)",
            (source_path, object_type, str(error_message)),
        )
        self.conn.commit()

    def all_parse_errors(self):
        cur = self.conn.cursor()
        cur.execute("SELECT source_path, object_type, error_message FROM parse_errors")
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]


@contextmanager
def open_repository(db_path: str):
    repo = MetadataRepository(db_path)
    try:
        yield repo
    finally:
        repo.close()
