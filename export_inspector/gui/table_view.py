"""A page with a filter, a sortable table and the details of the selected row."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from export_inspector.gui.appearance import use_detail_font
from export_inspector.gui.common import line_edit
from export_inspector.matching import matches_query

SORT_ROLE = int(Qt.ItemDataRole.UserRole) + 1


@dataclass(frozen=True)
class Row:
    """A table row: ``(text, sort value)`` per column, the text to filter on, and its details.

    The details are what the view's detail pane shows: text, unless the tab has its own pane.
    """

    cells: list[tuple[str, object]]
    search_blob: str
    details: Callable[[], object]


class TextDetails(QPlainTextEdit):
    """The default detail pane: read-only text in the detail font."""

    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(True)
        use_detail_font(self)

    def show_details(self, text: str) -> None:
        self.setPlainText(text)


class RowFilterProxy(QSortFilterProxyModel):
    """Filters on every word of the query and on `accepted`, and sorts on SORT_ROLE."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.rows: list[Row] = []
        self.query = ""
        self.accepted: set[int] | None = None
        self.setSortRole(SORT_ROLE)

    def set_query(self, query: str) -> None:
        """Keep only the rows whose search text holds every word of ``query``."""
        self.beginFilterChange()
        self.query = query
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def set_accepted(self, accepted: set[int] | None) -> None:
        """Keep only the rows at these positions in ``rows``; None keeps all."""
        self.beginFilterChange()
        self.accepted = accepted
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(self, source_row: int, _source_parent: QModelIndex) -> bool:
        if self.accepted is not None and source_row not in self.accepted:
            return False
        return matches_query(self.rows[source_row].search_blob, self.query)


class TableView(QWidget):
    """One view of a tab, such as the Trakt history or the Steam games."""

    def __init__(
        self,
        name: str,
        headers: list[str],
        stretch_column: int,
        sort_column: int,
        descending: bool,
        detail_pane: QWidget | None = None,
    ) -> None:
        """``detail_pane`` replaces the text pane; it needs the methods of ``TextDetails``
        that this class calls: ``show_details``, ``setPlainText`` (messages) and ``clear``."""
        super().__init__()
        self.name = name
        self.model = QStandardItemModel(0, len(headers), self)
        self.model.setHorizontalHeaderLabels(headers)
        self.proxy = RowFilterProxy(self)
        self.proxy.setSourceModel(self.model)

        self.filter_edit = line_edit(f"Filter {name.lower()}")
        self.filter_edit.textChanged.connect(self.apply_filter)
        self.status_label = QLabel("0/0")

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(
            sort_column, Qt.DescendingOrder if descending else Qt.AscendingOrder
        )
        self.table.setSelectionBehavior(QTableView.SelectRows)
        self.table.setSelectionMode(QTableView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(stretch_column, QHeaderView.Stretch)
        self.table.selectionModel().currentRowChanged.connect(self.show_details)

        self.views = QStackedWidget()
        self.views.addWidget(self.table)
        self.active_view: QAbstractItemView = self.table

        self.detail_text = detail_pane or TextDetails()

        filter_box = QGroupBox("Filter")
        filter_page = QVBoxLayout(filter_box)
        self.filter_layout = QHBoxLayout()
        filter_page.addLayout(self.filter_layout)
        self.filter_page = filter_page
        self.filter_layout.addWidget(self.filter_edit, 1)
        self.filter_layout.addWidget(self.status_label)
        table_box = QGroupBox(name)
        QVBoxLayout(table_box).addWidget(self.views)
        detail_box = QGroupBox("Details")
        QVBoxLayout(detail_box).addWidget(self.detail_text)
        layout = QVBoxLayout(self)
        layout.addWidget(filter_box)
        layout.addWidget(table_box, 2 if detail_pane is None else 3)
        layout.addWidget(detail_box, 1 if detail_pane is None else 2)

    def add_filter(self, widget: QWidget) -> None:
        """Put a tab's own filter widget after the text filter. See ``set_accepted``."""
        self.filter_layout.insertWidget(self.filter_layout.count() - 1, widget)

    def add_filter_row(self, widget: QWidget) -> None:
        """Put a widget on its own line below the filters."""
        self.filter_page.addWidget(widget)

    def add_view(self, page: QWidget, view: QAbstractItemView) -> None:
        """Add another way to show the rows: ``view``, somewhere in ``page``. It shares the
        table's filter, sort order and selected row. Show it with ``show_view``."""
        view.setModel(self.proxy)
        view.setSelectionModel(self.table.selectionModel())
        self.views.addWidget(page)

    def show_view(self, page: QWidget, view: QAbstractItemView) -> None:
        """Switch to a page from ``add_view``, or to ``table``, at the selected row."""
        self.views.setCurrentWidget(page)
        self.active_view = view
        current = self.table.currentIndex()
        if current.isValid():
            self.table.selectRow(current.row())  # Other views select just one cell.
            view.scrollTo(self.table.currentIndex())

    def row_at(self, index: QModelIndex) -> Row:
        """Return the row at an index of the table or another view."""
        return self.proxy.rows[self.proxy.mapToSource(index).row()]

    def set_accepted(self, accepted: set[int] | None) -> None:
        """Keep only the rows at these positions, along with the text filter; None keeps all."""
        self.proxy.set_accepted(accepted)
        self.update_status()
        if self.table.currentIndex().isValid():
            self.active_view.scrollTo(self.table.currentIndex())
        elif self.proxy.rowCount():
            self.table.selectRow(0)

    def set_rows(self, rows: list[Row]) -> None:
        """Replace the rows, keeping the filter and the sort order, and select the first."""
        self.model.removeRows(0, self.model.rowCount())
        self.proxy.rows = rows
        for row in rows:
            items = []
            for text, sort_value in row.cells:
                item = QStandardItem(text)
                item.setEditable(False)
                item.setData(sort_value, SORT_ROLE)
                items.append(item)
            self.model.appendRow(items)
        self.update_status()
        if self.proxy.rowCount():
            self.table.selectRow(0)
        else:
            self.detail_text.setPlainText(f"No {self.name.lower()} found.")

    def apply_filter(self) -> None:
        self.proxy.set_query(self.filter_edit.text())
        self.update_status()

    def update_status(self) -> None:
        self.status_label.setText(f"{self.proxy.rowCount()}/{len(self.proxy.rows)}")

    def show_details(self, current: QModelIndex, _previous: QModelIndex) -> None:
        if not current.isValid():
            self.detail_text.clear()
            return
        self.detail_text.show_details(self.row_at(current).details())
