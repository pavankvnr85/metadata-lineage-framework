"""
Metadata catalog schema.

This models the core of a lightweight metadata catalog, loosely aligned with
DAMA-DMBOK metadata management concepts: assets, physical structure (columns),
lineage relationships (edges), and sensitive-data classification.
"""

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS objects (
        object_id       INTEGER PRIMARY KEY AUTOINCREMENT,
        object_name     TEXT NOT NULL,
        object_type     TEXT NOT NULL,   -- STORED_PROCEDURE | SSIS_PACKAGE | TABLE | FLAT_FILE
        source_path     TEXT,
        schema_name     TEXT,
        parameters      TEXT,            -- JSON list, procedures only
        description     TEXT,
        UNIQUE(object_name, object_type)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS columns (
        column_id       INTEGER PRIMARY KEY AUTOINCREMENT,
        object_id       INTEGER NOT NULL REFERENCES objects(object_id),
        column_name     TEXT NOT NULL,
        is_sensitive    INTEGER DEFAULT 0,
        sensitivity_tag TEXT,             -- e.g. PII, PHI, PCI, FINANCIAL
        UNIQUE(object_id, column_name)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS dependencies (
        dependency_id   INTEGER PRIMARY KEY AUTOINCREMENT,
        source_object_id      INTEGER NOT NULL REFERENCES objects(object_id),
        target_object_id      INTEGER NOT NULL REFERENCES objects(object_id),
        relationship_type     TEXT NOT NULL,  -- READS_FROM | WRITES_TO | CALLS | ORCHESTRATES
        evidence              TEXT             -- snippet of source text supporting the edge
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS sensitive_flows (
        flow_id         INTEGER PRIMARY KEY AUTOINCREMENT,
        object_id       INTEGER NOT NULL REFERENCES objects(object_id),
        column_name     TEXT NOT NULL,
        sensitivity_tag TEXT NOT NULL,
        direction       TEXT NOT NULL   -- SOURCE | TARGET
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS parse_errors (
        error_id        INTEGER PRIMARY KEY AUTOINCREMENT,
        source_path     TEXT NOT NULL,
        object_type     TEXT NOT NULL,
        error_message   TEXT NOT NULL
    );
    """,
]

INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_columns_object ON columns(object_id);",
    "CREATE INDEX IF NOT EXISTS idx_dependencies_source ON dependencies(source_object_id);",
    "CREATE INDEX IF NOT EXISTS idx_dependencies_target ON dependencies(target_object_id);",
    "CREATE INDEX IF NOT EXISTS idx_sensitive_object ON sensitive_flows(object_id);",
]


def init_db(conn):
    """Create all tables/indexes on the given sqlite3 connection."""
    cur = conn.cursor()
    for stmt in SCHEMA_STATEMENTS:
        cur.execute(stmt)
    for stmt in INDEX_STATEMENTS:
        cur.execute(stmt)
    conn.commit()
