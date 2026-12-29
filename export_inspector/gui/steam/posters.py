"""Steam posters: downloading and keeping them, and the grid that shows them."""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QRect,
    QSaveFile,
    QSize,
    QStandardPaths,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import QImage, QImageReader, QPainter, QPalette, QPen, QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (
    QLabel,
    QListView,
    QStyle,
    QStyledItemDelegate,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from export_inspector.steam.formatting import format_hours
from export_inspector.steam.models import Game
from export_inspector.steam.posters import listed_urls, lookup_url, poster_url

MAX_DOWNLOADS = 6
MAX_WAITING = 100
MAX_IN_MEMORY = 250
TIMEOUT_MS = 20_000
MISSING_DAYS = 30

OK, ABSENT, FAILED = "ok", "absent", "failed"
# Called with one of the above and the body.
Done = Callable[[str, bytes], None]


def poster_folder() -> Path:
    """Return the folder that keeps the downloaded posters."""
    cache = QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation)
    return Path(cache) / "export_inspector" / "steam_posters"


class PosterStore(QObject):
    """Gives out posters from the disk, and downloads those it lacks while ``enabled``.

    A game without any image is remembered for `MISSING_DAYS`. A failed download, such as
    without internet, is tried again after ``retry_failed``.
    """

    changed = Signal(str)  # The app ID whose poster was saved, or turned out to be missing.

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.enabled = False
        self.folder = poster_folder()
        self.memory: OrderedDict[tuple, QPixmap] = OrderedDict()
        self.waiting: OrderedDict[str, None] = OrderedDict()
        self.active: set[str] = set()
        self.unavailable: set[str] = set()  # missing or failed
        self.network = QNetworkAccessManager(self)
        self.start_timer = QTimer(self)
        self.start_timer.setSingleShot(True)
        self.start_timer.setInterval(50)  # Lets a fast scroll replace what it passed.
        self.start_timer.timeout.connect(self.start_downloads)

    def set_enabled(self, enabled: bool) -> None:
        """Allow downloads or not; saved posters are shown either way."""
        self.enabled = enabled
        if not enabled:
            self.waiting.clear()

    def retry_failed(self) -> None:
        """Let posters that could not be downloaded be asked for again."""
        self.unavailable.clear()

    def is_coming(self, app_id: str) -> bool:
        """Return whether the poster is waiting for its download."""
        return app_id in self.waiting or app_id in self.active

    def pixmap(self, app_id: str, size: QSize, ratio: float = 1.0) -> QPixmap | None:
        """Return the poster scaled to fit ``size``; None if it is not here (yet).

        A missing one is queued, and ``changed`` tells when to ask again.
        """
        key = (app_id, size.width(), size.height(), ratio)
        if key in self.memory:
            self.memory.move_to_end(key)
            return self.memory[key]
        if app_id in self.unavailable or app_id in self.active or not app_id.isdecimal():
            return None
        path = self.folder / f"{app_id}.img"
        if path.exists():
            pixmap = read_scaled(path, size, ratio)
            if pixmap is not None:
                self.memory[key] = pixmap
                while len(self.memory) > MAX_IN_MEMORY:
                    self.memory.popitem(last=False)
                return pixmap
        if self.known_missing(app_id):
            self.unavailable.add(app_id)
        elif self.enabled:
            # The latest ones asked for are the ones on screen, so drop the oldest.
            self.waiting[app_id] = None
            self.waiting.move_to_end(app_id)
            while len(self.waiting) > MAX_WAITING:
                self.waiting.popitem(last=False)
            if not self.start_timer.isActive():
                self.start_timer.start()
        return None

    def known_missing(self, app_id: str) -> bool:
        try:
            age = time.time() - (self.folder / f"{app_id}.none").stat().st_mtime
        except OSError:
            return False
        return age < MISSING_DAYS * 24 * 3600

    def start_downloads(self) -> None:
        while self.enabled and self.waiting and len(self.active) < MAX_DOWNLOADS:
            app_id, _ = self.waiting.popitem(last=False)
            self.active.add(app_id)
            self.try_urls(app_id, [poster_url(app_id)], look_up=True)

    def try_urls(self, app_id: str, urls: list[str], look_up: bool) -> None:
        """Save the first image that exists. ``look_up`` asks Steam for others if none does."""

        def got_image(result: str, data: bytes) -> None:
            if result == OK and not QImage.fromData(data).isNull():
                self.finish(app_id, OK if self.save(f"{app_id}.img", data) else FAILED)
            elif result == FAILED:
                self.finish(app_id, FAILED)
            else:
                self.try_urls(app_id, urls[1:], look_up)

        def got_list(result: str, data: bytes) -> None:
            try:
                found = listed_urls(data) if result == OK else None
            except ValueError:
                found = None
            if found is None:
                self.finish(app_id, FAILED)
            else:
                self.try_urls(app_id, found, look_up=False)

        if urls:
            self.fetch(urls[0], got_image)
        elif look_up:
            self.fetch(lookup_url(app_id), got_list)
        else:
            self.save(f"{app_id}.none", b"")
            self.finish(app_id, ABSENT)

    def fetch(self, url: str, done: Done) -> None:
        """Download ``url`` in the background and pass the result to ``done``."""
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(TIMEOUT_MS)
        reply = self.network.get(request)

        def finished() -> None:
            error = reply.error()
            data = reply.readAll().data()
            reply.deleteLater()
            if error == QNetworkReply.NoError:
                done(OK, data)
            else:
                absent = error == QNetworkReply.ContentNotFoundError
                done(ABSENT if absent else FAILED, b"")

        reply.finished.connect(finished)

    def save(self, name: str, data: bytes) -> bool:
        """Write a file whole or not at all; return whether it worked."""
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            return False
        file = QSaveFile(str(self.folder / name))
        if not file.open(QSaveFile.OpenModeFlag.WriteOnly):
            return False
        file.write(data)
        return file.commit()

    def finish(self, app_id: str, result: str) -> None:
        self.active.discard(app_id)
        if result != OK:
            self.unavailable.add(app_id)
        self.changed.emit(app_id)
        self.start_downloads()


