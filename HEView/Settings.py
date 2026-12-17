"""Language and configuration helpers for HEView."""
from __future__ import annotations

import configparser
import json
from pathlib import Path


class Settings:
    def __init__(self, base_dir: Path | None = None):
        self.base_dir = Path(base_dir or __file__).resolve().parent
        self.config_path = self.base_dir / "Config.ini"
        self.localizations_dir = self.base_dir / "localizations"
        self.languages = sorted(path.stem.upper() for path in self.localizations_dir.glob("*.json"))
        if "ENGLISH" not in self.languages:
            self.languages.insert(0, "ENGLISH")
        self.config = configparser.ConfigParser()
        try:
            self.config.read(self.config_path, encoding="utf-8")
        except (OSError, configparser.Error):
            pass
        requested = self.config.get("Settings", "lang", fallback="ENGLISH").strip().upper()
        self.language = requested if requested in self.languages else "ENGLISH"
        self._english = self._load("ENGLISH")
        self._translations = self._load(self.language)

    def _load(self, language: str) -> dict[str, str]:
        path = self.localizations_dir / f"{language}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(data, dict):
            return {}
        return {key: value for key, value in data.items() if isinstance(key, str) and isinstance(value, str)}

    def text(self, key: str, **values) -> str:
        message = self._translations.get(key) or self._english.get(key) or key
        try:
            return message.format(**values)
        except (KeyError, ValueError):
            return message

    def set_language(self, language: str) -> bool:
        language = language.strip().upper()
        if language not in self.languages:
            language = "ENGLISH"
        self.language = language
        self._translations = self._load(language)
        if not self.config.has_section("Settings"):
            self.config.add_section("Settings")
        self.config.set("Settings", "lang", language)
        try:
            with self.config_path.open("w", encoding="utf-8") as config_file:
                self.config.write(config_file)
        except OSError:
            # Keep the selected language for this session if config is read-only.
            return False
        return True
