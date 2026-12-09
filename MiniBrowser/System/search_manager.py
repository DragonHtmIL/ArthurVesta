"""URL/search resolution shared by the address bar and New Tab page."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote, urlsplit

from json_manager import load_json

GOOGLE_TEMPLATE = "https://www.google.com/search?q=%s"


def valid_search_template(template) -> bool:
    if not isinstance(template, str) or "%s" not in template:
        return False
    if any(character.isspace() or ord(character) < 32 for character in template):
        return False
    try:
        parsed = urlsplit(template.replace("%s", "search"))
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except ValueError:
        return False


def valid_web_url(value: str) -> bool:
    if not isinstance(value, str) or any(character.isspace() or ord(character) < 32 for character in value):
        return False
    try:
        parsed = urlsplit(value.strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except ValueError:
        return False


def available_search_engines(root: Path, profile) -> dict[str, str]:
    defaults = load_json(root / "System" / "main_search_engeine.json", {})
    default_names = {name for name in defaults if not name.startswith("description_")}
    engines = {
        name: template for name, template in defaults.items()
        if not name.startswith("description_") and valid_search_template(template)
    }
    for name, template in profile.engines.items():
        if not name.startswith("description_") and name not in default_names and valid_search_template(template):
            engines[name] = template
    return engines


def search_template(engines: dict[str, str], selected_name: str) -> str:
    selected = engines.get(selected_name)
    if valid_search_template(selected):
        return selected
    google = engines.get("Google")
    if valid_search_template(google):
        return google
    return GOOGLE_TEMPLATE


def search_url(text: str, engines: dict[str, str], selected_name: str) -> str:
    template = search_template(engines, selected_name)
    return template.replace("%s", quote(text, safe=""))


def resolve_address(text: str, engines: dict[str, str], selected_name: str) -> str | None:
    value = text.strip()
    if not value:
        return None
    if value.lower().startswith(("http://", "https://", "file://")):
        return value
    return search_url(value, engines, selected_name)
