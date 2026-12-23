"""Typed exception hierarchy for Excel reading and CSV exporting."""

from collections.abc import Sequence

from fifth_room_tooling.domain.types import ValidationIssue


class ExcelImportError(Exception):
    """Base error raised when an .xlsx workbook cannot be imported."""


class MissingSheetError(ExcelImportError):
    """Raised when one or more required master-data sheets are missing."""

    def __init__(self, missing_sheets: Sequence[str]) -> None:
        self.missing_sheets: tuple[str, ...] = tuple(missing_sheets)
        joined = ", ".join(self.missing_sheets)
        super().__init__(f"Missing required sheet(s) in workbook: {joined}")


class TableParseError(ExcelImportError):
    """Raised when a required table header/column is missing or strict parsing fails."""

    def __init__(
        self,
        message: str,
        *,
        sheet: str | None = None,
        table: str | None = None,
        issues: Sequence[ValidationIssue] = (),
    ) -> None:
        self.sheet: str | None = sheet
        self.table: str | None = table
        self.issues: tuple[ValidationIssue, ...] = tuple(issues)
        super().__init__(message)


class CsvExportError(Exception):
    """Raised when exporting tables to CSV files fails."""


class CsvImportError(Exception):
    """Base error raised when a directory of .csv files cannot be imported."""


class MissingCsvFilesError(CsvImportError):
    """Raised when one or more required exported .csv files are missing."""

    def __init__(self, missing_files: Sequence[str]) -> None:
        self.missing_files: tuple[str, ...] = tuple(missing_files)
        joined = ", ".join(self.missing_files)
        super().__init__(f"Missing required CSV file(s) in directory: {joined}")


class CsvTableParseError(CsvImportError):
    """Raised when a CSV file is unreadable, lacks required headers, or fails strict parsing."""

    def __init__(
        self,
        message: str,
        *,
        table: str | None = None,
        filename: str | None = None,
        issues: Sequence[ValidationIssue] = (),
    ) -> None:
        self.table: str | None = table
        self.filename: str | None = filename
        self.issues: tuple[ValidationIssue, ...] = tuple(issues)
        super().__init__(message)
