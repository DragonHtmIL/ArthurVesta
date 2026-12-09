import sys
import tempfile
import unittest
from pathlib import Path

SYSTEM = Path(__file__).resolve().parents[1] / "System"
sys.path.insert(0, str(SYSTEM))

from add_engaine import validate_template
from check_requirements import required_pyside_version, version_at_least
from language_manager import (
    DEFAULT_TRANSLATIONS, available_languages, create_language, load_translations,
    selected_language,
)
from json_manager import load_json, save_json
from pin_shortcut import valid_web_url
from profile_manager import ProfileManager
from search_manager import resolve_address, valid_web_url
from ui_utils import normalize_color


class JsonManagerTests(unittest.TestCase):
    def test_invalid_json_returns_independent_defaults(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "settings.json"
            path.write_text("{", encoding="utf-8")
            first = load_json(path, {"enabled": True})
            first["enabled"] = False
            second = load_json(path, {"enabled": True})
            self.assertEqual(second, {"enabled": True})

    def test_atomic_json_round_trip(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "nested" / "data.json"
            save_json(path, {"name": "Profile"})
            self.assertEqual(load_json(path, {}), {"name": "Profile"})


class RequirementCheckTests(unittest.TestCase):
    def test_pyside_versions_are_compared_numerically(self):
        self.assertTrue(version_at_least("6.10.0", "6.8"))
        self.assertTrue(version_at_least("6.8", "6.8.0"))
        self.assertFalse(version_at_least("6.7.9", "6.8"))

    def test_pyside_minimum_is_read_from_requirements_file(self):
        self.assertEqual(required_pyside_version(), "6.8")


class ProfileManagerTests(unittest.TestCase):
    def test_profile_creation_is_isolated_and_rejects_duplicate_names(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager = ProfileManager(Path(temporary))
            profile = manager.create("Personal")
            self.assertTrue((profile.folder / "LocalStorages").is_dir())
            self.assertTrue((profile.folder / "settings.json").is_file())
            self.assertTrue(profile.customization["ShowTime"])
            self.assertTrue(profile.customization["ShowDate"])
            self.assertTrue(profile.customization["ShowSearchInput"])
            self.assertTrue(profile.customization["ShowPinnedSites"])
            with self.assertRaises(ValueError):
                manager.create("Personal")
            with self.assertRaises(ValueError):
                profile.safe_path("../outside.json")

    def test_invalid_setting_types_use_safe_defaults(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager = ProfileManager(Path(temporary))
            profile = manager.create("Personal")
            save_json(profile.folder / "settings.json", {
                "SaveHistory": "false",
                "OpenNewTabAfterOpenBrowser": 0,
                "SelectedSearchEngine": [],
                "TimeFormat": "AMPM",
                "Language": [],
            })
            loaded = manager.all()[0]
            self.assertTrue(loaded.settings["SaveHistory"])
            self.assertTrue(loaded.settings["OpenNewTabAfterOpenBrowser"])
            self.assertEqual(loaded.settings["SelectedSearchEngine"], "Google")
            self.assertEqual(loaded.settings["TimeFormat"], "24h")
            self.assertNotIn("Language", loaded.settings)

    def test_invalid_new_tab_visibility_values_use_defaults(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager = ProfileManager(Path(temporary))
            profile = manager.create("Personal")
            save_json(profile.folder / "customization.json", {
                "ShowTime": "false",
                "ShowDate": False,
                "ShowSearchInput": 0,
            })

            loaded = manager.all()[0]

            self.assertTrue(loaded.customization["ShowTime"])
            self.assertFalse(loaded.customization["ShowDate"])
            self.assertTrue(loaded.customization["ShowSearchInput"])
            self.assertTrue(loaded.customization["ShowPinnedSites"])

    def test_time_format_is_saved_and_loaded(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager = ProfileManager(Path(temporary))
            profile = manager.create("Personal")
            profile.settings["TimeFormat"] = "12h"
            profile.write_settings()
            self.assertEqual(manager.all()[0].settings["TimeFormat"], "12h")

    def test_profile_deletion_removes_only_selected_folder(self):
        with tempfile.TemporaryDirectory() as temporary:
            manager = ProfileManager(Path(temporary))
            selected = manager.create("Selected")
            retained = manager.create("Retained")
            manager.delete(selected)
            self.assertFalse(selected.folder.exists())
            self.assertTrue(retained.folder.is_dir())


class LanguageManagerTests(unittest.TestCase):
    def test_custom_language_catalog_is_created_and_falls_back_to_english(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            code = create_language(root, "French", "fr", {"Back": "Retour"})
            catalog = root / "System" / "Languages" / "fr.json"
            self.assertTrue(catalog.is_file())
            self.assertIn(("French", "fr"), available_languages(root))

            data = load_json(catalog, {})
            self.assertEqual(data["Translations"]["Back"], "Retour")
            self.assertEqual(set(data["Translations"]), set(DEFAULT_TRANSLATIONS))
            translations = load_translations(root, code)
            self.assertEqual(translations["Back"], "Retour")
            self.assertEqual(translations["Forward"], "Forward")

    def test_language_codes_are_validated_and_duplicates_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaises(ValueError):
                create_language(root, "Invalid", "../outside")
            create_language(root, "French", "fr")
            with self.assertRaises(ValueError):
                create_language(root, "Another French", "fr")

    def test_language_choice_is_profile_specific_with_global_fallback(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            settings_path = root / "System" / "system_browser_settings.js"
            save_json(settings_path, {
                "WindowWidth": 1059, "WindowHeight": 650, "Language": "de",
            })
            create_language(root, "French", "fr")
            create_language(root, "German", "de")
            manager = ProfileManager(root)
            personal = manager.create("Personal")
            manager.create("Work")
            personal.settings["Language"] = "fr"
            personal.write_settings()

            profiles = {profile.name: profile for profile in manager.all()}
            self.assertEqual(
                selected_language(root, profiles["Personal"].settings.get("Language")),
                "fr",
            )
            self.assertEqual(
                selected_language(root, profiles["Work"].settings.get("Language")),
                "de",
            )
            self.assertEqual(selected_language(root, "missing"), "de")
            self.assertEqual(load_json(settings_path, {}), {
                "WindowWidth": 1059, "WindowHeight": 650, "Language": "de",
            })


class InputValidationTests(unittest.TestCase):
    def test_color_formats_are_normalized(self):
        self.assertEqual(normalize_color("rgb(255,100,170)"), "#ff64aa")
        self.assertEqual(normalize_color("#FF64AA"), "#ff64aa")
        self.assertTrue(normalize_color("hsl(333, 100%, 70%)").startswith("#"))
        with self.assertRaises(ValueError):
            normalize_color("rgb(256,0,0)")

    def test_search_templates_and_shortcut_urls(self):
        self.assertTrue(validate_template("https://search.example/?q=%s"))
        self.assertFalse(validate_template("javascript:alert(%s)"))
        self.assertFalse(validate_template("https://search.example/?q=missing"))
        self.assertTrue(valid_web_url("https://example.com/path"))
        self.assertFalse(valid_web_url("file:///C:/private.txt"))
        engines = {"Google": "https://search.example/?q=%s"}
        self.assertEqual(
            resolve_address("two words", engines, "Google"),
            "https://search.example/?q=two%20words",
        )
        self.assertEqual(
            resolve_address("https://example.com", engines, "Google"),
            "https://example.com",
        )


if __name__ == "__main__":
    unittest.main()
