"""The per-source pages of the Settings window and the first start screen."""

from __future__ import annotations

from zoneinfo import available_timezones

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from export_inspector.gui import sources
from export_inspector.gui.common import (
    app_settings,
    dialog_start_path,
    line_edit,
    map_tile_key,
    save_map_tile_key,
    settings_text,
)
from export_inspector.gui.sources import SOURCES, Source

CARTO_KEY_URL = "https://carto.com/basemaps/apikey"
STEAM_EXPORT_URL = "https://www.lorenzostanco.com/lab/steam/"


def hint_label(text: str) -> QLabel:
    """Return a wrapping label for explanations; links open in the browser."""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setOpenExternalLinks(True)
    return label


def button_row(field: QWidget, *buttons: QPushButton) -> QHBoxLayout:
    row = QHBoxLayout()
    row.addWidget(field, 1)
    for button in buttons:
        row.addWidget(button)
    return row


class KeyEdit(QLineEdit):
    """A field for an API key, shown as dots until ``show_button`` is pressed.

    Put ``show_button`` next to the field, for example with ``button_row``.
    """

    def __init__(self, key: str = "") -> None:
        super().__init__(key)
        self.setPlaceholderText("Not set")
        self.show_button = QPushButton()
        self.show_button.clicked.connect(
            lambda: self.show_key(self.echoMode() == QLineEdit.EchoMode.Password)
        )
        self.show_key(False)

    def show_key(self, shown: bool) -> None:
        """Show the key as plain text, or as dots."""
        self.setEchoMode(QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password)
        self.show_button.setText("Hide" if shown else "Show")
        self.show_button.setAccessibleName("Hide API key" if shown else "Show API key")


