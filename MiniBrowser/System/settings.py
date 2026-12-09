"""Per-profile settings dialog."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QInputDialog, QMessageBox, QPushButton, QVBoxLayout,
)

from language_manager import available_languages, selected_language
from search_manager import available_search_engines
from ui_utils import apply_profile_appearance


class SettingsDialog(QDialog):
    def __init__(self, profile, root: Path, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.root = root
        self.setWindowTitle(f"{profile.name} — Settings")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.save_storage = QCheckBox()
        self.save_storage.setChecked(bool(profile.settings.get("SaveLocalStorage", True)))
        self.save_history = QCheckBox()
        self.save_history.setChecked(bool(profile.settings.get("SaveHistory", True)))
        self.dark_mode = QCheckBox()
        self.dark_mode.setChecked(bool(profile.settings.get("DarkMode", False)))
        self.open_new_tab = QCheckBox()
        self.open_new_tab.setChecked(bool(profile.settings.get("OpenNewTabAfterOpenBrowser", True)))
        self.time_format = QComboBox()
        self.time_format.addItem("24-hour", "24h")
        self.time_format.addItem("12-hour (AM/PM)", "12h")
        time_index = self.time_format.findData(profile.settings.get("TimeFormat", "24h"))
        self.time_format.setCurrentIndex(max(0, time_index))
        self.language = QComboBox()
        self.language.setProperty("_minibrowser_i18n_exempt", True)
        language_code = selected_language(
            self.root, profile.settings.get("Language")
        )
        self._populate_languages(language_code)
        self.search_engine = QComboBox()
        self.search_engine.setProperty("_minibrowser_i18n_exempt", True)
        self.engines = self._available_engines()
        for name in self.engines:
            self.search_engine.addItem(name)
        selected = str(profile.settings.get("SelectedSearchEngine", "Google"))
        index = self.search_engine.findText(selected)
        self.search_engine.setCurrentIndex(index if index >= 0 else self.search_engine.findText("Google"))
        form.addRow("Save website storage", self.save_storage)
        form.addRow("Save tab history", self.save_history)
        form.addRow("Dark mode", self.dark_mode)
        form.addRow("Open a fresh tab at startup", self.open_new_tab)
        form.addRow("Clock format", self.time_format)
        language_row = QHBoxLayout()
        language_row.setContentsMargins(0, 0, 0, 0)
        language_row.addWidget(self.language, 1)
        add_language = QPushButton("➕ Add Language…")
        add_language.clicked.connect(self._add_language)
        language_row.addWidget(add_language)
        form.addRow("Language", language_row)
        form.addRow("Search engine", self.search_engine)
        add_engine = QPushButton("➕ Add Search Engine…")
        add_engine.clicked.connect(self._add_search_engine)
        form.addRow("", add_engine)
        layout.addLayout(form)
        customize = QPushButton("Customize New Tab / App…")
        customize.clicked.connect(self._customize)
        layout.addWidget(customize)
        manage_engines = QPushButton("Remove Custom Search Engine…")
        manage_engines.clicked.connect(self._remove_custom_engine)
        layout.addWidget(manage_engines)
        manage_shortcuts = QPushButton("Remove Shortcut / Bookmark…")
        manage_shortcuts.clicked.connect(self._manage_shortcuts)
        layout.addWidget(manage_shortcuts)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self._save)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        apply_profile_appearance(self, profile, root)

    def _available_engines(self):
        return available_search_engines(self.root, self.profile)

    def _populate_languages(self, selected):
        self.language.clear()
        for name, code in available_languages(self.root):
            self.language.addItem(name, code)
        index = self.language.findData(selected)
        if index < 0:
            index = self.language.findData("english")
        self.language.setCurrentIndex(max(0, index))

    def _add_language(self):
        from add_language import AddLanguageDialog

        dialog = AddLanguageDialog(
            self.root, self, self.language.currentData()
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._populate_languages(dialog.language_code)

    def _customize(self):
        from customization import CustomizationDialog

        dialog = CustomizationDialog(self.profile, self.root, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            window = self.parent()
            if window and hasattr(window, "apply_customization"):
                window.apply_customization()

    def _add_search_engine(self):
        from add_engaine import AddSearchEngineDialog

        previous = self.search_engine.currentText()
        existing = set(self.profile.engines)
        if AddSearchEngineDialog(self.profile, self.root, self).exec() != QDialog.DialogCode.Accepted:
            return
        engines = self._available_engines()
        added = next((name for name in self.profile.engines if name not in existing), None)
        selected = added if added in engines else previous
        if selected not in engines:
            selected = "Google" if "Google" in engines else next(iter(engines), "")
        self.engines = engines
        self.search_engine.clear()
        for name in engines:
            self.search_engine.addItem(name)
        self.search_engine.setCurrentIndex(self.search_engine.findText(selected))
        window = self.parent()
        if window and hasattr(window, "_refresh_new_tabs"):
            window._refresh_new_tabs()

    def _remove_custom_engine(self):
        names = [name for name in self.profile.engines if not name.startswith("description_")]
        if not names:
            QMessageBox.information(self, "Search Engines", "This profile has no custom search engines.")
            return
        name, accepted = QInputDialog.getItem(
            self, "Remove Search Engine", "Choose a profile search engine:", names, 0, False
        )
        if not accepted:
            return
        if QMessageBox.question(
            self, "Remove Search Engine", f"Remove “{name}” from this profile?"
        ) != QMessageBox.StandardButton.Yes:
            return
        template = self.profile.engines.pop(name)
        try:
            from json_manager import save_json

            save_json(self.profile.folder / "search_engines.json", self.profile.engines)
        except OSError as exc:
            self.profile.engines[name] = template
            QMessageBox.critical(self, "Search Engines", f"Could not remove search engine: {exc}")
            return
        current = self.search_engine.currentText()
        selected = str(self.profile.settings.get("SelectedSearchEngine", "Google"))
        valid = self._available_engines()
        fallback = "Google" if "Google" in valid else next(iter(valid), "Google")
        if name == selected:
            self.profile.settings["SelectedSearchEngine"] = fallback
            try:
                self.profile.write_settings()
            except OSError as exc:
                QMessageBox.critical(self, "Search Engines", f"Could not update the selected engine: {exc}")
        if current == name or current not in valid:
            current = fallback
        self.search_engine.clear()
        self.engines = valid
        for engine_name in valid:
            self.search_engine.addItem(engine_name)
        self.search_engine.setCurrentIndex(self.search_engine.findText(current))
        window = self.parent()
        if window and hasattr(window, "_refresh_new_tabs"):
            window._refresh_new_tabs()

    def _manage_shortcuts(self):
        from pin_shortcut import ManageShortcutsDialog

        ManageShortcutsDialog(self.profile, self.root, self).exec()
        window = self.parent()
        if window and hasattr(window, "_refresh_new_tabs"):
            window._refresh_new_tabs()

    def _save(self):
        selected = self.search_engine.currentText()
        if selected and selected not in self.engines:
            QMessageBox.warning(self, "Settings", "Select an available search engine.")
            return
        language_code = self.language.currentData()
        available_codes = {code for _name, code in available_languages(self.root)}
        if language_code not in available_codes:
            QMessageBox.warning(self, "Settings", "Select an available language.")
            return
        self.profile.settings.update({
            "SaveLocalStorage": self.save_storage.isChecked(),
            "SaveHistory": self.save_history.isChecked(),
            "DarkMode": self.dark_mode.isChecked(),
            "OpenNewTabAfterOpenBrowser": self.open_new_tab.isChecked(),
            "SelectedSearchEngine": selected or "Google",
            "TimeFormat": self.time_format.currentData(),
            "Language": language_code,
        })
        try:
            self.profile.write_settings()
        except OSError as exc:
            QMessageBox.critical(self, "Settings", f"Could not save settings: {exc}")
            return
        self.accept()
        window = self.parent()
        if window and hasattr(window, "_set_language"):
            window._set_language(language_code)