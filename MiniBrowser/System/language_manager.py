"""Language catalog loading and Qt widget translation helpers."""
from __future__ import annotations

import json
import re
from pathlib import Path

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QAbstractButton, QComboBox, QGroupBox, QLabel, QLineEdit, QWidget

from json_manager import load_json, save_json

DEFAULT_LANGUAGE = "english"
LANGUAGE_CODE = re.compile(r"[a-z0-9]+(?:[_-][a-z0-9]+)*\Z")

DEFAULT_TRANSLATIONS = {
    "MiniBrowser": "MiniBrowser",
    "Back": "Back",
    "Forward": "Forward",
    "Reload": "Reload",
    "Incognito": "Incognito",
    "Pin": "Pin",
    "Home": "Home",
    "Settings": "Settings",
    "Add search engine": "Add search engine",
    "New Tab": "New Tab",
    "Search or enter an address": "Search or enter an address",
    "Search": "Search",
    "Already on a New Tab": "Already on a New Tab",
    "New tab": "New tab",
    "Close tab": "Close tab",
    "Loading…": "Loading…",
    "Home/Main": "Home/Main",
    "Groups ▾": "Groups ▾",
    "Show other groups": "Show other groups",
    "+ Group": "+ Group",
    "Create a tab group": "Create a tab group",
    "Save website storage": "Save website storage",
    "Save tab history": "Save tab history",
    "Dark mode": "Dark mode",
    "Open a fresh tab at startup": "Open a fresh tab at startup",
    "Clock format": "Clock format",
    "Search engine": "Search engine",
    "Language": "Language",
    "24-hour": "24-hour",
    "12-hour (AM/PM)": "12-hour (AM/PM)",
    "➕ Add Search Engine…": "➕ Add Search Engine…",
    "➕ Add Language…": "➕ Add Language…",
    "Customize New Tab / App…": "Customize New Tab / App…",
    "Remove Custom Search Engine…": "Remove Custom Search Engine…",
    "Remove Shortcut / Bookmark…": "Remove Shortcut / Bookmark…",
    "Save": "Save",
    "Cancel": "Cancel",
    "Add Language": "Add Language",
    "Language name": "Language name",
    "Language code": "Language code",
    "e.g. French": "e.g. French",
    "e.g. french": "e.g. french",
    "Navigation": "Navigation",
    "Add Profile…": "Add Profile…",
    "Edit Profile": "Edit Profile",
    "Add Search Engine": "Add Search Engine",
    "Name": "Name",
    "URL template": "URL template",
    "New Group": "New Group",
    "Rename Group": "Rename Group",
    "Close": "Close",
    "Remove": "Remove",
    "Profile": "Profile",
    "Pin Shortcut": "Pin Shortcut",
    "Bookmark": "Bookmark",
    "New Tab shortcut": "New Tab shortcut",
    "Remove Shortcut / Bookmark": "Remove Shortcut / Bookmark",
    "Customize New Tab / App": "Customize New Tab / App",
    "Remove Profile": "Remove Profile",
    "Unpin group": "Unpin group",
    "Pin group": "Pin group",
    "Rename group": "Rename group",
    "Delete group and move its tabs to Main": "Delete group and move its tabs to Main",
    "Group name:": "Group name:",
    "Enter a unique group name other than Main.": "Enter a unique group name other than Main.",
    "New group name:": "New group name:",
    "New Tab background": "New Tab background",
    "Application font": "Application font",
    "Accent color": "Accent color",
    "Show time": "Show time",
    "Show date": "Show date",
    "Show search input": "Show search input",
    "Show pinned sites shortcuts": "Show pinned sites shortcuts",
    "Customization": "Customization",
    "That background image could not be loaded.": "That background image could not be loaded.",
    "That font file could not be loaded.": "That font file could not be loaded.",
    "That address is not a valid URL.": "That address is not a valid URL.",
    "Website URL": "Website URL",
    "Destination": "Destination",
    "Search Engines": "Search Engines",
    "Remove Search Engine": "Remove Search Engine",
    "Choose a profile search engine:": "Choose a profile search engine:",
    "This profile has no custom search engines.": "This profile has no custom search engines.",
    "Select an available search engine.": "Select an available search engine.",
    "Enter a name and a valid HTTP(S) website URL.": "Enter a name and a valid HTTP(S) website URL.",
    "Remove Shortcut": "Remove Shortcut",
    "Select a shortcut or bookmark first.": "Select a shortcut or bookmark first.",
    "Add Profile": "Add Profile",
    "Enter a profile name.": "Enter a profile name.",
    "Profiles": "Profiles",
    "The selected profile no longer exists.": "The selected profile no longer exists.",
    "MiniBrowser must keep at least one profile.": "MiniBrowser must keep at least one profile.",
    "Screenshot": "Screenshot",
}


def language_directory(root: Path) -> Path:
    return root / "System" / "Languages"


def _language_path(root: Path, code: str) -> Path:
    if not LANGUAGE_CODE.fullmatch(code):
        raise ValueError("Invalid language code.")
    return language_directory(root) / f"{code}.json"


def ensure_default_language(root: Path) -> Path:
    path = _language_path(root, DEFAULT_LANGUAGE)
    if not path.is_file():
        save_json(path, {"Name": "English", "Translations": DEFAULT_TRANSLATIONS})
    return path


