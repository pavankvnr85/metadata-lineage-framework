# Metadata Extraction & Lineage Framework

A Python framework that scans T-SQL stored procedures and SSIS packages,
builds a searchable metadata catalog, derives a dependency/lineage graph,
flags sensitive data flows (PII/PHI/PCI/FINANCIAL), and auto-generates
documentation — with zero manual annotation.

## What it does

```
sample_data/
  stored_procedures/*.sql   ─┐
  ssis_packages/*.dtsx      ─┼─► parsers ─► SQLite metadata catalog ─► networkx graph ─┬─► Markdown docs
                             │                                                          ├─► interactive HTML lineage graph
                             │                                                          └─► sensitive data report
```

1. **Parse** every `.sql` procedure and `.dtsx` SSIS package, extracting:
   - object name, parameters, source file
   - tables/files read from and written to
   - other stored procedures called (`EXEC`)
   - child packages orchestrated (`Execute Package Task`)
   - best-effort column lists per table touched
2. **Populate a metadata catalog** (SQLite: `objects`, `columns`,
   `dependencies`, `sensitive_flows`, `parse_errors`) — swappable for
   Postgres/SQL Server later since all SQL lives in one repository class.
3. **Build a dependency graph** (networkx) across all objects and run
   upstream/downstream impact analysis on it ("what breaks if I change
   this table?").
4. **Classify sensitive data** by column name (PII / PHI / PCI /
   FINANCIAL) and trace which procedures/packages touch it, and in which
   direction (source vs. target).
5. **Generate documentation automatically**: an overview index, one page
   per object with its dependencies and impact radius, a sensitive-data
   flow report, a parse-error log, and a self-contained interactive HTML
   lineage graph.

## Quickstart

```bash
git clone <this-repo>
cd metadata-lineage-framework
python -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install -r requirements.txt

python run_demo.py
```

That parses the bundled sample data and writes everything to `output/`:

```
output/
  metadata.db                    # SQLite catalog — query it directly if you like
  docs/
    index.md                     # start here
    objects/<name>.md            # one page per procedure/package/table
    sensitive_data_report.md
    parse_errors.md
    lineage_graph.html           # open in any browser, no server needed
```

Run the tests:

```bash
pytest tests/ -v
```

### Using it against real files

```bash
python -m src.cli scan --sql-dir /path/to/procedures --ssis-dir /path/to/dtsx --output output
python -m src.cli impact --db output/metadata.db --object "DWH.dbo.DimCustomer"
```

`impact` prints every upstream object that feeds a given table/procedure and
every downstream object that would be affected if it changed — the exact
question a "why does this report look wrong" investigation starts with.

## Design decisions & known limitations (read this before judging the parser)

I'd rather be upfront about the trade-offs than pretend this is
production-grade — it isn't, and it doesn't need to be for a PoC:

- **Parsing strategy**: regex/heuristic extraction, not a full T-SQL
  grammar (ANTLR) or SSIS SDK. At 400+ procedures, a "80/20" parser that's
  fast, dependency-light, and transparent about failures is a defensible
  engineering choice — but it will misparse unusual dynamic SQL, nested
  subqueries used as table references, or heavily obfuscated code. Every
  parse failure is logged to `parse_errors`, not silently swallowed.
- **Temp tables** (`#Staging...`) are modeled as first-class nodes to show
  intermediate transformation steps. In real SQL Server, local temp tables
  don't persist across procedure calls the way this graph implies — a
  production version would either scope them per-procedure or track them
  as pipeline stages rather than shared nodes.
- **Sensitive data classification is column-name-based**, not value-based.
  It will flag `SSN`/`Email`/`CreditCardNumber`-style names but won't catch
  sensitive data hiding in ambiguously-named columns. A production version
  would add value-level sampling/profiling (e.g. regex over sampled data,
  or a proper DLP tool) layered on top of this naming-convention pass.
- **Dynamic SQL** (`sp_executesql`, string-built queries) is intentionally
  not resolved — flagging it for manual review is safer than guessing.
- **SSIS parsing** matches elements by local tag name (ignoring namespace
  prefixes) to stay resilient across SSIS 2012–2022 project versions, but
  it currently reads Data Flow source/destination components and Execute
  SQL/Execute Package tasks — not every task type (e.g. Script Tasks,
  which can hide arbitrary logic, are out of scope for a PoC).

None of these are hidden — `output/docs/parse_errors.md` and this section
exist specifically so a reviewer can see exactly what the tool is and isn't
confident about, rather than trusting a black box.

## What I'd do next for a production version

- Swap SQLite for a shared Postgres/SQL Server catalog so multiple teams
  can query it (the repository layer already isolates all SQL for this)
- Add incremental scanning (hash-based change detection) instead of a full
  re-parse every run
- Move from regex to a real T-SQL grammar for the ~5-10% of procedures
  regex can't confidently resolve
- Add value-level sensitive-data profiling, not just name matching
- Wire the `scan` command into CI so the catalog and docs stay current
  automatically whenever procedures/packages change

## Repo structure

```
src/
  parsers/        sql_parser.py, ssis_parser.py
  db/              schema.py, repository.py
  lineage/         graph_builder.py, sensitive_data.py
  reporting/       doc_generator.py, visualizer.py
  harvester.py     orchestrates parsing -> catalog population
  cli.py           scan / impact commands
sample_data/       6 sample procedures + 3 sample SSIS packages (synthetic)
tests/             pytest suite for parsers + classifier
run_demo.py        one-command end-to-end demo
```

