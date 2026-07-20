from src.lineage.sensitive_data import classify_column, classify_columns


def test_pii_columns():
    assert classify_column("SSN") == "PII"
    assert classify_column("Email") == "PII"
    assert classify_column("DateOfBirth") == "PII"


def test_pci_columns():
    assert classify_column("CreditCardNumber") == "PCI"


def test_financial_columns():
    assert classify_column("AccountNumber") == "FINANCIAL"


def test_non_sensitive_column():
    assert classify_column("CreatedDate") is None
    assert classify_column("RowVersion") is None


def test_classify_columns_batch():
    result = classify_columns(["FirstName", "OrderId", "Email"])
    assert result == {"FirstName": "PII", "Email": "PII"}
