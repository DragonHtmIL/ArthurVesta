"""Profile discovery and validation."""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

from json_manager import load_json, save_json

DEFAULT_SETTINGS = {
    "SaveLocalStorage": True, "SaveHistory": True, "DarkMode": False,
    "OpenNewTabAfterOpenBrowser": True, "SelectedSearchEngine": "Google",
    "TimeFormat": "24h",
}
DEFAULT_CUSTOMIZATION = {
    "Background": "background.png", "Font": "font.ttf", "Color": "#ff64aa",
    "ShowTime": True, "ShowDate": True, "ShowSearchInput": True, "ShowPinnedSites": True,
}
DEFAULT_SHORTCUTS = {"PinedToMainPage": {}, "BookMarks": {}}
DEFAULT_TABS = {"Main": {}, "Groups": {}, "Pined": []}


class Profile:
    def __init__(self, folder: Path):
        self.folder = folder.resolve()
        self.info = load_json(self.folder / "profile_info.json", {"Name": self.folder.name})
        for key in ("LocalStorages", "NotSaveLocalStorages"):
            if not isinstance(self.info.get(key), dict):
                self.info[key] = {}
        self.name = str(self.info.get("Name", self.folder.name))
        self.settings = load_json(self.folder / "settings.json", DEFAULT_SETTINGS)
        self.settings = {**DEFAULT_SETTINGS, **self.settings}
        for key in ("SaveLocalStorage", "SaveHistory", "DarkMode", "OpenNewTabAfterOpenBrowser"):
            if not isinstance(self.settings.get(key), bool):
                self.settings[key] = DEFAULT_SETTINGS[key]
        if not isinstance(self.settings.get("SelectedSearchEngine"), str):
            self.settings["SelectedSearchEngine"] = "Google"
        if self.settings.get("TimeFormat") not in ("24h", "12h"):
            self.settings["TimeFormat"] = "24h"
        if "Language" in self.settings and not isinstance(self.settings["Language"], str):
            self.settings.pop("Language")
        self.tabs = load_json(self.folder / "tabs.json", DEFAULT_TABS)
        if not isinstance(self.tabs.get("Main"), dict):
            self.tabs["Main"] = {}
        self.tabs["Main"] = {
            str(tab_id): url if isinstance(url, str) else ""
            for tab_id, url in self.tabs["Main"].items()
        }
        if not isinstance(self.tabs.get("Groups"), dict):
            self.tabs["Groups"] = {}
        if not isinstance(self.tabs.get("Pined"), list):
            self.tabs["Pined"] = []
        else:
            self.tabs["Pined"] = [str(name) for name in self.tabs["Pined"] if isinstance(name, str)]
        if not isinstance(self.tabs.get("GroupURLs"), dict):
            self.tabs["GroupURLs"] = {}
        self.history = load_json(self.folder / "history.json", {})
        self.engines = load_json(self.folder / "search_engines.json", {})
        if not isinstance(self.engines, dict):
            self.engines = {}
        self.shortcuts = load_json(self.folder / "sites_shortcuts.json", DEFAULT_SHORTCUTS)
        for key, default in DEFAULT_SHORTCUTS.items():
            if not isinstance(self.shortcuts.get(key), dict):
                self.shortcuts[key] = dict(default)
        self.customization = {
            **DEFAULT_CUSTOMIZATION,
            **load_json(self.folder / "customization.json", DEFAULT_CUSTOMIZATION),
        }
        for key in ("ShowTime", "ShowDate", "ShowSearchInput", "ShowPinnedSites"):
            if not isinstance(self.customization.get(key), bool):
                self.customization[key] = DEFAULT_CUSTOMIZATION[key]
        for key, groups in self.tabs["Groups"].items():
            if not isinstance(groups, list):
                self.tabs["Groups"][key] = []
            else:
                self.tabs["Groups"][key] = [str(tab_id) for tab_id in groups]
        for key, urls in self.tabs["GroupURLs"].items():
            if not isinstance(urls, dict):
                self.tabs["GroupURLs"][key] = {}

    def safe_path(self, relative_path: str) -> Path:
        candidate = (self.folder / relative_path).resolve()
        if candidate != self.folder and self.folder not in candidate.parents:
            raise ValueError("Profile path escapes its profile folder")
        return candidate

    def write_settings(self) -> None:
        save_json(self.folder / "settings.json", self.settings)

    def write_info(self) -> None:
        self.info["Name"] = self.name
        save_json(self.folder / "profile_info.json", self.info)


