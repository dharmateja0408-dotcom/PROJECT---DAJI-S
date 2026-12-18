from __future__ import annotations

import csv
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException


MAX_DATA_ROWS = 100_000
MAX_XLSX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_XLSX_ARCHIVE_ENTRIES = 10_000
MAX_XLSX_COMPRESSION_RATIO = 1_000


class DatasetParseError(Exception):
    """Base exception for dataset parsing."""


class UnsupportedDatasetFormatError(DatasetParseError):
    """Unsupported file extension."""


class InvalidDatasetFileError(DatasetParseError):
    """Corrupt, unreadable or incorrectly formatted file."""


class EmptyDatasetFileError(DatasetParseError):
    """File has no header row."""


class DatasetRowLimitError(DatasetParseError):
    """File exceeds the maximum permitted row count."""


@dataclass(frozen=True)
class ParsedRow:
    source_row_number: int
    values: tuple[object, ...]


@dataclass(frozen=True)
class ParsedTable:
    headers: tuple[object, ...]
    rows: Iterator[ParsedRow]


def _is_blank_row(values: tuple[object, ...] | list[object]) -> bool:
    return all(
        value is None or str(value).strip() == ""
        for value in values
    )


def _iter_csv_rows(reader: csv.reader) -> Iterator[ParsedRow]:
    scanned_rows = 0

    try:
        for row_number, values in enumerate(reader, start=2):
            scanned_rows += 1

            if scanned_rows > MAX_DATA_ROWS:
                raise DatasetRowLimitError(
                    f"Dataset exceeds the {MAX_DATA_ROWS:,} data-row limit."
                )

            if _is_blank_row(values):
                continue

            yield ParsedRow(
                source_row_number=row_number,
                values=tuple(values),
            )

    except (csv.Error, UnicodeDecodeError) as exc:
        raise InvalidDatasetFileError(
            "CSV file is malformed or is not valid UTF-8."
        ) from exc


def _inspect_xlsx_archive(path: Path) -> None:
    try:
        with zipfile.ZipFile(path, "r") as archive:
            entries = archive.infolist()

            if len(entries) > MAX_XLSX_ARCHIVE_ENTRIES:
                raise InvalidDatasetFileError(
                    "Excel archive contains too many internal files."
                )

            names = {entry.filename for entry in entries}

            required_entries = {
                "[Content_Types].xml",
                "xl/workbook.xml",
            }

            if not required_entries.issubset(names):
                raise InvalidDatasetFileError(
                    "File is not a valid XLSX workbook."
                )

            total_uncompressed = 0

            for entry in entries:
                if entry.flag_bits & 0x1:
                    raise InvalidDatasetFileError(
                        "Encrypted Excel workbooks are not supported."
                    )

                total_uncompressed += entry.file_size

                if total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
                    raise InvalidDatasetFileError(
                        "Excel workbook expands beyond the permitted size."
                    )

                if entry.file_size > 0:
                    if entry.compress_size == 0:
                        raise InvalidDatasetFileError(
                            "Excel workbook has an invalid compressed entry."
                        )

                    ratio = entry.file_size / entry.compress_size

                    if ratio > MAX_XLSX_COMPRESSION_RATIO:
                        raise InvalidDatasetFileError(
                            "Excel workbook has an unsafe compression ratio."
                        )

    except zipfile.BadZipFile as exc:
        raise InvalidDatasetFileError(
            "Excel file is not a valid ZIP-based XLSX workbook."
        ) from exc
    except OSError as exc:
        raise InvalidDatasetFileError(
            "Excel file could not be inspected."
        ) from exc


def _iter_xlsx_rows(worksheet) -> Iterator[ParsedRow]:
    scanned_rows = 0

    try:
        for row_number, values in enumerate(
            worksheet.iter_rows(values_only=True),
            start=2,
        ):
            scanned_rows += 1

            if scanned_rows > MAX_DATA_ROWS:
                raise DatasetRowLimitError(
                    f"Dataset exceeds the {MAX_DATA_ROWS:,} data-row limit."
                )

            if _is_blank_row(values):
                continue

            yield ParsedRow(
                source_row_number=row_number,
                values=tuple(values),
            )

    except DatasetParseError:
        raise
    except Exception as exc:
        raise InvalidDatasetFileError(
            "Excel worksheet could not be read."
        ) from exc


