#!/usr/bin/env python
"""
One-command demo: parses the sample stored procedures + SSIS packages
bundled in sample_data/, builds the metadata catalog, and generates
docs + an interactive lineage graph in output/.

    python run_demo.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.cli import build_parser  # noqa: E402

if __name__ == "__main__":
    parser = build_parser()
    args = parser.parse_args([
        "scan",
        "--sql-dir", "sample_data/stored_procedures",
        "--ssis-dir", "sample_data/ssis_packages",
        "--output", "output",
    ])
    args.func(args)