def _read_language(path: Path) -> dict | None:
    try:
        with path.open("r", encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"MiniBrowser: could not read language file {path}: {exc}")
        return None
    if not isinstance(data, dict):
        print(f"MiniBrowser: language file {path} must contain a JSON object.")
        return None
    return data


def available_languages(root: Path) -> list[tuple[str, str]]:
    ensure_default_language(root)
    options = []
    for path in sorted(language_directory(root).glob("*.json")):
        if not LANGUAGE_CODE.fullmatch(path.stem):
            continue
        data = _read_language(path)
        if not data or not isinstance(data.get("Name"), str):
            continue
        if not isinstance(data.get("Translations"), dict):
            continue
        options.append((data["Name"], path.stem))
    if not any(code == DEFAULT_LANGUAGE for _name, code in options):
        options.insert(0, ("English", DEFAULT_LANGUAGE))
    return options


def selected_language(root: Path, preferred_code: str | None = None) -> str:
    if isinstance(preferred_code, str) and LANGUAGE_CODE.fullmatch(preferred_code):
        preferred_path = language_directory(root) / f"{preferred_code}.json"
        if preferred_path.is_file():
            return preferred_code
    settings_path = root / "System" / "system_browser_settings.js"
    settings = load_json(settings_path, {}) if settings_path.is_file() else {}
    code = settings.get("Language", DEFAULT_LANGUAGE)
    if not isinstance(code, str) or not LANGUAGE_CODE.fullmatch(code):
        return DEFAULT_LANGUAGE
    path = language_directory(root) / f"{code}.json"
    return code if path.is_file() else DEFAULT_LANGUAGE


def load_translations(root: Path, code: str | None = None) -> dict[str, str]:
    ensure_default_language(root)
    language_code = code or selected_language(root)
    if not LANGUAGE_CODE.fullmatch(language_code):
        language_code = DEFAULT_LANGUAGE
    base_data = _read_language(_language_path(root, DEFAULT_LANGUAGE)) or {}
    requested_path = language_directory(root) / f"{language_code}.json"
    requested_data = base_data if language_code == DEFAULT_LANGUAGE else _read_language(requested_path)
    base = base_data.get("Translations", {})
    requested = requested_data.get("Translations", {}) if requested_data else {}
    if not isinstance(base, dict):
        base = {}
    if not isinstance(requested, dict):
        requested = {}
    result = dict(DEFAULT_TRANSLATIONS)
    result.update({key: value for key, value in base.items() if isinstance(key, str) and isinstance(value, str)})
    result.update({key: value for key, value in requested.items() if isinstance(key, str) and isinstance(value, str)})
    return result


def create_language(
    root: Path, name: str, code: str, translations: dict[str, str] | None = None
) -> str:
    display_name = name.strip()
    language_code = code.strip().lower()
    if not display_name:
        raise ValueError("Enter a language name.")
    if not LANGUAGE_CODE.fullmatch(language_code):
        raise ValueError("Use lowercase letters, numbers, underscores, or hyphens for the language code.")
    path = _language_path(root, language_code)
    if path.exists():
        raise ValueError("A language with that code already exists.")
    catalog_translations = load_translations(root, DEFAULT_LANGUAGE)
    if translations:
        catalog_translations.update({
            key: value.strip()
            for key, value in translations.items()
            if isinstance(key, str) and isinstance(value, str) and value.strip()
        })
    save_json(path, {"Name": display_name, "Translations": catalog_translations})
    return language_code


def _translate_object_text(obj, property_name: str, getter_name: str, setter_name: str, translations):
    source_property = f"_minibrowser_i18n_{property_name}"
    source = obj.property(source_property)
    if source is None:
        source = getattr(obj, getter_name)()
        obj.setProperty(source_property, source)
    if isinstance(source, str) and source:
        getattr(obj, setter_name)(translations.get(source, source))


def apply_translations(widget: QWidget, root: Path, code: str | None = None) -> None:
    translations = load_translations(root, code)
    widgets = [widget, *widget.findChildren(QWidget)]
    for child in widgets:
        if child.property("_minibrowser_i18n_exempt"):
            continue
        _translate_object_text(child, "title", "windowTitle", "setWindowTitle", translations)
        _translate_object_text(child, "tooltip", "toolTip", "setToolTip", translations)
        if isinstance(child, (QAbstractButton, QLabel)):
            _translate_object_text(child, "text", "text", "setText", translations)
        elif isinstance(child, QGroupBox):
            _translate_object_text(child, "text", "title", "setTitle", translations)
        elif isinstance(child, QLineEdit):
            _translate_object_text(
                child, "placeholder", "placeholderText", "setPlaceholderText", translations
            )
        elif isinstance(child, QComboBox):
            item_keys = child.property("_minibrowser_i18n_items")
            if not isinstance(item_keys, list) or len(item_keys) != child.count():
                item_keys = [child.itemText(index) for index in range(child.count())]
                child.setProperty("_minibrowser_i18n_items", item_keys)
            for index, source in enumerate(item_keys):
                if isinstance(source, str):
                    child.setItemText(index, translations.get(source, source))
    for action in widget.findChildren(QAction):
        if action.property("_minibrowser_i18n_exempt"):
            continue
        _translate_object_text(action, "text", "text", "setText", translations)
        _translate_object_text(action, "tooltip", "toolTip", "setToolTip", translations)
