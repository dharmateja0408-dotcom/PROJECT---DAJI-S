import csv
import zipfile

import pytest
from openpyxl import Workbook

import app.services.ingestion.parsers as parsers
from app.services.ingestion.parsers import (
    DatasetRowLimitError,
    EmptyDatasetFileError,
    InvalidDatasetFileError,
    UnsupportedDatasetFormatError,
    open_parsed_file,
)


def test_csv_parser_supports_utf8_bom(tmp_path):
    path = tmp_path / "products.csv"

    path.write_text(
        "\ufeffsku,product_name,selling_price\nP001,Milk,50.00\n",
        encoding="utf-8",
    )

    with open_parsed_file(path) as table:
        assert table.headers == (
            "sku",
            "product_name",
            "selling_price",
        )

        rows = list(table.rows)

    assert len(rows) == 1
    assert rows[0].source_row_number == 2
    assert rows[0].values == ("P001", "Milk", "50.00")


def test_csv_parser_preserves_source_row_numbers_for_blank_rows(tmp_path):
    path = tmp_path / "products.csv"

    path.write_text(
        "sku,product_name,selling_price\n"
        "P001,Milk,50.00\n"
        ",,\n"
        "P002,Rice,70.00\n",
        encoding="utf-8",
    )

    with open_parsed_file(path) as table:
        rows = list(table.rows)

    assert [row.source_row_number for row in rows] == [2, 4]


def test_xlsx_parser_uses_only_first_worksheet(tmp_path):
    path = tmp_path / "products.xlsx"

    workbook = Workbook()
    first = workbook.active
    first.title = "Products"
    first.append(["sku", "product_name", "selling_price"])
    first.append(["P001", "Milk", 50])

    second = workbook.create_sheet("Ignored")
    second.append(["unexpected", "headers"])
    second.append(["A", "B"])

    workbook.save(path)
    workbook.close()

    with open_parsed_file(path) as table:
        assert table.headers == (
            "sku",
            "product_name",
            "selling_price",
        )
        rows = list(table.rows)

    assert len(rows) == 1
    assert rows[0].values == ("P001", "Milk", 50)


def test_xlsx_parser_reads_in_read_only_mode(tmp_path):
    path = tmp_path / "products.xlsx"

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(["sku", "product_name", "selling_price"])
    worksheet.append(["P001", "Milk", 50])
    workbook.save(path)
    workbook.close()

    with open_parsed_file(path) as table:
        assert table.rows is not None
        # Successful iteration in read-only mode.
        assert len(list(table.rows)) == 1


def test_rejects_unsupported_xls_file(tmp_path):
    path = tmp_path / "legacy.xls"
    path.write_bytes(b"old excel format")

    with pytest.raises(UnsupportedDatasetFormatError):
        with open_parsed_file(path):
            pass


def test_rejects_invalid_utf8_csv(tmp_path):
    path = tmp_path / "invalid.csv"
    path.write_bytes(b"sku,name\nP001,\xff\xfe")

    with pytest.raises(InvalidDatasetFileError):
        with open_parsed_file(path) as table:
            list(table.rows)


def test_rejects_corrupt_xlsx(tmp_path):
    path = tmp_path / "corrupt.xlsx"
    path.write_bytes(b"this is not an excel workbook")

    with pytest.raises(InvalidDatasetFileError):
        with open_parsed_file(path):
            pass


def test_rejects_empty_csv(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_bytes(b"")

    with pytest.raises(EmptyDatasetFileError):
        with open_parsed_file(path):
            pass


def test_rejects_empty_xlsx_worksheet(tmp_path):
    path = tmp_path / "empty.xlsx"

    workbook = Workbook()
    workbook.active.title = "Empty"
    workbook.save(path)
    workbook.close()

    with pytest.raises(EmptyDatasetFileError):
        with open_parsed_file(path):
            pass


def test_enforces_data_row_limit(tmp_path, monkeypatch):
    path = tmp_path / "large.csv"
    path.write_text(
        "sku,name\nP001,Milk\nP002,Rice\nP003,Tea\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(parsers, "MAX_DATA_ROWS", 2)

    with pytest.raises(DatasetRowLimitError):
        with open_parsed_file(path) as table:
            list(table.rows)


def test_rejects_xlsx_with_unsafe_archive_size(tmp_path, monkeypatch):
    path = tmp_path / "archive.xlsx"

    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "content")
        archive.writestr("xl/workbook.xml", "workbook")
        archive.writestr("xl/large.xml", "x" * 1024)

    monkeypatch.setattr(
        parsers,
        "MAX_XLSX_UNCOMPRESSED_BYTES",
        100,
    )

    with pytest.raises(InvalidDatasetFileError):
        with open_parsed_file(path):
            pass
