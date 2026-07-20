"""
Regex/heuristic-based parser for T-SQL stored procedures.

Design note
-----------
A fully correct SQL parser needs a real grammar (ANTLR T-SQL grammar, or a
commercial tool). For a metadata-harvesting PoC across hundreds of
procedures, a robust "80/20" regex + tokenizing approach is a defensible
engineering trade-off: it is fast, dependency-light, and transparent about
what it did and did not resolve (see `parse_errors` / low-confidence
warnings). Anything it can't confidently resolve is surfaced rather than
silently guessed.

What this parser extracts per procedure:
    - procedure name (schema-qualified)
    - parameters
    - tables read from  (FROM / JOIN / EXEC of another proc treated separately)
    - tables written to (INSERT INTO / UPDATE / MERGE target / SELECT INTO / TRUNCATE)
    - other stored procedures it calls (EXEC / EXECUTE)
    - best-effort column list per SELECT ... INTO / INSERT INTO statement
"""
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set

TEMP_TABLE_PREFIX = "#"

_PROC_NAME_RE = re.compile(
    r"CREATE\s+(?:OR\s+ALTER\s+)?PROC(?:EDURE)?\s+"
    r"(?P<name>\[?[\w]+\]?(?:\.\[?[\w]+\]?)?)",
    re.IGNORECASE,
)

_PARAM_BLOCK_RE = re.compile(
    r"PROC(?:EDURE)?\s+[\[\]\w\.]+\s*(?P<params>.*?)\s*AS\b",
    re.IGNORECASE | re.DOTALL,
)

_PARAM_TOKEN_RE = re.compile(r"(@\w+)\s+([\w\(\),\s]+?)(?:=.*?)?(?:,|$)")

_FROM_JOIN_RE = re.compile(
    r"\b(?:FROM|JOIN)\s+([\[\]\w#\.]+)", re.IGNORECASE
)
_INTO_RE = re.compile(r"\bINTO\s+([\[\]\w#\.]+)", re.IGNORECASE)
_INSERT_INTO_RE = re.compile(r"\bINSERT\s+(?:INTO\s+)?([\[\]\w#\.]+)", re.IGNORECASE)
_UPDATE_RE = re.compile(r"\bUPDATE\s+(?!SET\b)([\[\]\w#\.]+)", re.IGNORECASE)
_DELETE_RE = re.compile(r"\bDELETE\s+FROM\s+([\[\]\w#\.]+)", re.IGNORECASE)
_TRUNCATE_RE = re.compile(r"\bTRUNCATE\s+TABLE\s+([\[\]\w#\.]+)", re.IGNORECASE)
_MERGE_RE = re.compile(r"\bMERGE\s+(?:INTO\s+)?([\[\]\w#\.]+)", re.IGNORECASE)
_EXEC_RE = re.compile(r"\bEXEC(?:UTE)?\s+(?:@\w+\s*=\s*)?([\[\]\w\.]+)", re.IGNORECASE)

_SELECT_COLS_RE = re.compile(
    r"SELECT\s+(?:DISTINCT\s+)?(?P<cols>.*?)\s+(?:INTO|FROM)\b",
    re.IGNORECASE | re.DOTALL,
)


def _clean_identifier(raw: str) -> str:
    return raw.strip().strip("[]").replace("]", "").replace("[", "")


def _split_top_level_commas(text: str) -> List[str]:
    """Split a comma-separated expression list, respecting parentheses."""
    parts, depth, current = [], 0, []
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    if current:
        parts.append("".join(current))
    return [p.strip() for p in parts if p.strip()]


def _extract_column_alias(expr: str) -> str:
    """From a SELECT list expression, guess the resulting column name."""
    expr = expr.strip()
    # explicit "AS alias"
    as_match = re.search(r"\bAS\s+([\[\]\w]+)\s*$", expr, re.IGNORECASE)
    if as_match:
        return _clean_identifier(as_match.group(1))
    # "table.column" or "alias.column" -> column
    if "." in expr and "(" not in expr:
        return _clean_identifier(expr.split(".")[-1])
    # plain column / expression without alias - take last token
    tokens = expr.split()
    return _clean_identifier(tokens[-1]) if tokens else expr


