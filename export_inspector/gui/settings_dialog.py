"""The Settings dialog (File > Settings…)."""

from __future__ import annotations

from jutils.theme import ThemeController
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from export_inspector.gui.appearance import (
    DETAIL_POINT_SIZE_MAX,
    TEXT_SCALE_MAX,
    TEXT_SCALE_MIN,
    TEXT_SCALE_STEP,
    AppearanceSettings,
    apply_appearance,
    detail_font,
    interface_font,
    load_appearance,
    monospace_families,
    save_appearance,
)
from export_inspector.gui.common import app_settings
from export_inspector.gui.source_pages import SourcePage
from export_inspector.gui.sources import CONVERT_MBOX_SETTING, SOURCES

PAGE_ROLE = Qt.UserRole + 1


class SettingsDialog(QDialog):
    """Settings window: a category list on the left and one page per category.

    Every export source has its own page, and a checkbox in the list that turns it on or
    off. Changes are only saved and applied on Apply or OK. ``source_key`` opens the
    dialog on that source's page. Themes are chosen in the picker of ``themes``, which
    applies and saves them at once.
    """

    sources_changed = Signal()

    def __init__(
        self,
        parent: QWidget | None = None,
        source_key: str | None = None,
        themes: ThemeController | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings — Export Inspector")

        self.categories = QListWidget()
        self.pages = QStackedWidget()
        self.categories.currentItemChanged.connect(self.show_page)

        self.scale_slider = QSlider(Qt.Horizontal)
        self.scale_slider.setRange(TEXT_SCALE_MIN, TEXT_SCALE_MAX)
        self.scale_slider.setSingleStep(5)
        self.scale_slider.setPageStep(TEXT_SCALE_STEP)
        self.scale_value = QLabel()
        scale_row = QHBoxLayout()
        scale_row.addWidget(self.scale_slider, 1)
        scale_row.addWidget(self.scale_value)
        appearance_form = QFormLayout()
        self.themes = themes
        self.theme_name = QLabel()
        self.theme_button = QPushButton("Choose theme…")
        self.theme_button.clicked.connect(lambda: self.themes.open_picker(parent=self))
        self.theme_button.setEnabled(themes is not None)
        if themes is not None:
            themes.theme_changed.connect(self.show_theme_name)
        self.show_theme_name()
        theme_row = QHBoxLayout()
        theme_row.addWidget(self.theme_name)
        theme_row.addWidget(self.theme_button)
        theme_row.addStretch(1)
        appearance_form.addRow("Theme", theme_row)
        appearance_form.addRow("Text size", scale_row)
        scale_hint = QLabel(
            "Relative to the system font. Shortcuts: Ctrl++ larger, Ctrl+- smaller, Ctrl+0 reset."
        )
        scale_hint.setWordWrap(True)
        self.add_page("Appearance", appearance_form, scale_hint)

        self.detail_family = QComboBox()
        self.detail_family.addItem("System monospace", "")
        for family in monospace_families():
            self.detail_family.addItem(family, family)
        self.detail_size = QSpinBox()
        self.detail_size.setRange(0, DETAIL_POINT_SIZE_MAX)
        self.detail_size.setSpecialValueText("Same as interface")
        self.detail_size.setSuffix(" pt")
        detail_form = QFormLayout()
        detail_form.addRow("Family", self.detail_family)
        detail_form.addRow("Size", self.detail_size)
        self.add_page("Detail panes", detail_form)

        self.preview_page_count = self.pages.count()

        forget_button = QPushButton("Forget saved paths")
        forget_button.clicked.connect(self.forget_paths)
        forget_row = QHBoxLayout()
        forget_row.addWidget(forget_button)
        forget_row.addStretch(1)
        self.forget_hint = QLabel("The paths are forgotten when you press Apply or OK.")
        self.forget_hint.setWordWrap(True)
        self.forget_hint.hide()
        self.forget_requested = False
        paths_hint = QLabel(
            "The app remembers the path of every source, and the files used by Convert mbox. "
            "Your export files are not touched."
        )
        paths_hint.setWordWrap(True)
        self.add_page("Paths", paths_hint, forget_row, self.forget_hint)

        self.add_heading("Sources")
        self.source_pages: dict[str, SourcePage] = {}
        for source in SOURCES:
            page = SourcePage(source)
            self.source_pages[source.key] = page
            item = self.add_page(source.title, page)
            item.setCheckState(Qt.Checked if page.enabled.isChecked() else Qt.Unchecked)
            page.enabled_changed.connect(
                lambda on, item=item: item.setCheckState(Qt.Checked if on else Qt.Unchecked)
            )
        self.categories.itemChanged.connect(self.source_item_changed)
        self.convert_mbox = False
        self.source_pages["google_mail"].convert_requested.connect(self.accept_and_convert)

        self.preview_text = QLabel("Example Pale Ale · Sample Brewery · 3.75")
        self.preview_mono = QLabel("2026-10-10 18:42  check-in #128")
        preview = QFrame()
        preview.setFrameShape(QFrame.StyledPanel)
        preview.setAutoFillBackground(True)
        preview.setBackgroundRole(QPalette.Base)
        preview_layout = QVBoxLayout(preview)
        preview_layout.addWidget(self.preview_text)
        preview_layout.addWidget(self.preview_mono)
        preview_layout.addStretch(1)

        right = QVBoxLayout()
        right.addWidget(self.pages)
        self.preview_box = QWidget()
        preview_box_layout = QVBoxLayout(self.preview_box)
        preview_box_layout.setContentsMargins(0, 0, 0, 0)
        preview_box_layout.addWidget(QLabel("Preview"))
        preview_box_layout.addWidget(preview, 1)
        right.addWidget(self.preview_box, 1)
        body = QHBoxLayout()
        body.addWidget(self.categories)
        body.addLayout(right, 1)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.RestoreDefaults
            | QDialogButtonBox.Cancel
            | QDialogButtonBox.Apply
            | QDialogButtonBox.Ok
        )
        self.buttons.button(QDialogButtonBox.RestoreDefaults).clicked.connect(
            self.restore_defaults
        )
        self.buttons.button(QDialogButtonBox.Apply).clicked.connect(self.apply)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        root = QVBoxLayout(self)
        root.addLayout(body, 1)
        root.addWidget(self.buttons)

        self.set_controls(load_appearance())
        self.scale_slider.valueChanged.connect(self.update_preview)
        self.detail_family.currentIndexChanged.connect(self.update_preview)
        self.detail_size.valueChanged.connect(self.update_preview)
        self.update_preview()
        if source_key is None:
            self.categories.setCurrentRow(0)
        else:
            self.show_source(source_key)
        self.categories.setFixedWidth(self.categories.sizeHintForColumn(0) + 40)
        metrics = QFontMetrics(self.font())
        self.resize(
            max(self.sizeHint().width(), metrics.horizontalAdvance("M") * 70),
            max(self.sizeHint().height(), metrics.height() * 18),
        )

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # The rows got their places before the theme's stylesheet, which makes them higher.
        self.categories.doItemsLayout()

    def add_heading(self, title: str) -> None:
        item = QListWidgetItem(title)
        item.setFlags(Qt.NoItemFlags)
        self.categories.addItem(item)

    def show_page(self, item: QListWidgetItem | None) -> None:
        """Show the page of a list item; the text preview only fits the text pages."""
        if item is None or item.data(PAGE_ROLE) is None:
            return
        index = item.data(PAGE_ROLE)
        self.pages.setCurrentIndex(index)
        self.preview_box.setVisible(index < self.preview_page_count)

    def show_source(self, key: str) -> None:
        """Select the page of the source ``key``."""
        page = self.pages.indexOf(self.source_pages[key].parentWidget())
        for row in range(self.categories.count()):
            if self.categories.item(row).data(PAGE_ROLE) == page:
                self.categories.setCurrentRow(row)

    def source_item_changed(self, item: QListWidgetItem) -> None:
        """Copy a list checkbox to its page, and show that page."""
        page = self.pages.widget(item.data(PAGE_ROLE)).findChild(SourcePage)
        page.enabled.setChecked(item.checkState() == Qt.Checked)
        self.categories.setCurrentItem(item)

    def add_page(self, title: str, *contents) -> QListWidgetItem:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 0, 0, 0)
        heading = QLabel(title)
        heading_font = QFont()
        heading_font.setBold(True)
        heading.setFont(heading_font)
        layout.addWidget(heading)
        for item in contents:
            if isinstance(item, QWidget):
                layout.addWidget(item)
            else:
                layout.addLayout(item)
        layout.addStretch(1)
        item = QListWidgetItem(title)
        item.setData(PAGE_ROLE, self.pages.addWidget(page))
        self.categories.addItem(item)
        return item

    def set_controls(self, appearance: AppearanceSettings) -> None:
        self.scale_slider.setValue(appearance.text_scale)
        index = self.detail_family.findData(appearance.detail_family)
        self.detail_family.setCurrentIndex(max(index, 0))
        self.detail_size.setValue(appearance.detail_point_size)

    def pending(self) -> AppearanceSettings:
        """Return the settings as currently chosen in the dialog."""
        return AppearanceSettings(
            text_scale=self.scale_slider.value(),
            detail_family=str(self.detail_family.currentData() or ""),
            detail_point_size=self.detail_size.value(),
        )

    def update_preview(self) -> None:
        appearance = self.pending()
        self.scale_value.setText(f"{appearance.text_scale} %")
        self.preview_text.setFont(interface_font(appearance))
        self.preview_mono.setFont(detail_font(appearance))

    def restore_defaults(self) -> None:
        """Reset the text settings; the source settings are kept."""
        self.set_controls(AppearanceSettings())

    def apply(self) -> bool:
        """Save and apply everything. Returns False, saving nothing, if a timezone is unknown."""
        for key, page in self.source_pages.items():
            name = page.invalid_timezone()
            if name:
                self.show_source(key)
                QMessageBox.warning(self, "Unknown timezone", f"Unknown timezone: {name}")
                return False
        appearance = self.pending()
        save_appearance(appearance)
        for page in self.source_pages.values():
            page.save()
        if self.forget_requested:
            app_settings().remove(CONVERT_MBOX_SETTING)
            self.forget_requested = False
            self.forget_hint.hide()
        # Before apply_appearance, so that it also reaches tabs created just now.
        self.sources_changed.emit()
        apply_appearance(appearance)
        self.update_preview()
        return True

    def forget_paths(self) -> None:
        """Empty every path field; Apply or OK saves that, Cancel keeps the paths."""
        for page in self.source_pages.values():
            page.clear_paths()
        self.forget_requested = True
        self.forget_hint.show()

    def show_theme_name(self) -> None:
        """Show the name of the theme in use, also after a choice in the picker."""
        theme = self.themes.current if self.themes is not None else None
        self.theme_name.setText(theme.name if theme else "System")

    def accept_and_convert(self) -> None:
        """Save and close like OK, and set ``convert_mbox`` so the caller opens the converter.

        The converter can't open on top: this dialog is modal, and its path field would
        overwrite the path of the new index.
        """
        self.accept()
        self.convert_mbox = self.result() == QDialog.Accepted

    def accept(self) -> None:
        if self.apply():
            super().accept()
