"""
Lightweight column-name based sensitive-data classifier.

This is intentionally simple (regex over column names) rather than doing
real data-value profiling, but it demonstrates the classification concept
required by data protection governance: PII / PHI / PCI / FINANCIAL
tagging that feeds into a sensitive-data-flow report.

In a production system this would be backed by a maintained business
glossary / classification catalog and possibly value-level profiling
(e.g. Great Expectations / regex-on-sample-data), not just naming
conventions. The pattern table below is deliberately easy to extend.
"""
import re

# Ordered: more specific patterns should be listed before generic ones.
CLASSIFICATION_PATTERNS = [
    ("PCI", re.compile(r"(credit.?card|card.?number|cvv|card.?exp)", re.I)),
    ("PHI", re.compile(r"(diagnos|medical|health|prescription|patient)", re.I)),
    ("FINANCIAL", re.compile(r"(account.?number|claim.?amount|balance|salary|income|iban|routing.?number)", re.I)),
    ("PII", re.compile(r"(ssn|social.?security|first.?name|last.?name|full.?name|^name$|"
                        r"email|phone|mobile|address|date.?of.?birth|\bdob\b|passport|"
                        r"driver.?licen[cs]e|national.?id)", re.I)),
]


def classify_column(column_name: str):
    """Return a sensitivity tag for a column name, or None if not sensitive."""
    if not column_name:
        return None
    for tag, pattern in CLASSIFICATION_PATTERNS:
        if pattern.search(column_name):
            return tag
    return None


def classify_columns(column_names):
    """Return {column_name: tag} for every column that matches a pattern."""
    result = {}
    for col in column_names:
        tag = classify_column(col)
        if tag:
            result[col] = tag
    return result