@contextmanager
def open_parsed_file(path: Path | str) -> Iterator[ParsedTable]:
    """
    Open a CSV/XLSX file and expose its header and streaming rows.

    The caller must consume ParsedTable.rows inside the context manager.
    XLSX parsing uses read-only mode and only the first worksheet.
    """
    file_path = Path(path)

    if not file_path.is_file():
        raise InvalidDatasetFileError(
            "Stored dataset file could not be found."
        )

    extension = file_path.suffix.lower()

    if extension == ".csv":
        try:
            with file_path.open(
                "r",
                encoding="utf-8-sig",
                newline="",
            ) as source:
                reader = csv.reader(source, strict=True)
                headers = next(reader, None)

                if headers is None:
                    raise EmptyDatasetFileError(
                        "CSV file does not contain a header row."
                    )

                if not headers or _is_blank_row(headers):
                    raise EmptyDatasetFileError(
                        "CSV file does not contain a valid header row."
                    )

                yield ParsedTable(
                    headers=tuple(headers),
                    rows=_iter_csv_rows(reader),
                )

        except DatasetParseError:
            raise
        except (UnicodeDecodeError, csv.Error) as exc:
            raise InvalidDatasetFileError(
                "CSV file is malformed or is not valid UTF-8."
            ) from exc
        except OSError as exc:
            raise InvalidDatasetFileError(
                "CSV file could not be opened."
            ) from exc

        return

    if extension != ".xlsx":
        raise UnsupportedDatasetFormatError(
            "Only CSV and XLSX files are supported."
        )

    _inspect_xlsx_archive(file_path)

    workbook = None

    try:
        workbook = load_workbook(
            filename=file_path,
            read_only=True,
            data_only=True,
            keep_links=False,
        )

        if not workbook.worksheets:
            raise EmptyDatasetFileError(
                "Excel workbook does not contain a worksheet."
            )

        # Initial release uses only the first worksheet.
        worksheet = workbook.worksheets[0]

        if (
            worksheet.max_row is not None
            and worksheet.max_row > MAX_DATA_ROWS + 1
        ):
            raise DatasetRowLimitError(
                f"Dataset exceeds the {MAX_DATA_ROWS:,} data-row limit."
            )

        rows = worksheet.iter_rows(values_only=True)
        headers = next(rows, None)

        if headers is None or _is_blank_row(headers):
            raise EmptyDatasetFileError(
                "First worksheet does not contain a valid header row."
            )

        yield ParsedTable(
            headers=tuple(headers),
            rows=_iter_xlsx_rows_from_iterator(rows),
        )

    except DatasetParseError:
        raise
    except (InvalidFileException, zipfile.BadZipFile, OSError, ValueError) as exc:
        raise InvalidDatasetFileError(
            "Excel workbook could not be opened or decoded."
        ) from exc
    finally:
        if workbook is not None:
            workbook.close()


def _iter_xlsx_rows_from_iterator(
    rows: Iterator[tuple[object, ...]],
) -> Iterator[ParsedRow]:
    scanned_rows = 0

    try:
        for row_number, values in enumerate(rows, start=2):
            scanned_rows += 1

            if scanned_rows > MAX_DATA_ROWS:
                raise DatasetRowLimitError(
                    f"Dataset exceeds the {MAX_DATA_ROWS:,} data-row limit."
                )

            if _is_blank_row(values):
                continue

            yield ParsedRow(
                source_row_number=row_number,
                values=tuple(values),
            )

    except DatasetParseError:
        raise
    except Exception as exc:
        raise InvalidDatasetFileError(
            "Excel worksheet could not be read."
        ) from exc
