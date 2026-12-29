"""The details of a Steam game, with chips that filter the table."""

from __future__ import annotations

from html import escape

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from export_inspector.gui.appearance import use_detail_size
from export_inspector.gui.chips import Chip, FlowLayout, clear_layout
from export_inspector.gui.steam.posters import PosterStore
from export_inspector.steam.details import GROUP_TITLES, store_url
from export_inspector.steam.formatting import (
    SCORE_TITLES,
    format_flag,
    format_hours,
    format_number,
)
from export_inspector.steam.models import Game

# A filter is a group with a name in it, or a score with the lowest value to show.
Filter = tuple[str, str | int]
POSTER_SIZE = QSize(200, 300)


class GameDetails(QScrollArea):
    """Shows a game. Clicking a score, platform, tag, etc. asks for that filter."""

    filter_toggled = Signal(object)

    def __init__(self, posters: PosterStore) -> None:
        super().__init__()
        self.posters = posters
        self.posters.changed.connect(self.poster_changed)
        self.game: Game | None = None
        self.chips: dict[Filter, Chip] = {}
        self.active: set[Filter] = set()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)

        self.heading = QLabel()
        self.heading.setTextFormat(Qt.RichText)
        self.heading.setWordWrap(True)
        self.heading.setOpenExternalLinks(True)
        self.heading.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.rows = QGridLayout()
        self.rows.setColumnStretch(1, 1)
        self.rows.setHorizontalSpacing(16)
        self.rows.setVerticalSpacing(10)
        page = QWidget()
        self.poster = QLabel()
        self.poster.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        self.poster.hide()
        columns = QHBoxLayout(page)
        columns.setSpacing(16)
        columns.addWidget(self.poster, 0, Qt.AlignTop)
        layout = QVBoxLayout()
        columns.addLayout(layout, 1)
        layout.setSpacing(12)
        layout.addWidget(self.heading)
        layout.addLayout(self.rows)
        layout.addStretch(1)
        self.setWidget(page)
        use_detail_size(self)  # A monospace font would make the chips wide.

    def show_details(self, game: Game) -> None:
        """Show ``game``, with the chips of the active filters checked."""
        self.clear()
        self.game = game
        self.show_poster()
        facts = [f"{format_hours(game.hours)} played" if game.played else "No hours"]
        facts.append(f"Released {escape(game.release_date)}" if game.release_date else "No release date")
        if game.last_played:
            facts.append(f"Last played {escape(game.last_played)}")
        if game.userscore_count is not None:
            facts.append(f"{game.userscore_count} reviews")
        facts.append(f'<a href="{escape(store_url(game))}">Steam page</a>')
        self.heading.setText(
            f'<span style="font-size: x-large; font-weight: bold">{escape(game.name)}</span>'
            f"<br>{' · '.join(facts)}"
        )
        scores: list[tuple[str, Filter | None]] = []
        for score, title in SCORE_TITLES.items():
            value = getattr(game, score)
            scores.append((f"{title} {format_number(value)}", None if value is None else (score, value)))
        self.add_row("Scores", scores)
        for group, title in GROUP_TITLES.items():
            names = getattr(game, group)
            if names:
                self.add_row(title, [(format_flag(group, name), (group, name)) for name in names])
        # Lay out now: waiting for the event loop would first paint a frame with cut-off chips.
        layout = self.widget().layout()
        layout.activate()
        QApplication.sendEvent(self, QEvent(QEvent.LayoutRequest))  # resizes the page
        layout.activate()
        self.verticalScrollBar().setValue(0)

    def show_poster(self) -> None:
        """Show the game's poster, or keep its place free while it is downloaded."""
        pixmap = None
        if self.game is not None:
            pixmap = self.posters.pixmap(self.game.app_id, POSTER_SIZE, self.devicePixelRatioF())
        if pixmap is not None:
            self.poster.setPixmap(pixmap)
            self.poster.setFixedSize(pixmap.deviceIndependentSize().toSize())
        else:
            self.poster.clear()
            self.poster.setFixedSize(POSTER_SIZE)
        coming = self.game is not None and self.posters.is_coming(self.game.app_id)
        self.poster.setVisible(pixmap is not None or coming)

    def poster_changed(self, app_id: str) -> None:
        if self.game is not None and self.game.app_id == app_id:
            self.show_poster()

    def add_row(self, title: str, entries: list[tuple[str, Filter | None]]) -> None:
        """Add a titled line of chips; one without a filter is disabled."""
        holder = QWidget()
        flow = FlowLayout(holder)
        for text, item in entries:
            chip = Chip(text, item in self.active)
            chip.setFont(self.font())
            if item is None:
                chip.setEnabled(False)
            else:
                chip.setToolTip(
                    f"Show games with {text} or higher"
                    if item[0] in SCORE_TITLES
                    else f"Show games with {text}"
                )
                chip.clicked.connect(lambda _checked, chosen=item: self.filter_toggled.emit(chosen))
                self.chips[item] = chip
            flow.addWidget(chip)
            chip.show()
        label = QLabel(title)
        label.setFont(self.font())
        label.setContentsMargins(0, 4, 0, 0)
        # Not rowCount(), which never shrinks.
        row = self.rows.count() // 2
        self.rows.addWidget(label, row, 0, Qt.AlignTop)
        self.rows.addWidget(holder, row, 1)
        label.show()
        holder.show()

    def changeEvent(self, event: QEvent) -> None:
        """Pass the font on: under a theme's style sheet the children don't inherit it."""
        super().changeEvent(event)
        if event.type() == QEvent.FontChange and self.widget() is not None:
            page = self.widget()
            for child in (*page.findChildren(QLabel), *page.findChildren(Chip)):
                child.setFont(self.font())

    def set_active(self, active: set[Filter]) -> None:
        """Check the chips of the filters that are on."""
        self.active = set(active)
        for item, chip in self.chips.items():
            chip.setChecked(item in self.active)

    def setPlainText(self, text: str) -> None:
        """Show a message instead of a game."""
        self.clear()
        self.heading.setText(escape(text))

    def clear(self) -> None:
        """Show nothing."""
        self.game = None
        self.show_poster()
        self.chips.clear()
        self.heading.clear()
        clear_layout(self.rows)