class SourcePage(QWidget):
    """Settings of one export source. Nothing is saved until ``save`` is called."""

    enabled_changed = Signal(bool)
    convert_requested = Signal()

    def __init__(self, source: Source) -> None:
        super().__init__()
        self.source = source
        self.enabled = QCheckBox(f"Show the {source.title} tab")
        self.enabled.setChecked(sources.is_enabled(source.key))

        self.path = line_edit(source.path_hint, sources.source_path(source.key))
        browse_file = QPushButton(source.file_button)
        browse_file.clicked.connect(self.pick_file)
        buttons = [browse_file]
        if source.folder_button:
            browse_folder = QPushButton(source.folder_button)
            browse_folder.clicked.connect(self.pick_folder)
            buttons.append(browse_folder)

        self.fields = QWidget()
        form = QFormLayout(self.fields)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow("Path", button_row(self.path, *buttons))

        self.timezone: QComboBox | None = None
        if source.has_timezone:
            self.timezone = QComboBox()
            self.timezone.setEditable(True)
            self.timezone.setInsertPolicy(QComboBox.NoInsert)
            self.timezone.addItems(sorted(available_timezones()))
            completer = self.timezone.completer()
            completer.setFilterMode(Qt.MatchContains)
            completer.setCompletionMode(QCompleter.PopupCompletion)
            self.timezone.setCurrentText(sources.source_timezone(source.key))
            form.addRow("Timezone", self.timezone)

        self.index_file: QLineEdit | None = None
        self.index_max_body: QSpinBox | None = None
        if source.key == "google_mail":
            self.index_file = line_edit(
                "Where Convert mbox saves the index", settings_text(sources.INDEX_OUTPUT_SETTING)
            )
            browse_index = QPushButton("Browse…")
            browse_index.clicked.connect(self.pick_index_file)
            form.addRow("Index file", button_row(self.index_file, browse_index))
            self.index_max_body = QSpinBox()
            self.index_max_body.setRange(*sources.INDEX_MAX_BODY_RANGE)
            self.index_max_body.setValue(sources.index_max_body())
            form.addRow("Max body chars in index", self.index_max_body)
            self.convert_button = QPushButton("Convert mbox…")
            self.convert_button.clicked.connect(lambda: self.convert_requested.emit())
            convert_row = QHBoxLayout()
            convert_row.addWidget(self.convert_button)
            convert_row.addStretch(1)
            form.addRow("SQLite index", convert_row)
            form.addRow(
                hint_label(
                    "Makes a SQLite index of an .mbox file, which loads faster. This saves the "
                    "settings, closes this window and opens the converter."
                )
            )

        self.map_tile_key: KeyEdit | None = None
        if source.key == "runkeeper":
            self.map_tile_key = KeyEdit(map_tile_key())
            self.map_zoom = QCheckBox("Zoom the map with the text size")
            self.map_zoom.setChecked(sources.map_follows_text_size())
            form.addRow("Map", self.map_zoom)
            form.addRow(
                "CARTO API key", button_row(self.map_tile_key, self.map_tile_key.show_button)
            )
            form.addRow(
                hint_label(
                    "The route map uses CARTO basemap tiles, which need a key. Request a free "
                    f'non-commercial key at <a href="{CARTO_KEY_URL}">{CARTO_KEY_URL}</a>. '
                    "Leave its website restrictions empty."
                )
            )

        self.merge_repeats: QCheckBox | None = None
        if source.key == "trakt":
            self.merge_repeats = QCheckBox("Hide plays that were logged again within")
            self.merge_repeats.setChecked(sources.merges_repeats())
            self.merge_hours = QSpinBox()
            self.merge_hours.setRange(*sources.MERGE_HOURS_RANGE)
            self.merge_hours.setSuffix(" h")
            self.merge_hours.setValue(sources.merge_hours())
            self.merge_hours.setEnabled(self.merge_repeats.isChecked())
            self.merge_repeats.toggled.connect(self.merge_hours.setEnabled)
            merge_row = QHBoxLayout()
            merge_row.addWidget(self.merge_repeats)
            merge_row.addWidget(self.merge_hours)
            merge_row.addStretch(1)
            form.addRow("Duplicates", merge_row)
            form.addRow(
                hint_label(
                    "Trakt can log one viewing twice, such as a check-in and then as watched. "
                    "The first one stays and counts as one play. Its details show the others."
                )
            )

        self.download_posters: QCheckBox | None = None
        if source.key == "steam":
            form.addRow(
                hint_label(
                    f'Make the file at <a href="{STEAM_EXPORT_URL}">{STEAM_EXPORT_URL}</a> with '
                    "Export to CSV. It holds only the games shown there, so clear the site's "
                    "filters first to get the whole library."
                )
            )
            self.download_posters = QCheckBox("Download game posters from Steam")
            self.download_posters.setChecked(sources.downloads_posters())
            form.addRow("Posters", self.download_posters)
            form.addRow(
                hint_label(
                    "Gets the posters of the games you look at and keeps them on this computer. "
                    "Steam's servers can see which games those are. No login is used."
                )
            )

        self.off_hint = hint_label(
            f"{source.title} is off, so its tab is hidden. These settings are kept."
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.enabled)
        layout.addWidget(self.fields)
        layout.addWidget(self.off_hint)

        self.enabled.toggled.connect(self.show_enabled)
        self.enabled.toggled.connect(self.enabled_changed)
        self.show_enabled(self.enabled.isChecked())

    def show_enabled(self, enabled: bool) -> None:
        self.fields.setEnabled(enabled)
        self.off_hint.setVisible(not enabled)

    def pick_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            f"Select {self.source.title} export",
            dialog_start_path(f"{self.source.key}/input_path"),
            self.source.file_filter,
        )
        if path:
            self.path.setText(path)

    def pick_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self,
            f"Select {self.source.title} folder",
            dialog_start_path(f"{self.source.key}/input_path"),
        )
        if path:
            self.path.setText(path)

    def pick_index_file(self) -> None:
        # Overwriting is asked about when the conversion starts, not here.
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Choose SQLite index",
            sources.index_output_start(),
            "SQLite (*.sqlite);;All files (*)",
            options=QFileDialog.DontConfirmOverwrite,
        )
        if path:
            self.index_file.setText(path)

    def clear_paths(self) -> None:
        """Empty the path fields. Nothing is saved yet."""
        self.path.clear()
        if self.index_file is not None:
            self.index_file.clear()

    def invalid_timezone(self) -> str:
        """Return the chosen timezone name if it can't be used, else ""."""
        name = self.timezone.currentText().strip() if self.timezone else ""
        return name if name and not sources.is_valid_timezone(name) else ""

    def save(self) -> None:
        """Save this source's settings, also while it is off."""
        key = self.source.key
        sources.save_enabled(key, self.enabled.isChecked())
        sources.save_source_path(key, self.path.text())
        if self.timezone is not None:
            sources.save_source_timezone(key, self.timezone.currentText())
        if self.index_file is not None:
            sources.save_or_clear(sources.INDEX_OUTPUT_SETTING, self.index_file.text())
        if self.index_max_body is not None:
            sources.save_or_clear(
                sources.INDEX_MAX_BODY_SETTING, str(self.index_max_body.value())
            )
        if self.map_tile_key is not None:
            save_map_tile_key(self.map_tile_key.text())
            app_settings().setValue(sources.MAP_ZOOM_SETTING, self.map_zoom.isChecked())
        if self.merge_repeats is not None:
            app_settings().setValue(sources.MERGE_REPEATS_SETTING, self.merge_repeats.isChecked())
            app_settings().setValue(sources.MERGE_HOURS_SETTING, self.merge_hours.value())
        if self.download_posters is not None:
            app_settings().setValue(sources.POSTERS_SETTING, self.download_posters.isChecked())


class FirstStartDialog(QDialog):
    """Asks a new user which exports they have. Closing it without Continue saves nothing."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Export Inspector")
        heading = QLabel("Which exports do you have?")
        font = heading.font()
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() * 1.5)
        heading.setFont(font)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        layout.addWidget(heading)
        layout.addWidget(
            QLabel("Each one you tick gets its own tab. Change this later in File → Settings.")
        )
        self.checkboxes: dict[str, QCheckBox] = {}
        form = QFormLayout()
        form.setHorizontalSpacing(24)
        for source in SOURCES:
            checkbox = QCheckBox(source.title)
            checkbox.toggled.connect(self.update_continue)
            self.checkboxes[source.key] = checkbox
            form.addRow(checkbox, QLabel(source.description))
        layout.addLayout(form)
        self.continue_button = QPushButton("Continue")
        self.continue_button.setDefault(True)
        self.continue_button.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.continue_button)
        layout.addLayout(buttons)
        self.update_continue()

    def chosen(self) -> list[str]:
        """Return the keys of the ticked sources."""
        return [key for key, checkbox in self.checkboxes.items() if checkbox.isChecked()]

    def update_continue(self) -> None:
        self.continue_button.setEnabled(bool(self.chosen()))

    def accept(self) -> None:
        sources.save_enabled_sources(self.chosen())
        super().accept()