def read_scaled(path: Path, size: QSize, ratio: float) -> QPixmap | None:
    """Read an image scaled to fit ``size`` on a screen with this pixel ratio."""
    reader = QImageReader(str(path))
    reader.setDecideFormatFromContent(True)
    if reader.size().isValid():
        reader.setScaledSize(reader.size().scaled(size * ratio, Qt.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        return None
    pixmap = QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


class PosterDelegate(QStyledItemDelegate):
    """Paints a game as its poster with the name below; the name fills in for a poster."""

    POSTER = QSize(160, 240)
    MARGIN = 8

    def __init__(self, store: PosterStore, game_at: Callable[[QModelIndex], Game], parent) -> None:
        super().__init__(parent)
        self.store = store
        self.game_at = game_at

    def tile_size(self, widget: QWidget) -> QSize:
        """Return the size of a tile, with room for a line of text in the widget's font."""
        text = widget.fontMetrics().height() + 4
        return self.POSTER + QSize(2 * self.MARGIN, 2 * self.MARGIN + text)

    def sizeHint(self, option, _index) -> QSize:
        return self.tile_size(option.widget)

    def paint(self, painter: QPainter, option, index: QModelIndex) -> None:
        game = self.game_at(index)
        palette = option.widget.palette()
        corner = option.rect.topLeft()
        area = QRect(corner.x() + self.MARGIN, corner.y() + self.MARGIN,
                     self.POSTER.width(), self.POSTER.height())
        pixmap = self.store.pixmap(
            game.app_id, self.POSTER, painter.device().devicePixelRatioF()
        )
        painter.save()
        painter.setFont(option.widget.font())
        # Themes may paint buttons in the background colour, so tint with the text colour.
        tint = palette.color(QPalette.Text)
        tint.setAlphaF(0.08)
        painter.fillRect(area, tint)
        text_area = area.adjusted(8, 8, -8, -8)
        if pixmap is not None:
            shown = pixmap.deviceIndependentSize().toSize()
            place = QRect(area.topLeft(), shown)
            place.moveCenter(area.center())
            painter.drawPixmap(place, pixmap)
            text_area.setTop(place.bottom() + 8)
        if text_area.height() > painter.fontMetrics().height():  # no poster, or a wide banner
            painter.setPen(palette.color(QPalette.Text))
            painter.setClipRect(text_area)
            painter.drawText(text_area, Qt.AlignCenter | Qt.TextWordWrap, game.name)
            painter.setClipping(False)
        selected = bool(option.state & QStyle.State_Selected)
        if selected or option.state & QStyle.State_MouseOver:
            color = palette.color(QPalette.Text if selected else QPalette.Highlight)
            pen = QPen(color, 4)
            pen.setJoinStyle(Qt.MiterJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(area.adjusted(-2, -2, 2, 2))
        painter.setPen(palette.color(QPalette.Text))
        line = QRect(area.left(), area.bottom() + 5, area.width(), painter.fontMetrics().height())
        name = painter.fontMetrics().elidedText(game.name, Qt.ElideRight, line.width())
        painter.drawText(line, Qt.AlignHCenter | Qt.AlignVCenter | Qt.TextSingleLine, name)
        painter.restore()

    def helpEvent(self, event, view, option, index: QModelIndex) -> bool:
        if event.type() != QEvent.ToolTip or not index.isValid():
            return super().helpEvent(event, view, option, index)
        game = self.game_at(index)
        hours = f"{format_hours(game.hours)} played" if game.played else "No hours"
        QToolTip.showText(event.globalPos(), f"{game.name}\n{hours}", view)
        return True


class PosterView(QListView):
    """The games as a grid of posters."""

    def __init__(self, store: PosterStore, game_at: Callable[[QModelIndex], Game]) -> None:
        super().__init__()
        self.tiles = PosterDelegate(store, game_at, self)
        self.setItemDelegate(self.tiles)
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setUniformItemSizes(True)
        self.setEditTriggers(QListView.NoEditTriggers)
        self.setSelectionMode(QListView.SingleSelection)
        self.setVerticalScrollMode(QListView.ScrollPerPixel)
        self.setMouseTracking(True)
        self.update_grid()
        store.changed.connect(lambda _app_id: self.viewport().update())

    def update_grid(self) -> None:
        size = self.tiles.tile_size(self)
        self.setGridSize(size)
        self.verticalScrollBar().setSingleStep(size.height() // 4)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.StyleChange) and hasattr(self, "tiles"):
            self.update_grid()


class PosterPage(QWidget):
    """The poster grid, under a line that tells why there are no posters."""

    settings_requested = Signal()

    def __init__(self, store: PosterStore, game_at: Callable[[QModelIndex], Game]) -> None:
        super().__init__()
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.linkActivated.connect(lambda _link: self.settings_requested.emit())
        self.view = PosterView(store, game_at)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.hint)
        layout.addWidget(self.view, 1)

    def update_hint(self, loaded: bool, enabled: bool) -> None:
        """Say what is needed to see posters: loaded games, and downloading turned on."""
        lines = []
        if not loaded:
            lines.append("No games loaded yet. Press Load at the top right.")
        if not enabled:
            lines.append(
                "Downloading posters is off. "
                '<a href="settings">Turn it on in Source settings…</a>'
            )
        self.hint.setText("<br>".join(lines))
        self.hint.setVisible(bool(lines))
