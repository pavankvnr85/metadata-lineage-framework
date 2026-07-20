"""
Orchestrates the end-to-end metadata harvest:

    SQL procedures  ---\
                         >--- metadata catalog (SQLite) ---> lineage graph ---> docs
    SSIS packages   ---/

This is the module the CLI calls. It is also usable directly from a
notebook or another script for ad-hoc analysis.
"""
import logging
from pathlib import Path

from src.db.repository import MetadataRepository
from src.lineage.sensitive_data import classify_columns
from src.parsers.sql_parser import discover_sql_files, parse_procedure_file
from src.parsers.ssis_parser import discover_ssis_files, parse_ssis_file

logger = logging.getLogger("harvester")


def _register_table(repo: MetadataRepository, table_name: str) -> int:
    obj_type = "FLAT_FILE" if table_name.startswith("FILE::") else "TABLE"
    display_name = table_name.replace("FILE::", "") if obj_type == "FLAT_FILE" else table_name
    return repo.get_or_create_object(display_name, obj_type)


def harvest_sql_procedures(repo: MetadataRepository, sql_dir: str) -> int:
    files = discover_sql_files(sql_dir)
    logger.info("Found %d SQL procedure files in %s", len(files), sql_dir)
    count = 0
    for path in files:
        try:
            meta = parse_procedure_file(str(path))
        except Exception as exc:  # noqa: BLE001 - PoC-level robustness
            repo.log_parse_error(str(path), "STORED_PROCEDURE", exc)
            logger.warning("Failed to parse %s: %s", path, exc)
            continue

        proc_id = repo.upsert_object(
            meta.name, "STORED_PROCEDURE",
            source_path=meta.source_path,
            schema_name="dbo",
            parameters=meta.parameters,
        )

        for table in meta.tables_read:
            table_id = _register_table(repo, table)
            repo.add_dependency(proc_id, table_id, "READS_FROM", evidence=f"FROM/JOIN {table}")

        for table in meta.tables_written:
            table_id = _register_table(repo, table)
            repo.add_dependency(proc_id, table_id, "WRITES_TO", evidence=f"INSERT/UPDATE/MERGE/INTO {table}")

        for called_proc in meta.procedures_called:
            called_id = repo.get_or_create_object(called_proc, "STORED_PROCEDURE")
            repo.add_dependency(proc_id, called_id, "CALLS", evidence=f"EXEC {called_proc}")

        # Column-level metadata + sensitivity classification
        seen_flows = set()  # (column, direction) already recorded for this procedure
        for table, columns in meta.columns_by_table.items():
            table_id = _register_table(repo, table)
            tags = classify_columns(columns)
            for col in columns:
                tag = tags.get(col)
                repo.add_column(table_id, col, is_sensitive=bool(tag), sensitivity_tag=tag)
                if tag:
                    direction = "TARGET" if table in meta.tables_written else "SOURCE"
                    flow_key = (col, direction)
                    if flow_key not in seen_flows:
                        repo.add_sensitive_flow(proc_id, col, tag, direction)
                        seen_flows.add(flow_key)

        count += 1
    return count


def harvest_ssis_packages(repo: MetadataRepository, ssis_dir: str) -> int:
    files = discover_ssis_files(ssis_dir)
    logger.info("Found %d SSIS package files in %s", len(files), ssis_dir)
    count = 0
    for path in files:
        try:
            meta = parse_ssis_file(str(path))
        except Exception as exc:  # noqa: BLE001
            repo.log_parse_error(str(path), "SSIS_PACKAGE", exc)
            logger.warning("Failed to parse %s: %s", path, exc)
            continue

        pkg_id = repo.upsert_object(
            meta.name, "SSIS_PACKAGE",
            source_path=meta.source_path,
            description=f"{meta.component_count} data flow component(s), "
                         f"{len(meta.connection_managers)} connection manager(s)",
        )

        all_read = meta.source_tables | meta.sql_task_tables_read
        all_written = meta.destination_tables | meta.sql_task_tables_written

        for table in all_read:
            table_id = _register_table(repo, table)
            repo.add_dependency(pkg_id, table_id, "READS_FROM", evidence="Data Flow / Execute SQL Task source")

        for table in all_written:
            table_id = _register_table(repo, table)
            repo.add_dependency(pkg_id, table_id, "WRITES_TO", evidence="Data Flow / Execute SQL Task target")

        for called_proc in meta.procedures_called:
            called_id = repo.get_or_create_object(called_proc, "STORED_PROCEDURE")
            repo.add_dependency(pkg_id, called_id, "CALLS", evidence="Execute SQL Task EXEC statement")

        for child_pkg in meta.child_packages:
            child_id = repo.get_or_create_object(child_pkg, "SSIS_PACKAGE")
            repo.add_dependency(pkg_id, child_id, "ORCHESTRATES", evidence="Execute Package Task")

        count += 1
    return count


def run_full_harvest(sql_dir: str, ssis_dir: str, db_path: str):
    """Run the complete harvest and return the repository (caller must close it)."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    repo = MetadataRepository(db_path)
    proc_count = harvest_sql_procedures(repo, sql_dir)
    pkg_count = harvest_ssis_packages(repo, ssis_dir)
    logger.info("Harvest complete: %d procedures, %d SSIS packages", proc_count, pkg_count)
    return repo, proc_count, pkg_count
