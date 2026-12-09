"""Dialog for creating a custom language catalog."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QScrollArea, QVBoxLayout, QWidget,
)

from language_manager import DEFAULT_TRANSLATIONS, apply_translations, create_language


class AddLanguageDialog(QDialog):
    def __init__(self, root: Path, parent=None, language_code: str | None = None):
        super().__init__(parent)
        self.root = root
        self.language_code = ""
        self.setWindowTitle("Add Language")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("e.g. French")
        self.code = QLineEdit()
        self.code.setPlaceholderText("e.g. french")
        form.addRow("Language name", self.name)
        form.addRow("Language code", self.code)
        layout.addLayout(form)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        translations_widget = QWidget()
        translations_layout = QVBoxLayout(translations_widget)
        translations_layout.setContentsMargins(4, 4, 4, 4)
        translations_layout.setSpacing(4)
        self.translation_fields = {}
        for source in DEFAULT_TRANSLATIONS:
            row = QHBoxLayout()
            label = QLabel(f"[{source}] →")
            label.setFixedWidth(320)
            label.setWordWrap(True)
            field = QLineEdit()
            field.setPlaceholderText("[...]")
            field.setAccessibleName(source)
            row.addWidget(label)
            row.addWidget(field, 1)
            translations_layout.addLayout(row)
            self.translation_fields[source] = field
        scroll.setWidget(translations_widget)
        layout.addWidget(scroll, 1)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self._save)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.resize(820, 720)
        apply_translations(self, root, language_code)

    def _save(self):
        translations = {
            source: field.text().strip()
            for source, field in self.translation_fields.items()
            if field.text().strip()
        }
        if not translations:
            QMessageBox.warning(self, "Add Language", "Enter at least one translation.")
            return
        try:
            self.language_code = create_language(
                self.root, self.name.text(), self.code.text(), translations
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Add Language", str(exc))
            return
        except OSError as exc:
            QMessageBox.critical(self, "Add Language", f"Could not create language file: {exc}")
            return
        self.accept()
