"""Dialog for pinning a page as a profile shortcut or bookmark."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
)
from PySide6.QtCore import Qt

from json_manager import save_json
from search_manager import valid_web_url
from ui_utils import apply_profile_appearance


class PinShortcutDialog(QDialog):
    def __init__(self, profile, root: Path, url: str = "", title: str = "", parent=None):
        super().__init__(parent)
        self.profile = profile
        self.root = root
        self.setWindowTitle("Pin Shortcut")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(title)
        self.url = QLineEdit(url)
        self.destination = QComboBox()
        self.destination.addItem("Bookmark", "BookMarks")
        self.destination.addItem("New Tab shortcut", "PinedToMainPage")
        form.addRow("Name", self.name)
        form.addRow("Website URL", self.url)
        form.addRow("Destination", self.destination)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        apply_profile_appearance(self, profile, root)

    def _save(self):
        name, url = self.name.text().strip(), self.url.text().strip()
        key = self.destination.currentData()
        if not name or not valid_web_url(url) or key not in ("BookMarks", "PinedToMainPage"):
            QMessageBox.warning(self, "Pin Shortcut", "Enter a name and a valid HTTP(S) website URL.")
            return
        items = self.profile.shortcuts.setdefault(key, {})
        if name in items:
            result = QMessageBox.question(
                self, "Replace Shortcut", f"A shortcut named “{name}” already exists here. Replace it?"
            )
            if result != QMessageBox.StandardButton.Yes:
                return
        previous = items.get(name)
        items[name] = url
        try:
            save_json(self.profile.folder / "sites_shortcuts.json", self.profile.shortcuts)
        except OSError as exc:
            if previous is None:
                items.pop(name, None)
            else:
                items[name] = previous
            QMessageBox.critical(self, "Pin Shortcut", f"Could not save shortcut: {exc}")
            return
        self.accept()


class ManageShortcutsDialog(QDialog):
    def __init__(self, profile, root: Path, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.setWindowTitle("Remove Shortcut / Bookmark")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Select an item to remove from this profile:"))
        self.items = QListWidget()
        layout.addWidget(self.items)
        for key, label in (("PinedToMainPage", "New Tab shortcut"), ("BookMarks", "Bookmark")):
            for name in profile.shortcuts.get(key, {}):
                item = QListWidgetItem(f"{label}: {name}")
                item.setData(Qt.ItemDataRole.UserRole, (key, name))
                self.items.addItem(item)
        buttons = QHBoxLayout()
        remove = QPushButton("Remove")
        remove.clicked.connect(self._remove_selected)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        buttons.addWidget(remove)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        apply_profile_appearance(self, profile, root)

    def _remove_selected(self):
        item = self.items.currentItem()
        if item is None:
            QMessageBox.information(self, "Remove Shortcut", "Select a shortcut or bookmark first.")
            return
        key, name = item.data(Qt.ItemDataRole.UserRole)
        if QMessageBox.question(
            self, "Remove Shortcut", f"Remove “{name}” from this profile?"
        ) != QMessageBox.StandardButton.Yes:
            return
        value = self.profile.shortcuts.get(key, {}).pop(name, None)
        try:
            save_json(self.profile.folder / "sites_shortcuts.json", self.profile.shortcuts)
        except OSError as exc:
            if value is not None:
                self.profile.shortcuts[key][name] = value
            QMessageBox.critical(self, "Remove Shortcut", f"Could not remove shortcut: {exc}")
            return
        self.items.takeItem(self.items.row(item))