class ProfileManager:
    def __init__(self, root: Path):
        self.root = root
        self.profiles_dir = root / "Profiles"
        self.profiles_dir.mkdir(parents=True, exist_ok=True)

    def all(self) -> list[Profile]:
        base = self.profiles_dir.resolve()
        return [
            Profile(path) for path in sorted(self.profiles_dir.iterdir())
            if not path.is_symlink() and path.is_dir() and path.resolve().parent == base
        ]

    def default(self) -> Profile:
        last_folder = load_json(self.root / "System" / "last_profile.json", {}).get("Folder")
        profiles = self.all()
        if profiles:
            if isinstance(last_folder, str) and last_folder:
                try:
                    selected = Path(last_folder).resolve()
                    if selected.parent == self.profiles_dir.resolve():
                        return next((p for p in profiles if p.folder == selected), profiles[0])
                except (OSError, ValueError):
                    pass
            return next((p for p in profiles if p.folder.name == "ExampleProfile"), profiles[0])
        raise RuntimeError("No profiles found. Create a folder under Profiles first.")

    def remember(self, profile: Profile) -> None:
        save_json(self.root / "System" / "last_profile.json", {"Folder": str(profile.folder)})

    def create(self, name: str, image_path: str | None = None) -> Profile:
        display_name = name.strip()
        if not display_name:
            raise ValueError("Enter a profile name.")
        safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", display_name).strip(" .")
        if not safe_name:
            raise ValueError("The profile name cannot be used as a folder name.")
        if safe_name.split(".")[0].upper() in {
            "CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10)),
        }:
            raise ValueError("That name is reserved by Windows.")
        folder = self.profiles_dir / safe_name
        if folder.exists():
            raise ValueError("A profile with that folder name already exists.")
        defaults: dict[str, Any] = {
            "profile_info.json": {"Name": display_name, "LocalStorages": {}, "NotSaveLocalStorages": {}},
            "settings.json": DEFAULT_SETTINGS,
            "customization.json": DEFAULT_CUSTOMIZATION,
            "tabs.json": DEFAULT_TABS,
            "history.json": {},
            "search_engines.json": {},
            "sites_shortcuts.json": DEFAULT_SHORTCUTS,
        }
        try:
            folder.mkdir(parents=True)
            (folder / "LocalStorages").mkdir()
            for filename, value in defaults.items():
                save_json(folder / filename, value)
            for filename, fallback in (
                ("background.png", "background_default.png"),
                ("font.ttf", "font_default.ttf"),
                ("picture.png", "picture_default.png"),
            ):
                source = Path(image_path) if filename == "picture.png" and image_path else None
                if source is None or not source.is_file():
                    source = self.root / "System" / fallback
                if source.is_file():
                    shutil.copy2(source, folder / filename)
        except OSError:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return Profile(folder)

    def rename_display_name(self, profile: Profile, name: str) -> None:
        display_name = name.strip()
        if not display_name:
            raise ValueError("Enter a profile name.")
        profile.name = display_name
        profile.write_info()

    def delete(self, profile: Profile) -> None:
        folder = profile.folder.resolve()
        base = self.profiles_dir.resolve()
        entry = self.profiles_dir / folder.name
        if (
            folder.parent != base
            or folder == base
            or entry.is_symlink()
            or entry.resolve() != folder
        ):
            raise ValueError("Refusing to delete a folder outside Profiles.")
        if not folder.is_dir():
            raise FileNotFoundError("The profile folder no longer exists.")
        shutil.rmtree(folder)
