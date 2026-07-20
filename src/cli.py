"""
Command-line entry point.

Usage:
    python -m src.cli scan --sql-dir sample_data/stored_procedures \\
                            --ssis-dir sample_data/ssis_packages \\
                            --output output

    python -m src.cli impact --db output/metadata.db --object DimCustomer
"""
import argparse
import logging
import sys
from pathlib import Path

from src.db.repository import MetadataRepository
from src.harvester import run_full_harvest
from src.lineage.graph_builder import (
    build_graph, downstream_dependencies, graph_summary, upstream_dependencies,
)
from src.reporting.doc_generator import generate_all_docs
from src.reporting.visualizer import render_html


def cmd_scan(args):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    db_path = str(Path(args.output) / "metadata.db")

    repo, proc_count, pkg_count = run_full_harvest(args.sql_dir, args.ssis_dir, db_path)

    graph = generate_all_docs(repo, str(Path(args.output) / "docs"), proc_count, pkg_count)
    render_html(graph, str(Path(args.output) / "docs" / "lineage_graph.html"))

    summary = graph_summary(graph)
    print("\n=== Metadata Extraction Complete ===")
    print(f"Stored procedures parsed : {proc_count}")
    print(f"SSIS packages parsed     : {pkg_count}")
    print(f"Catalog objects          : {summary['node_count']}")
    print(f"Dependency edges         : {summary['edge_count']}")
    print(f"Objects by type          : {summary['nodes_by_type']}")
    print(f"Relationships by type    : {summary['edges_by_relationship']}")
    if summary["cycles"]:
        print(f"WARNING: circular dependencies found: {summary['cycles']}")
    print(f"\nMetadata DB   : {db_path}")
    print(f"Documentation : {Path(args.output) / 'docs' / 'index.md'}")
    print(f"Lineage graph : {Path(args.output) / 'docs' / 'lineage_graph.html'}")

    repo.close()


def cmd_impact(args):
    repo = MetadataRepository(args.db)
    graph = build_graph(repo)
    if args.object not in graph:
        print(f"Object '{args.object}' not found in catalog.")
        print("Known objects:", ", ".join(sorted(graph.nodes)[:30]), "...")
        sys.exit(1)

    up = upstream_dependencies(graph, args.object)
    down = downstream_dependencies(graph, args.object)

    print(f"\n=== Impact analysis for: {args.object} ===")
    print(f"\nUpstream ({len(up)}) — things that feed into it:")
    for n in sorted(up):
        print(f"  - {n}")
    print(f"\nDownstream ({len(down)}) — things that break if it changes:")
    for n in sorted(down):
        print(f"  - {n}")

    repo.close()


def build_parser():
    parser = argparse.ArgumentParser(prog="metadata-lineage-framework")
    sub = parser.add_subparsers(dest="command", required=True)

    scan_p = sub.add_parser("scan", help="Parse SQL/SSIS source and build the metadata catalog + docs")
    scan_p.add_argument("--sql-dir", required=True, help="Directory containing .sql stored procedure files")
    scan_p.add_argument("--ssis-dir", required=True, help="Directory containing .dtsx SSIS package files")
    scan_p.add_argument("--output", default="output", help="Output directory for DB, docs, and graph")
    scan_p.set_defaults(func=cmd_scan)

    impact_p = sub.add_parser("impact", help="Run upstream/downstream impact analysis for one object")
    impact_p.add_argument("--db", required=True, help="Path to metadata.db produced by `scan`")
    impact_p.add_argument("--object", required=True, help="Object name (table, procedure, or package)")
    impact_p.set_defaults(func=cmd_impact)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
