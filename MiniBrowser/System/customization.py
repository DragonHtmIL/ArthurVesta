"""Profile-specific New Tab and application appearance editor."""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
)
from PySide6.QtGui import QPixmap, QFontDatabase

from json_manager import save_json
from ui_utils import apply_profile_appearance, normalize_color


class CustomizationDialog(QDialog):
    def __init__(self, profile, root: Path, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.root = root
        self.original_customization = dict(profile.customization)
        self.customization = dict(profile.customization)
        self.created_assets = []
        self.setWindowTitle("Customize New Tab / App")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.background_label = QLabel(Path(str(self.customization.get("Background", "background.png"))).name)
        background_button = QPushButton("Choose…")
        background_button.clicked.connect(self._choose_background)
        background_row = QHBoxLayout()
        background_row.addWidget(self.background_label)
        background_row.addWidget(background_button)
        form.addRow("New Tab background", background_row)
        self.font_label = QLabel(Path(str(self.customization.get("Font", "font.ttf"))).name)
        font_button = QPushButton("Choose…")
        font_button.clicked.connect(self._choose_font)
        font_row = QHBoxLayout()
        font_row.addWidget(self.font_label)
        font_row.addWidget(font_button)
        form.addRow("Application font", font_row)
        self.color = QLineEdit(str(self.customization.get("Color", "#ff64aa")))
        color_button = QPushButton("Pick…")
        color_button.clicked.connect(self._pick_color)
        color_row = QHBoxLayout()
        color_row.addWidget(self.color)
        color_row.addWidget(color_button)
        form.addRow("Accent color", color_row)
        self.show_time = QCheckBox("Show time")
        self.show_time.setChecked(self.customization.get("ShowTime", True))
        form.addRow(self.show_time)
        self.show_date = QCheckBox("Show date")
        self.show_date.setChecked(self.customization.get("ShowDate", True))
        form.addRow(self.show_date)
        self.show_search = QCheckBox("Show search input")
        self.show_search.setChecked(self.customization.get("ShowSearchInput", True))
        form.addRow(self.show_search)
        self.show_pinned_sites = QCheckBox("Show pinned sites shortcuts")
        self.show_pinned_sites.setChecked(self.customization.get("ShowPinnedSites", True))
        form.addRow(self.show_pinned_sites)
        layout.addLayout(form)
        save = QPushButton("Save")
        save.clicked.connect(self._save)
        layout.addWidget(save)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        layout.addWidget(cancel)
        apply_profile_appearance(self, profile, root)

    def _copy_asset(self, kind: str, file_filter: str) -> str:
        filename, _ = QFileDialog.getOpenFileName(self, f"Choose {kind}", "", file_filter)
        if not filename:
            return ""
        source = Path(filename)
        if kind == "background" and QPixmap(str(source)).isNull():
            QMessageBox.warning(self, "Customization", "That background image could not be loaded.")
            return ""
        if kind == "font":
            font_id = QFontDatabase.addApplicationFont(str(source))
            if font_id < 0:
                QMessageBox.warning(self, "Customization", "That font file could not be loaded.")
                return ""
            QFontDatabase.removeApplicationFont(font_id)
        destination = self.profile.folder / f"custom_{kind}_{uuid.uuid4().hex[:8]}{source.suffix.lower()}"
        try:
            shutil.copy2(source, destination)
        except OSError as exc:
            QMessageBox.critical(self, "Customization", f"Could not copy the selected file: {exc}")
            return ""
        self.created_assets.append(destination.name)
        return destination.name

    def _choose_background(self):
        filename = self._copy_asset("background", "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if filename:
            self.customization["Background"] = filename
            self.background_label.setText(filename)

    def _choose_font(self):
        filename = self._copy_asset("font", "Fonts (*.ttf *.otf)")
        if filename:
            self.customization["Font"] = filename
            self.font_label.setText(filename)

    def _pick_color(self):
        try:
            current = normalize_color(self.color.text())
        except ValueError:
            current = "#ff64aa"
        from PySide6.QtGui import QColor

        selected = QColorDialog.getColor(QColor(current), self, "Choose accent color")
        if selected.isValid():
            self.color.setText(selected.name())

    def _save(self):
        updated = dict(self.customization)
        try:
            updated["Color"] = normalize_color(self.color.text())
            updated["ShowTime"] = self.show_time.isChecked()
            updated["ShowDate"] = self.show_date.isChecked()
            updated["ShowSearchInput"] = self.show_search.isChecked()
            updated["ShowPinnedSites"] = self.show_pinned_sites.isChecked()
            save_json(self.profile.folder / "customization.json", updated)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Customization", str(exc))
            return
        self.profile.customization = updated
        referenced = {str(updated.get("Background", "")), str(updated.get("Font", ""))}
        candidates = set(self.created_assets)
        candidates.update(
            str(self.original_customization.get(key, ""))
            for key in ("Background", "Font")
        )
        for value in candidates - referenced:
            self._remove_custom_asset(value)
        self.accept()

    def reject(self):
        for filename in self.created_assets:
            self._remove_custom_asset(filename)
        super().reject()

    def _remove_custom_asset(self, filename: str):
        if not Path(filename).name.startswith("custom_"):
            return
        try:
            path = self.profile.safe_path(filename)
            if path.is_file():
                path.unlink()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Customization", f"Could not remove unused customization file: {exc}")
            return