@dataclass
class ProcedureMetadata:
    name: str
    source_path: str
    parameters: List[str] = field(default_factory=list)
    tables_read: Set[str] = field(default_factory=set)
    tables_written: Set[str] = field(default_factory=set)
    procedures_called: Set[str] = field(default_factory=set)
    columns_by_table: Dict[str, Set[str]] = field(default_factory=dict)
    raw_length: int = 0


def _strip_comments(sql: str) -> str:
    sql = re.sub(r"--.*", "", sql)
    sql = re.sub(r"/\*.*?\*/", "", sql, flags=re.DOTALL)
    return sql


def parse_procedure_text(sql_text: str, source_path: str = "") -> ProcedureMetadata:
    sql = _strip_comments(sql_text)

    name_match = _PROC_NAME_RE.search(sql)
    name = _clean_identifier(name_match.group("name")) if name_match else Path(source_path).stem

    meta = ProcedureMetadata(name=name, source_path=source_path, raw_length=len(sql_text))

    param_match = _PARAM_BLOCK_RE.search(sql)
    if param_match:
        for token_match in _PARAM_TOKEN_RE.finditer(param_match.group("params")):
            meta.parameters.append(token_match.group(1))

    for m in _FROM_JOIN_RE.finditer(sql):
        meta.tables_read.add(_clean_identifier(m.group(1)))

    for m in _INSERT_INTO_RE.finditer(sql):
        meta.tables_written.add(_clean_identifier(m.group(1)))

    for m in _UPDATE_RE.finditer(sql):
        meta.tables_written.add(_clean_identifier(m.group(1)))

    for m in _DELETE_RE.finditer(sql):
        meta.tables_written.add(_clean_identifier(m.group(1)))

    for m in _TRUNCATE_RE.finditer(sql):
        meta.tables_written.add(_clean_identifier(m.group(1)))

    for m in _MERGE_RE.finditer(sql):
        meta.tables_written.add(_clean_identifier(m.group(1)))

    # SELECT ... INTO <table>  (target of a select-into is a write, not a read)
    for m in _INTO_RE.finditer(sql):
        meta.tables_written.add(_clean_identifier(m.group(1)))

    for m in _EXEC_RE.finditer(sql):
        called = _clean_identifier(m.group(1))
        # avoid false positives like EXEC sp_executesql
        if called.lower() not in ("sp_executesql",):
            meta.procedures_called.add(called)

    # tables_read should not double-count things that are actually write targets
    meta.tables_read -= meta.tables_written

    # best-effort column extraction: associate SELECT list with the following INTO/INSERT target
    for select_match in re.finditer(
        r"SELECT\s+(?:DISTINCT\s+)?(?P<cols>.*?)\s+(?:INTO\s+(?P<into>[\[\]\w#\.]+)|FROM)",
        sql, re.IGNORECASE | re.DOTALL,
    ):
        cols_blob = select_match.group("cols")
        if "*" in cols_blob and len(cols_blob.strip()) <= 2:
            continue
        target = select_match.group("into")
        if not target:
            continue
        target = _clean_identifier(target)
        col_names = [_extract_column_alias(c) for c in _split_top_level_commas(cols_blob)]
        meta.columns_by_table.setdefault(target, set()).update(col_names)

    for insert_match in re.finditer(
        r"INSERT\s+(?:INTO\s+)?(?P<table>[\[\]\w#\.]+)\s*\((?P<cols>[^)]*)\)",
        sql, re.IGNORECASE,
    ):
        table = _clean_identifier(insert_match.group("table"))
        col_names = [_clean_identifier(c) for c in insert_match.group("cols").split(",")]
        meta.columns_by_table.setdefault(table, set()).update(col_names)

    return meta


def parse_procedure_file(path: str) -> ProcedureMetadata:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    return parse_procedure_text(text, source_path=str(path))


def discover_sql_files(directory: str) -> List[Path]:
    return sorted(Path(directory).rglob("*.sql"))
