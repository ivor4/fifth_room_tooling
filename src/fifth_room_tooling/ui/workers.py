"""Background QRunnable workers so Excel I/O and CSV export never block the GUI thread."""

from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Signal

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.io.errors import CsvExportError, ExcelImportError
from fifth_room_tooling.services.database_service import export_all_to_csv_dir, load_from_excel


class LoadWorkerSignals(QObject):
    """Qt signals emitted by LoadWorkbookWorker."""

    finished = Signal(object)
    failed = Signal(str)


class LoadWorkbookWorker(QRunnable):
    """Load and validate an .xlsx workbook in a QThreadPool worker thread."""

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path = path
        self.signals = LoadWorkerSignals()

    def run(self) -> None:
        """Execute Excel import and domain validation off the main thread."""
        try:
            result = load_from_excel(self.path, strict_parse=False)
        except ExcelImportError as exc:
            self.signals.failed.emit(str(exc))
            return
        except Exception as exc:  # pragma: no cover - defensive guard for unexpected I/O errors
            self.signals.failed.emit(f"Unexpected error loading '{self.path.name}': {exc}")
            return
        self.signals.finished.emit(result)


class ExportWorkerSignals(QObject):
    """Qt signals emitted by ExportCsvWorker."""

    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)


class ExportCsvWorker(QRunnable):
    """Export all tables of a GameDatabase to UPPERCASE .csv files off the GUI thread."""

    def __init__(self, database: GameDatabase, output_dir: Path) -> None:
        super().__init__()
        self.database = database
        self.output_dir = output_dir
        self.signals = ExportWorkerSignals()

    def run(self) -> None:
        """Execute per-table CSV export in a worker thread with per-table progress."""
        try:
            summary = export_all_to_csv_dir(
                self.database,
                self.output_dir,
                recalculate=True,
                on_progress=self.signals.progress.emit,
                continue_on_error=True,
            )
        except CsvExportError as exc:
            self.signals.failed.emit(str(exc))
            return
        except Exception as exc:  # pragma: no cover - defensive guard
            self.signals.failed.emit(f"Unexpected error exporting CSVs: {exc}")
            return
        self.signals.finished.emit(summary)

