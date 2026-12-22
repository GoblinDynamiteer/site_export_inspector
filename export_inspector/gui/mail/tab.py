"""The Google Mail tab: load an .mbox or SQLite index, filter it and show messages."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from export_inspector.gmail import formatting, mbox, search
from export_inspector.gmail import records as gmail_records
from export_inspector.gmail.records import GmailRecord
from export_inspector.gui.appearance import use_detail_font
from export_inspector.gui.common import line_edit
from export_inspector.gui.mail.convert_mbox import ConvertMboxWidget
from export_inspector.gui.mail.models import (
    GMAIL_RECORD_ROLE,
    GMAIL_SEARCH_ROLE,
    GMAIL_SORT_ROLE,
    GmailFilterProxy,
)
from export_inspector.gui.sources import (
    SourceBar,
    index_max_body,
    index_output_start,
    source_path,
    source_timezone,
)


class GoogleMailTab(QWidget):
    """Tab that lists the messages of an .mbox file or SQLite index and shows one in full."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[GmailRecord] = []
        self.selected_record: GmailRecord | None = None
        self.convert_widget: ConvertMboxWidget | None = None

        self.source_bar = SourceBar("google_mail")
        self.source_bar.load_requested.connect(self.load_mail)
        self.timezone = source_timezone("google_mail")
        self.filter_edit = line_edit("Filter mail")
        self.filter_edit.textChanged.connect(self.apply_filter)
        self.status_label = QLabel("0/0")

        self.model = QStandardItemModel(0, 3, self)
        self.model.setHorizontalHeaderLabels(["Datetime", "Sender", "Title"])
        self.proxy_model = GmailFilterProxy()
        self.proxy_model.setSourceModel(self.model)

        self.table = QTableView()
        self.table.setModel(self.proxy_model)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QTableView.SelectRows)
        self.table.setSelectionMode(QTableView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.selectionModel().currentRowChanged.connect(self.select_mail)

        self.detail_text = QPlainTextEdit()
        self.detail_text.setReadOnly(True)
        self.detail_text.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        use_detail_font(self.detail_text)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(14)

        root.addWidget(self.source_bar)

        filter_box = QGroupBox("Filter")
        filter_layout = QHBoxLayout(filter_box)
        filter_layout.addWidget(self.filter_edit)
        filter_layout.addWidget(self.status_label)
        root.addWidget(filter_box)

        table_box = QGroupBox("Mail")
        table_layout = QVBoxLayout(table_box)
        table_layout.addWidget(self.table)
        root.addWidget(table_box, 2)

        detail_box = QGroupBox("Contents")
        detail_layout = QVBoxLayout(detail_box)
        detail_layout.addWidget(self.detail_text)
        root.addWidget(detail_box, 1)

    def refresh_source(self) -> None:
        """Pick up changed source settings; the path and timezone are used at the next Load."""
        self.source_bar.refresh()

    def load_mail(self) -> None:
        """Load the records from the path in the source settings, warning in a dialog if loading fails."""
        input_path = source_path("google_mail")
        if not input_path:
            QMessageBox.warning(
                self, "Missing input", "Set an .mbox or .sqlite file in Source settings… first."
            )
            return

        path = Path(input_path).expanduser()
        if not path.exists():
            QMessageBox.warning(self, "Missing input", f"File not found: {path}")
            return

        timezone = source_timezone("google_mail")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            records = gmail_records.load_records(path, timezone)
        except (Exception, SystemExit) as exc:
            QMessageBox.critical(self, "Load failed", str(exc))
            return
        finally:
            QApplication.restoreOverrideCursor()

        self.timezone = timezone
        self.records = records
        self.populate_table()
        self.apply_filter()
        if self.proxy_model.rowCount() > 0:
            self.table.selectRow(0)
        else:
            self.selected_record = None
            self.detail_text.setPlainText("No mail found.")

    def open_convert_widget(self) -> None:
        """Show the "Convert mbox" window, creating it on first use."""
        if self.convert_widget is None:
            self.convert_widget = ConvertMboxWidget(self)
        self.convert_widget.refresh_source_path()
        self.convert_widget.show()
        self.convert_widget.raise_()
        self.convert_widget.activateWindow()

    def convert_to_sqlite(self) -> None:
        self.open_convert_widget()

    def convert_mbox_to_sqlite(
        self, mbox_path: Path, convert_widget: ConvertMboxWidget
    ) -> None:
        """Ask where to save the index, then start converting `mbox_path` in `convert_widget`.

        Does nothing (after a dialog) if the file is missing, already SQLite, the save
        dialog is cancelled or the user declines to overwrite an existing index.
        """
        mbox_path = mbox_path.expanduser()
        if not mbox_path.exists():
            QMessageBox.warning(self, "Missing input", f"File not found: {mbox_path}")
            return
        if search.detect_sqlite(mbox_path):
            QMessageBox.information(
                self, "Already SQLite", "The selected source is already a SQLite index."
            )
            return

        output_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save SQLite index",
            index_output_start(),
            "SQLite (*.sqlite);;All files (*)",
        )
        if not output_path:
            return

        index_path = Path(output_path).expanduser()
        overwrite = False
        if index_path.exists():
            answer = QMessageBox.question(
                self,
                "Overwrite index?",
                f"Replace existing SQLite index?\n{index_path}",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
            overwrite = True

        convert_widget.start_conversion(
            mbox_path,
            index_path,
            index_max_body(),
            overwrite,
        )

    def populate_table(self) -> None:
        self.model.removeRows(0, self.model.rowCount())
        for record in self.records:
            row = [
                QStandardItem(record.date_text),
                QStandardItem(record.sender),
                QStandardItem(record.subject),
            ]
            sort_values = [
                record.date_sort,
                record.sender.lower(),
                record.subject.lower(),
            ]
            search_blob = gmail_records.record_search_blob(record)
            for column, item in enumerate(row):
                item.setEditable(False)
                item.setData(record, GMAIL_RECORD_ROLE)
                item.setData(search_blob, GMAIL_SEARCH_ROLE)
                item.setData(sort_values[column], GMAIL_SORT_ROLE)
            self.model.appendRow(row)
        self.proxy_model.sort(0, Qt.DescendingOrder)

    def apply_filter(self) -> None:
        self.proxy_model.set_query(self.filter_edit.text())
        self.status_label.setText(f"{self.proxy_model.rowCount()}/{len(self.records)}")

    def select_mail(self, current: QModelIndex, _previous: QModelIndex) -> None:
        if not current.isValid():
            self.selected_record = None
            self.detail_text.clear()
            return

        source_index = self.proxy_model.mapToSource(current)
        record = self.model.item(source_index.row(), 0).data(GMAIL_RECORD_ROLE)
        self.selected_record = record
        self.render_mail(record)

    def render_mail(self, record: GmailRecord) -> None:
        source_path = Path(record.source_path).expanduser()
        if not source_path.exists():
            self.detail_text.setPlainText(
                gmail_records.record_fallback_text(
                    record, f"Source mbox not found: {source_path}"
                )
            )
            return

        try:
            if record.source_offset is not None:
                headers, body_text = mbox.load_message_from_offset(
                    source_path, int(record.source_offset)
                )
            else:
                headers, body_text = mbox.load_message_from_mbox(
                    source_path, record.message_index, show_progress=False
                )
            text = formatting.format_full_message(
                headers,
                body_text,
                self.timezone,
            )
        except SystemExit as exc:
            text = gmail_records.record_fallback_text(record, str(exc))
        except Exception as exc:
            text = gmail_records.record_fallback_text(
                record, f"Could not load message body: {exc}"
            )
        self.detail_text.setPlainText(text)
