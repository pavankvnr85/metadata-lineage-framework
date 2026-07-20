"""
Parser for SSIS package (.dtsx) XML files.

SSIS packages are XML documents. Real-world .dtsx files are verbose and use
several namespaces (DTS, SQLTask, pipeline component-specific namespaces
that vary by SSIS version). Rather than hard-coding every namespace URI,
this parser:

    1. Parses the file as XML (ElementTree).
    2. Matches elements/attributes by *local name* (ignoring namespace),
       which keeps the parser resilient to the namespace-prefix churn seen
       across SSIS 2012-2022 project files.
    3. Extracts, per package:
        - connection managers
        - data flow source / destination components and the table (or file)
          they touch
        - Execute SQL Task statements (delegated to the SQL parser regexes
          to pull out tables + EXEC-called stored procedures)
        - Execute Package Task references to child packages (control-flow
          dependency between SSIS packages)
"""
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Set

from src.parsers.sql_parser import parse_procedure_text, _clean_identifier

SOURCE_COMPONENT_HINTS = ("Source", "SRC")
DESTINATION_COMPONENT_HINTS = ("Destination", "DST")


def _local(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _attr(elem, name):
    for key, value in elem.attrib.items():
        if _local(key) == name:
            return value
    return None


def _iter_by_local_tag(root, tag_name):
    for elem in root.iter():
        if _local(elem.tag) == tag_name:
            yield elem


@dataclass
class SsisPackageMetadata:
    name: str
    source_path: str
    connection_managers: List[str] = field(default_factory=list)
    source_tables: Set[str] = field(default_factory=set)
    destination_tables: Set[str] = field(default_factory=set)
    procedures_called: Set[str] = field(default_factory=set)
    child_packages: Set[str] = field(default_factory=set)
    sql_task_tables_read: Set[str] = field(default_factory=set)
    sql_task_tables_written: Set[str] = field(default_factory=set)
    component_count: int = 0


def _extract_table_ref(properties_elem):
    """Pull the best available table reference out of a component's <properties>."""
    open_rowset, sql_command, file_name = None, None, None
    for prop in _iter_by_local_tag(properties_elem, "property"):
        pname = _attr(prop, "name")
        if pname == "OpenRowset":
            open_rowset = (prop.text or "").strip()
        elif pname == "SqlCommand":
            sql_command = (prop.text or "").strip()
        elif pname == "FileNameColumnName":
            file_name = (prop.text or "").strip()
    if open_rowset:
        return open_rowset
    if sql_command:
        # Reuse SQL parser to find the primary table in an inline query
        parsed = parse_procedure_text(f"CREATE PROCEDURE inline AS {sql_command}")
        if parsed.tables_read:
            return sorted(parsed.tables_read)[0]
    if file_name:
        return f"FILE::{file_name}"
    return None


def parse_ssis_text(xml_text: str, source_path: str = "") -> SsisPackageMetadata:
    root = ET.fromstring(xml_text)
    package_name = _attr(root, "ObjectName") or Path(source_path).stem
    meta = SsisPackageMetadata(name=package_name, source_path=source_path)

    # Connection managers
    for cm in _iter_by_local_tag(root, "ConnectionManager"):
        cm_name = _attr(cm, "ObjectName")
        if cm_name:
            meta.connection_managers.append(cm_name)

    # Data flow components (Pipeline tasks)
    for component in _iter_by_local_tag(root, "component"):
        meta.component_count += 1
        comp_name = component.get("name", "")
        class_id = component.get("componentClassID", "")
        properties = None
        for child in component:
            if _local(child.tag) == "properties":
                properties = child
                break
        table_ref = _extract_table_ref(properties) if properties is not None else None
        if table_ref is None:
            continue
        is_source = "Source" in class_id or any(h in comp_name for h in SOURCE_COMPONENT_HINTS)
        is_dest = "Destination" in class_id or any(h in comp_name for h in DESTINATION_COMPONENT_HINTS)
        if is_dest:
            meta.destination_tables.add(table_ref)
        elif is_source:
            meta.source_tables.add(table_ref)

    # Execute SQL Tasks
    for sql_task in _iter_by_local_tag(root, "SqlTaskData"):
        statement = _attr(sql_task, "SqlStatementSource")
        if not statement:
            continue
        parsed = parse_procedure_text(f"CREATE PROCEDURE inline AS {statement}")
        meta.sql_task_tables_read |= parsed.tables_read
        meta.sql_task_tables_written |= parsed.tables_written
        meta.procedures_called |= parsed.procedures_called

    # Execute Package Task -> child package dependency
    for epdata in _iter_by_local_tag(root, "ExecutePackageTaskData"):
        child = epdata.get("ChildPackageName")
        if child:
            meta.child_packages.add(Path(child).stem)

    return meta


def parse_ssis_file(path: str) -> SsisPackageMetadata:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    return parse_ssis_text(text, source_path=str(path))


def discover_ssis_files(directory: str) -> List[Path]:
    return sorted(Path(directory).rglob("*.dtsx"))
