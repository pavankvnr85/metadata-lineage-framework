# Architecture

## Pipeline overview

```
                    ┌─────────────────────┐
  .sql files  ───►  │  sql_parser.py       │──┐
                    └─────────────────────┘  │
                                              │      ┌───────────────┐      ┌───────────────────┐
                    ┌─────────────────────┐  ├───►  │ harvester.py   │───►  │ MetadataRepository │ (SQLite)
  .dtsx files ───►  │  ssis_parser.py      │──┘      │ (orchestrator) │      └───────────────────┘
                    └─────────────────────┘          └───────────────┘                │
                                                                                       ▼
                                                                        ┌───────────────────────────┐
                                                                        │ lineage/graph_builder.py   │
                                                                        │ (networkx DiGraph)         │
                                                                        └───────────────────────────┘
                                                                                       │
                                                          ┌────────────────────────────┼─────────────────────────┐
                                                          ▼                            ▼                         ▼
                                             reporting/doc_generator.py   reporting/visualizer.py    lineage/sensitive_data.py
                                             (Markdown docs)              (interactive HTML graph)    (PII/PHI/PCI tagging)
```

## Why this shape

**Parsers are pure functions.** `parse_procedure_text(sql: str) ->
ProcedureMetadata` and `parse_ssis_text(xml: str) -> SsisPackageMetadata`
take text in, return a dataclass out. No I/O, no database access. This
makes them trivial to unit test (see `tests/`) and easy to swap out later
(e.g. replace the regex SQL parser with an ANTLR-based one without
touching anything downstream).

**The catalog is the single source of truth.** Everything downstream —
graph, docs, sensitive data report — is derived *from the SQLite catalog*,
not from the parser output directly. That means you can re-run reporting
without re-parsing, query the catalog directly with SQL for ad-hoc
questions, and eventually swap SQLite for a shared database without
touching the parsers or reporting code (`MetadataRepository` is the only
place that knows it's SQLite).

**The graph is a derived view, not stored state.** `build_graph()`
reconstructs a networkx `DiGraph` from the catalog every time it's needed.
This keeps the database schema simple (just rows) while still supporting
graph algorithms (ancestors/descendants for impact analysis, cycle
detection) for free from networkx.

**Object types are explicit, not inferred.** Every catalog row has an
`object_type` (`STORED_PROCEDURE`, `SSIS_PACKAGE`, `TABLE`, `FLAT_FILE`) so
a table and a procedure can never collide even if they share a name, and
the graph/report layers can style, filter, and describe each type
correctly.

## Data model (SQLite)

- `objects` — every procedure, package, table, and flat file discovered.
  Uniquely keyed on `(object_name, object_type)` so re-running a scan
  updates existing rows instead of duplicating them.
- `columns` — column-level metadata, one row per `(object_id, column_name)`,
  tagged `is_sensitive` / `sensitivity_tag` if it matched a classification
  pattern.
- `dependencies` — directed edges: `source_object_id --[relationship_type]-->
  target_object_id`, where `relationship_type` is one of `READS_FROM`,
  `WRITES_TO`, `CALLS`, `ORCHESTRATES`. `evidence` stores a short snippet
  explaining *why* the edge was inferred, for auditability.
- `sensitive_flows` — which object touched which sensitive column, and in
  which direction (`SOURCE`/`TARGET`), independent of the `columns` table
  so the same column can show up against multiple procedures.
- `parse_errors` — anything that failed to parse, so failures are visible
  in the generated docs rather than silently dropped.

## Extending the parsers

Both parsers are deliberately regex/heuristic-based rather than full
grammar parsers (see the README's "known limitations" section for the
reasoning). If you want to improve accuracy for a specific pattern:

1. Add a failing test case to `tests/test_sql_parser.py` or
   `tests/test_ssis_parser.py` first.
2. Extend the relevant regex or add a new extraction pass in
   `sql_parser.py` / `ssis_parser.py`.
3. Re-run `pytest tests/ -v` — all existing tests must keep passing.

## Extending sensitive-data classification

`src/lineage/sensitive_data.py` holds an ordered list of
`(tag, compiled_regex)` pairs matched against column names. Add a new
pattern (or a new tag category entirely) there — nothing else needs to
change, since `harvester.py` calls `classify_columns()` generically for
every column it discovers.
