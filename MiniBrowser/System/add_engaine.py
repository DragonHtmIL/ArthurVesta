"""Custom search-engine dialog (module name retained for compatibility)."""
from __future__ import annotations

from pathlib import Path
from search_manager import valid_search_template

from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QMessageBox, QVBoxLayout,
)

from json_manager import save_json
from ui_utils import apply_profile_appearance


validate_template = valid_search_template


class AddSearchEngineDialog(QDialog):
    def __init__(self, profile, root: Path, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.root = root
        self.setWindowTitle("Add Search Engine")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit()
        self.template = QLineEdit()
        self.template.setPlaceholderText("https://example.com/search?q=%s")
        form.addRow("Name", self.name)
        form.addRow("URL template", self.template)
        layout.addLayout(form)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self._save)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        apply_profile_appearance(self, profile, root)

    def _save(self):
        name, template = self.name.text().strip(), self.template.text().strip()
        if not name or name.startswith("description_") or not validate_template(template):
            QMessageBox.warning(self, "Add Search Engine", "Enter a unique name and a valid HTTP(S) URL containing %s.")
            return
        from json_manager import load_json

        defaults = load_json(self.root / "System" / "main_search_engeine.json", {})
        if name in defaults or name in self.profile.engines:
            QMessageBox.warning(self, "Add Search Engine", "That engine name already exists.")
            return
        self.profile.engines[name] = template
        try:
            save_json(self.profile.folder / "search_engines.json", self.profile.engines)
        except OSError as exc:
            self.profile.engines.pop(name, None)
            QMessageBox.critical(self, "Add Search Engine", f"Could not save search engine: {exc}")
            return
        self.accept()