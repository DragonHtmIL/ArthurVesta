"""Main MiniBrowser window, profile switching, and grouped tab management."""
from __future__ import annotations

import html
import json
import base64
import mimetypes
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

from PySide6.QtCore import QCoreApplication, QEvent, QTimer, Qt, QUrl
from PySide6.QtGui import QAction, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QMenu, QMessageBox, QScrollArea, QStackedWidget, QToolBar,
    QToolButton, QVBoxLayout, QWidget, QWidgetAction, QInputDialog,
)
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView

from add_profile import AddProfileDialog
from incognito import create_incognito_profile
from json_manager import load_json, save_json
from language_manager import apply_translations, load_translations, selected_language
from profile_manager import Profile, ProfileManager
from search_manager import (
    available_search_engines, resolve_address, search_template, search_url,
    valid_search_template, valid_web_url,
)
from ui_utils import apply_profile_appearance, normalize_color, validated_profile_asset


@dataclass
class BrowserTab:
    tab_id: str
    group: str
    view: QWebEngineView
    incognito: bool = False
    is_new_tab: bool = False
    history_restore: list[str] = field(default_factory=list)
    history_restore_index: int = -1
    history_restore_step: int = 0
    restoring_history: bool = False
    imported_domains: set[str] = field(default_factory=set)


class BrowserPage(QWebEnginePage):
    def __init__(self, profile, view, handler):
        super().__init__(profile, view)
        self.handler = handler

    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        scheme = url.scheme().lower()
        if scheme in ("minibrowser-search", "minibrowser-engine"):
            self.handler(url)
            return False
        return super().acceptNavigationRequest(url, navigation_type, is_main_frame)


class GroupDropdownMenu(QMenu):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.group_actions = {}

    def add_group(self, name):
        action = self.addAction(name)
        self.group_actions[action] = name
        return action

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            action = self.actionAt(event.position().toPoint())
            group = self.group_actions.get(action)
            if group:
                global_position = event.globalPosition().toPoint()
                self.close()
                QTimer.singleShot(
                    0,
                    lambda: self.owner._show_group_context_menu_at(group, global_position),
                )
                event.accept()
                return
        super().mousePressEvent(event)


class BrowserWindow(QMainWindow):
    def __init__(self, root: Path):
        super().__init__()
        self.root = root.resolve()
        self.profiles = ProfileManager(self.root)
        try:
            self.profile = self.profiles.default()
        except RuntimeError:
            self.profile = self.profiles.create("Default")
        self.profiles.remember(self.profile)
        self.visited_profiles = {str(self.profile.folder): self.profile}
        self.engine_profiles: dict[str, QWebEngineProfile] = {}
        self.tabs: dict[str, BrowserTab] = {}
        self.group_order: list[str] = []
        self.pinned_groups: list[str] = []
        self.last_unpinned_group = ""
        self.active_group = "Main"
        self.active_tab_id = ""
        self.active_by_group: dict[str, str] = {}
        self.next_tab_id = 0
        self._closing = False
        self._waiting_for_close = False
        self._asset_uri_cache: dict[str, str] = {}
        self._system_settings_path = self.root / "System" / "system_browser_settings.js"
        self._system_settings = (
            load_json(self._system_settings_path, {})
            if self._system_settings_path.is_file() else {}
        )
        self._language_code = selected_language(
            self.root, self.profile.settings.get("Language")
        )
        self._translations = load_translations(self.root, self._language_code)
        self._window_settings_timer = QTimer(self)
        self._window_settings_timer.setSingleShot(True)
        self._window_settings_timer.timeout.connect(self._save_window_settings)

        self.setWindowTitle("MiniBrowser")
        self.setWindowIcon(QIcon(str(self.root / "System" / "icon.ico")))
        self.resize(*self._initial_window_size())

        central = QWidget()
        self.setCentralWidget(central)
        self.main_layout = QVBoxLayout(central)
        self.main_layout.setContentsMargins(8, 6, 8, 6)
        self.main_layout.setSpacing(5)

        header = QHBoxLayout()
        self.app_icon = QLabel()
        icon_path = self.root / "System" / "icon.ico"
        if icon_path.is_file():
            self.app_icon.setPixmap(QPixmap(str(icon_path)).scaled(24, 24))
        header.addWidget(self.app_icon)
        self.header_title = QLabel("New Tab")
        self.header_title.setProperty("_minibrowser_i18n_exempt", True)
        self.header_title.setMinimumWidth(80)
        header.addWidget(self.header_title, 1)
        self.profile_button = QToolButton()
        self.profile_button.setProperty("_minibrowser_i18n_exempt", True)
        self.profile_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.profile_button.setFixedHeight(36)
        self.profile_button.clicked.connect(self._show_profile_menu)
        header.addWidget(self.profile_button)
        self.main_layout.addLayout(header)

        group_row = QHBoxLayout()
        self.group_buttons_widget = QWidget()
        self.group_buttons_layout = QHBoxLayout(self.group_buttons_widget)
        self.group_buttons_layout.setContentsMargins(0, 0, 0, 0)
        self.group_buttons_layout.setSpacing(4)
        group_row.addWidget(self.group_buttons_widget)
        self.other_groups_button = QToolButton()
        self.other_groups_button.setText("Groups ▾")
        self.other_groups_button.setToolTip("Show other groups")
        self.other_groups_button.setFixedHeight(36)
        self.other_groups_button.clicked.connect(self._show_other_groups)
        group_row.addWidget(self.other_groups_button)
        self.tab_scroll = QScrollArea()
        self.tab_scroll.setWidgetResizable(True)
        self.tab_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.tab_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tab_scroll.setFixedHeight(44)
        self.tab_scroll.setStyleSheet("QScrollBar:horizontal { height: 6px; }")
        self.tab_scroll.setMinimumWidth(120)
        self.tab_buttons_widget = QWidget()
        self.tab_buttons_layout = QHBoxLayout(self.tab_buttons_widget)
        self.tab_buttons_layout.setContentsMargins(0, 0, 0, 0)
        self.tab_buttons_layout.setSpacing(4)
        self.tab_scroll.setWidget(self.tab_buttons_widget)
        group_row.addWidget(self.tab_scroll, 1)
        self.new_tab_button = QToolButton()
        self.new_tab_button.setText("+")
        self.new_tab_button.setToolTip("New tab")
        self.new_tab_button.setFixedSize(36, 36)
        self.new_tab_button.clicked.connect(lambda: self.new_tab())
        group_row.addWidget(self.new_tab_button)
        add_group = QToolButton()
        add_group.setText("+ Group")
        add_group.setToolTip("Create a tab group")
        add_group.setFixedHeight(36)
        add_group.clicked.connect(self._create_group)
        group_row.addWidget(add_group)
        self.main_layout.addLayout(group_row)

        self.bookmark_scroll = QScrollArea()
        self.bookmark_scroll.setWidgetResizable(True)
        self.bookmark_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.bookmark_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.bookmark_scroll.setMaximumHeight(46)
        self.bookmark_widget = QWidget()
        self.bookmark_layout = QHBoxLayout(self.bookmark_widget)
        self.bookmark_layout.setContentsMargins(0, 0, 0, 0)
        self.bookmark_layout.setSpacing(4)
        self.bookmark_scroll.setWidget(self.bookmark_widget)
        self.bookmark_scroll.setVisible(False)
        self.main_layout.addWidget(self.bookmark_scroll)

        toolbar = QToolBar("Navigation")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setFixedHeight(42)
        toolbar.setStyleSheet("QToolButton { min-height: 36px; }")
        self.addToolBar(toolbar)
        self._add_action(toolbar, "◀️", self._back, tooltip="Back")
        self._add_action(toolbar, "▶️", self._forward, tooltip="Forward")
        self._add_action(toolbar, "🔄️", self._reload, "F5", "Reload")
        self._add_action(toolbar, "🕶️", lambda: self.new_tab(incognito=True), tooltip="Incognito")
        self.address = QLineEdit()
        self.address.setPlaceholderText("Search or enter an address")
        self.address.returnPressed.connect(self.navigate)
        toolbar.addWidget(self.address)
        self._add_action(toolbar, "📌", self._pin_current, tooltip="Pin")
        self._add_action(toolbar, "🏚️", self._home, tooltip="Home")
        self._add_action(toolbar, "⚙️", self._open_settings, tooltip="Settings")
        self._add_action(toolbar, "➕ Engine", self._add_search_engine, tooltip="Add search engine")

        self.page_stack = QStackedWidget()
        self.main_layout.addWidget(self.page_stack, 1)

        self._load_profile_state()
        self._apply_profile_theme()
        self._rebuild_group_buttons()
        self._rebuild_tab_buttons()
        self._restore_tabs()
        self._ensure_visible_tab()
        self._rebuild_bookmark_bar()
        self._update_active_ui()
        apply_translations(self, self.root, self._language_code)
        self._update_active_ui()
        self._storage_timer = QTimer(self)
        self._storage_timer.timeout.connect(self._export_open_local_storage)
        self._storage_timer.start(30000)

        fullscreen_action = QAction(self)
        fullscreen_action.setShortcut(QKeySequence("F11"))
        fullscreen_action.triggered.connect(self._toggle_fullscreen)
        self.addAction(fullscreen_action)

    @staticmethod
    def _add_action(toolbar, text, callback, shortcut=None, tooltip=None):
        action = QAction(text, toolbar)
        action.setToolTip(tooltip or text)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(callback)
        toolbar.addAction(action)
        return action

    def _initial_window_size(self):
        width = self._system_settings.get("WindowWidth")
        height = self._system_settings.get("WindowHeight")
        if (
            type(width) is not int or type(height) is not int
            or not 320 <= width <= 8192 or not 240 <= height <= 8192
        ):
            return 1280, 820
        return width, height

    def _save_window_settings(self):
        if self.isMaximized() or self.isMinimized() or self.isFullScreen():
            return
        self._system_settings["WindowWidth"] = self.width()
        self._system_settings["WindowHeight"] = self.height()
        try:
            save_json(self._system_settings_path, self._system_settings)
        except OSError as exc:
            print(f"MiniBrowser: could not save window size: {exc}")
            self.statusBar().showMessage(f"Could not save window size: {exc}", 8000)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.isMaximized() and not self.isMinimized() and not self.isFullScreen():
            self._window_settings_timer.start(300)

    def _load_profile_state(self):
        raw_groups = self.profile.tabs.get("Groups", {})
        self.group_order = ["Main"] + [
            str(name) for name in raw_groups
            if str(name) != "Main" and str(name).strip()
        ]
        self.pinned_groups = [
            name for name in self.profile.tabs.get("Pined", [])
            if name in self.group_order and name != "Main"
        ]
        last = self.profile.tabs.get("LastUnpinedGroup", self.profile.tabs.get("LastUnpinnedGroup", ""))
        if last in self.group_order and last not in self.pinned_groups:
            self.last_unpinned_group = last
        else:
            self.last_unpinned_group = ""
        selected = self.profile.tabs.get("SelectedGroup", "Main")
        self.active_group = selected if selected in self.group_order else "Main"
        self.next_tab_id = 0
        raw_main = self.profile.tabs.get("Main", {})
        for tab_id in raw_main if isinstance(raw_main, dict) else []:
            if str(tab_id).isdigit():
                self.next_tab_id = max(self.next_tab_id, int(tab_id) + 1)
        for name, entries in raw_groups.items():
            group_urls = self.profile.tabs.get("GroupURLs", {}).get(name, {})
            if isinstance(group_urls, dict):
                for tab_id in group_urls:
                    if str(tab_id).isdigit():
                        self.next_tab_id = max(self.next_tab_id, int(tab_id) + 1)
        self.active_tab_id = str(self.profile.tabs.get("ActiveTab", ""))

    def _engine_for_profile(self, profile: Profile):
        key = str(profile.folder)
        if key in self.engine_profiles:
            return self.engine_profiles[key]
        storage = profile.folder / "BrowserData"
        storage.mkdir(parents=True, exist_ok=True)
        engine = QWebEngineProfile(profile.folder.name, self)
        engine.setPersistentStoragePath(str(storage / "storage"))
        engine.setCachePath(str(storage / "cache"))
        engine.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies
        )
        self.engine_profiles[key] = engine
        return engine

    def _available_engines(self):
        return available_search_engines(self.root, self.profile)

    def _fallback_template(self, name: str) -> str:
        return search_template(self._available_engines(), name)

    @staticmethod
    def _valid_search_template(template) -> bool:
        return valid_search_template(template)

    def navigate(self):
        text = self.address.text().strip()
        if not text:
            return
        engine_name = str(self.profile.settings.get("SelectedSearchEngine", "Google"))
        target = resolve_address(text, self._available_engines(), engine_name)
        if target:
            self._navigate_current(target)

    def _navigate_current(self, url: str):
        target = QUrl(url)
        if not target.isValid() or (
            target.scheme().lower() in ("http", "https") and not target.host()
        ):
            QMessageBox.warning(self, "Navigation", "That address is not a valid URL.")
            return
        tab = self._current_tab()
        if tab is None:
            tab = self.new_tab()
        tab.is_new_tab = False
        tab.view.setUrl(target)

    def _current_tab(self):
        return self.tabs.get(self.active_tab_id)

    def _make_tab_id(self):
        while str(self.next_tab_id) in self.tabs:
            self.next_tab_id += 1
        result = str(self.next_tab_id)
        self.next_tab_id += 1
        return result

    def new_tab(self, url: str | None = None, group: str | None = None, incognito=False,
                tab_id: str | None = None, history=None):
        group = group if group in self.group_order else self.active_group
        tab_id = tab_id or self._make_tab_id()
        if tab_id in self.tabs:
            tab_id = self._make_tab_id()
        view = QWebEngineView()
        private_profile = create_incognito_profile(self) if incognito else None
        engine = private_profile or self._engine_for_profile(self.profile)
        tab = BrowserTab(tab_id, group, view, incognito, is_new_tab=not bool(url))
        page = BrowserPage(engine, view, lambda target, current=tab: self._handle_internal_url(current, target))
        view.setPage(page)
        self.tabs[tab_id] = tab
        self.page_stack.addWidget(view)
        view.titleChanged.connect(lambda title, current=tab: self._tab_title_changed(current, title))
        view.urlChanged.connect(lambda _url, current=tab: self._tab_url_changed(current))
        view.iconChanged.connect(
            lambda _icon, current=tab: self._rebuild_tab_buttons()
            if self.tabs.get(current.tab_id) is current else None
        )
        view.loadFinished.connect(lambda ok, current=tab: self._page_loaded(current, ok))
        self.active_group = group
        self.active_tab_id = tab_id
        self.active_by_group[group] = tab_id
        if history and not incognito and self.profile.settings.get("SaveHistory", True):
            urls, history_index = history
            if urls:
                tab.history_restore = [str(item) for item in urls if str(item).startswith(("http://", "https://", "file://"))]
                tab.history_restore_index = max(0, min(int(history_index), len(tab.history_restore) - 1))
                tab.restoring_history = bool(tab.history_restore)
                if tab.history_restore:
                    tab.history_restore_step = 0
                    view.setUrl(QUrl(tab.history_restore[0]))
                elif url:
                    view.setUrl(QUrl(url))
        elif url:
            view.setUrl(QUrl(url))
        else:
            view.setHtml(self._new_tab_html(), QUrl("minibrowser://newtab/"))
        self._rebuild_group_buttons()
        self._rebuild_tab_buttons()
        self._update_active_ui()
        return tab

    def _new_tab_html(self):
        try:
            color = normalize_color(str(self.profile.customization.get("Color", "#ff64aa")))
        except ValueError:
            color = "#ff64aa"
        dark = bool(self.profile.settings.get("DarkMode", False))
        background_color = "#24252b" if dark else "#f0f1f5"
        foreground = "#f4f4f5" if dark else "#25262a"
        background = validated_profile_asset(
            self.profile, str(self.profile.customization.get("Background", "background.png")),
            self.root, "background_default.png",
        )
        background_url = self._asset_data_uri(background)
        bg_css = f"background-image:linear-gradient(#17182055,#17182055),url('{background_url}');background-size:cover;background-position:center;" if background.is_file() else ""
        engines = self._available_engines()
        selected = str(self.profile.settings.get("SelectedSearchEngine", "Google"))
        options = "".join(
            f'<option value="{html.escape(name, quote=True)}"{" selected" if name == selected else ""}>'
            f'{html.escape(name)}</option>' for name in engines
        )
        shortcuts = self.profile.shortcuts.get("PinedToMainPage", {})
        shortcut_html = "".join(
            f'<a class="shortcut" href="{html.escape(url, quote=True)}">{html.escape(name)}</a>'
            for name, url in shortcuts.items() if valid_web_url(url)
        )
        search_placeholder = html.escape(self._text("Search or enter an address"), quote=True)
        search_text = html.escape(self._text("Search"), quote=True)
        show_time = self.profile.customization.get("ShowTime", True) is not False
        show_date = self.profile.customization.get("ShowDate", True) is not False
        show_search = self.profile.customization.get("ShowSearchInput", True) is not False
        show_pinned_sites = self.profile.customization.get("ShowPinnedSites", True) is not False
        clock_html = '<div id="clock"></div>' if show_time else ""
        date_html = '<div id="date"></div>' if show_date else ""
        search_form_html = (
            f'<form onsubmit="event.preventDefault();search();"><input id="query" autofocus '
            f'placeholder="{search_placeholder}"><select id="engine">{options}</select>'
            f'<button type="submit">{search_text}</button></form>'
            if show_search else ""
        )
        shortcuts_html = (
            f'<div class="shortcuts">{shortcut_html}</div>'
            if show_pinned_sites and shortcut_html else ""
        )
        font_path = validated_profile_asset(
            self.profile, str(self.profile.customization.get("Font", "font.ttf")), self.root, "font_default.ttf"
        )
        font_css = ""
        if font_path.is_file():
            font_uri = self._asset_data_uri(font_path)
            if font_uri:
                font_css = f"@font-face{{font-family:MiniBrowserProfile;src:url('{font_uri}');}}body{{font-family:MiniBrowserProfile,sans-serif;}}"
        hour12 = "true" if self.profile.settings.get("TimeFormat", "24h") == "12h" else "false"
        new_tab_text = html.escape(self._text("New Tab"), quote=True)
        return f"""<!doctype html><html><head><meta charset="utf-8"><title>{new_tab_text}</title>
<style>
*{{box-sizing:border-box;-webkit-user-select:none;user-select:none}}body{{margin:0;color:{foreground};background:{background_color};{bg_css}min-height:100vh;display:flex;align-items:center;justify-content:center;font:16px sans-serif}}
{font_css}main{{width:min(920px,92vw);text-align:center;padding:35px 20px}}#clock{{font-size:clamp(54px,8vw,92px);font-weight:300;letter-spacing:2px}}#date{{font-size:20px;margin:6px 0 70px}}
form{{display:flex;gap:8px;align-items:center;margin:auto;background:#fff;border-radius:20px;padding:8px;max-width:740px;box-shadow:0 12px 40px #0002}}
input{{flex:1;min-width:80px;border:0;outline:0;font-size:19px;padding:12px 15px;border-radius:14px;color:#24252b;-webkit-user-select:text;user-select:text}}select,button{{border:0;border-radius:12px;padding:12px;font-size:15px;cursor:pointer}}select{{-webkit-user-select:text;user-select:text}}button{{background:{color};color:white}}
.shortcuts{{display:flex;justify-content:center;flex-wrap:wrap;gap:10px;margin-top:30px}}.shortcut{{width:108px;min-height:78px;border-radius:14px;background:{color};color:#fff;text-decoration:none;display:flex;align-items:center;justify-content:center;padding:10px;overflow-wrap:anywhere;box-shadow:0 6px 20px #0002}}
#weather{{min-height:20px;font-size:15px}}
</style></head><body><main>{clock_html}{date_html}<div id="weather"></div>
{search_form_html}{shortcuts_html}
<script>
function tick(){{const d=new Date();const clock=document.getElementById('clock');if(clock)clock.textContent=d.toLocaleTimeString([],{{hour:'2-digit',minute:'2-digit',hour12:{hour12}}});const date=document.getElementById('date');if(date)date.textContent=d.toLocaleDateString([],{{weekday:'long',year:'numeric',month:'long',day:'numeric'}})}}
function search(){{const q=document.getElementById('query').value.trim();if(q)location.href='minibrowser-search:'+encodeURIComponent(q)+'#'+encodeURIComponent(document.getElementById('engine').value)}}
const engine=document.getElementById('engine');if(engine)engine.addEventListener('change',()=>location.href='minibrowser-engine:'+encodeURIComponent(engine.value));
tick();setInterval(tick,1000);document.getElementById('weather').textContent='';
</script></main></body></html>"""

    def _asset_data_uri(self, path: Path) -> str:
        try:
            stat = path.stat()
            key = f"{path}:{stat.st_mtime_ns}:{stat.st_size}"
            if key not in self._asset_uri_cache:
                mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
                if path.suffix.lower() == ".ttf":
                    mime_type = "font/ttf"
                elif path.suffix.lower() == ".otf":
                    mime_type = "font/otf"
                encoded = base64.b64encode(path.read_bytes()).decode("ascii")
                self._asset_uri_cache[key] = f"data:{mime_type};base64,{encoded}"
            return self._asset_uri_cache[key]
        except OSError as exc:
            self.statusBar().showMessage(f"Could not load customization asset: {exc}", 8000)
            return ""

    def _text(self, source: str) -> str:
        return self._translations.get(source, source)

    def _set_language(self, code: str):
        self._language_code = code
        self._translations = load_translations(self.root, code)
        apply_translations(self, self.root, code)
        self._rebuild_group_buttons()
        self._rebuild_tab_buttons()
        self._update_active_ui()
        self._refresh_new_tabs()

    def _handle_internal_url(self, tab, url):
        if self.tabs.get(tab.tab_id) is not tab:
            return
        if url.scheme() == "minibrowser-search":
            raw = url.toString().partition(":")[2]
            query, _, engine = raw.partition("#")
            text = unquote(query)
            engine_name = unquote(engine) if engine else str(self.profile.settings.get("SelectedSearchEngine", "Google"))
            engines = self._available_engines()
            if not self._valid_search_template(engines.get(engine_name)):
                engine_name = "Google"
            tab.is_new_tab = False
            tab.view.setUrl(QUrl(search_url(text, engines, engine_name)))
        elif url.scheme() == "minibrowser-engine":
            name = unquote(url.toString().partition(":")[2])
            if name in self._available_engines() and not tab.incognito:
                self.profile.settings["SelectedSearchEngine"] = name
                try:
                    self.profile.write_settings()
                except OSError as exc:
                    self.statusBar().showMessage(f"Could not save search engine: {exc}", 8000)
    def _page_loaded(self, tab: BrowserTab, success: bool):
        if self.tabs.get(tab.tab_id) is not tab:
            return
        if tab.restoring_history:
            if tab.history_restore_step + 1 < len(tab.history_restore):
                tab.history_restore_step += 1
                tab.view.setUrl(QUrl(tab.history_restore[tab.history_restore_step]))
                return
            count = len(tab.history_restore) - 1 - tab.history_restore_index
            self._restore_history_back(tab, count)
            return
        tab.is_new_tab = tab.view.url().scheme() == "minibrowser"
        if success and not tab.incognito and not tab.is_new_tab:
            self._import_local_storage(tab)
            QTimer.singleShot(1000, lambda current=tab: self._export_local_storage(current))
        self._tab_url_changed(tab)

    def _restore_history_back(self, tab: BrowserTab, remaining: int):
        if self.tabs.get(tab.tab_id) is not tab:
            return
        if remaining > 0:
            tab.view.back()
            QTimer.singleShot(120, lambda: self._restore_history_back(tab, remaining - 1))
        else:
            tab.restoring_history = False
            tab.history_restore.clear()
            self._capture_history(tab)
            self._tab_url_changed(tab)

    def _tab_title_changed(self, tab: BrowserTab, title: str):
        if self.tabs.get(tab.tab_id) is not tab:
            return
        self._rebuild_tab_buttons()
        if tab.tab_id == self.active_tab_id:
            self._update_active_ui()

    def _tab_url_changed(self, tab: BrowserTab):
        if self.tabs.get(tab.tab_id) is not tab or tab.tab_id != self.active_tab_id:
            return
        self.address.setText("" if tab.is_new_tab else tab.view.url().toString())
        self.new_tab_button.setEnabled(not tab.is_new_tab)
        self.new_tab_button.setToolTip(
            self._text("Already on a New Tab") if tab.is_new_tab else self._text("New tab")
        )
        self._update_active_ui()

    def _update_active_ui(self):
        tab = self._current_tab()
        if tab is None:
            self.header_title.setText(self._text("New Tab"))
            self.address.clear()
            self.new_tab_button.setEnabled(True)
            self.new_tab_button.setToolTip(self._text("New tab"))
            return
        title = (
            self._text("New Tab") if tab.is_new_tab
            else (tab.view.title() or tab.view.url().host() or self._text("Loading…"))
        )
        if tab.incognito:
            title = f"Incognito — {title}"
        self.header_title.setText(title)
        self.setWindowTitle("MiniBrowser")
        self.profile_button.setText(f"{self.profile.name} ▾")
        self.address.setText("" if tab.is_new_tab else tab.view.url().toString())
        self.new_tab_button.setEnabled(not tab.is_new_tab)
        self.new_tab_button.setToolTip(
            self._text("Already on a New Tab") if tab.is_new_tab else self._text("New tab")
        )
        self.page_stack.setCurrentWidget(tab.view)
        self._rebuild_tab_buttons()

    def _rebuild_group_buttons(self):
        self._clear_layout(self.group_buttons_layout)
        visible = self._visible_group_names()
        for name in visible:
            button = QToolButton()
            button.setProperty("_minibrowser_i18n_exempt", True)
            label = "🏚️" if name == "Main" else name
            if name in self.pinned_groups:
                label = f"📌 {label}"
            button.setText(label)
            button.setCheckable(True)
            button.setChecked(name == self.active_group)
            button.setToolTip(self._text("Home/Main") if name == "Main" else name)
            button.setFixedHeight(36)
            if name != "Main":
                button.setMaximumWidth(180)
            try:
                accent = normalize_color(str(self.profile.customization.get("Color", "#ff64aa")))
            except ValueError:
                accent = "#ff64aa"
            button.setStyleSheet(
                f"QToolButton{{padding:5px 9px;border-radius:5px;}}"
                f"QToolButton:checked{{font-weight:bold;border-bottom:2px solid {accent};}}"
            )
            button.clicked.connect(lambda _checked=False, group=name: self._select_group(group))
            button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            button.customContextMenuRequested.connect(
                lambda position, group=name, source=button: self._show_group_context_menu(group, source, position)
            )
            self.group_buttons_layout.addWidget(button)
        self.group_buttons_widget.updateGeometry()
        self.other_groups_button.setVisible(any(
            name not in visible and name not in self.pinned_groups
            for name in self.group_order if name != "Main"
        ))

    def _visible_group_names(self):
        visible = ["Main"]
        for name in (self.active_group, self.last_unpinned_group):
            if name in self.group_order and name != "Main" and name not in visible:
                visible.append(name)
        visible.extend(
            name for name in self.pinned_groups
            if name in self.group_order and name != "Main" and name not in visible
        )
        return visible

    def _show_other_groups(self):
        visible = self._visible_group_names()
        menu = GroupDropdownMenu(self)
        for name in self.group_order:
            if name != "Main" and name not in visible:
                action = menu.add_group(name)
                action.setProperty("_minibrowser_i18n_exempt", True)
                action.triggered.connect(
                    lambda _checked=False, group=name: self._select_group(group)
                )
        if menu.actions():
            apply_translations(menu, self.root, self._language_code)
            menu.exec(
                self.other_groups_button.mapToGlobal(
                    self.other_groups_button.rect().bottomLeft()
                )
            )

    def _rebuild_tab_buttons(self):
        self._clear_layout(self.tab_buttons_layout)
        visible = [tab for tab in self.tabs.values() if tab.group == self.active_group]
        for tab in visible:
            chip = QWidget()
            chip.setObjectName("tabChip")
            chip.setFixedHeight(36)
            chip.setStyleSheet(
                "QWidget#tabChip { border: 1px solid palette(mid); border-radius: 6px; }"
            )
            row = QHBoxLayout(chip)
            row.setContentsMargins(2, 0, 2, 0)
            row.setSpacing(0)
            select = QToolButton()
            select.setProperty("_minibrowser_i18n_exempt", True)
            title = (
                self._text("New Tab") if tab.is_new_tab
                else (tab.view.title() or tab.view.url().host() or self._text("Loading…"))
            )
            if tab.incognito:
                title = "◉ " + title
            select.setText(title[:24])
            select.setToolTip(title)
            select.setIcon(tab.view.icon())
            select.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            select.setCheckable(True)
            select.setChecked(tab.tab_id == self.active_tab_id)
            select.setStyleSheet("QToolButton { border: none; background: transparent; padding: 3px 6px; }")
            select.clicked.connect(lambda _checked=False, current=tab.tab_id: self._activate_tab(current))
            row.addWidget(select)
            close = QToolButton()
            close.setProperty("_minibrowser_i18n_exempt", True)
            close.setText("×")
            close.setToolTip(self._text("Close tab"))
            close.setFixedSize(24, 30)
            close.setStyleSheet(
                "QToolButton { border: none; background: transparent; font-size: 16px; }"
                "QToolButton:hover { background: palette(mid); border-radius: 4px; }"
            )
            close.clicked.connect(lambda _checked=False, current=tab.tab_id: self._close_tab(current))
            row.addWidget(close)
            self.tab_buttons_layout.addWidget(chip)
        self.tab_buttons_layout.addStretch(1)

    @staticmethod
    def _clear_layout(layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.deleteLater()
            elif item.layout():
                BrowserWindow._clear_layout(item.layout())

    def _select_group(self, group):
        if group not in self.group_order:
            return
        self.active_group = group
        if group != "Main" and group not in self.pinned_groups:
            self.last_unpinned_group = group
        target = self.active_by_group.get(group)
        if target not in self.tabs or self.tabs[target].group != group:
            target = next((tab.tab_id for tab in self.tabs.values() if tab.group == group), "")
        self.active_tab_id = target
        if target:
            self.page_stack.setCurrentWidget(self.tabs[target].view)
        else:
            self.page_stack.setCurrentIndex(-1)
        self._rebuild_group_buttons()
        self._rebuild_tab_buttons()
        self._update_active_ui()

    def _activate_tab(self, tab_id):
        tab = self.tabs.get(tab_id)
        if not tab:
            return
        self.active_group = tab.group
        self.active_tab_id = tab_id
        self.active_by_group[tab.group] = tab_id
        self.page_stack.setCurrentWidget(tab.view)
        self._rebuild_group_buttons()
        self._rebuild_tab_buttons()
        self._update_active_ui()

    def _show_group_context_menu(self, group, source, position):
        self._show_group_context_menu_at(group, source.mapToGlobal(position))

    def _show_group_context_menu_at(self, group, global_position):
        menu = QMenu(self)
        if group != "Main":
            pin_label = "Unpin group" if group in self.pinned_groups else "Pin group"
            pin_action = menu.addAction(f"📌 {self._text(pin_label)}")
            pin_action.triggered.connect(lambda: self._toggle_group_pin(group))
            rename = menu.addAction("Rename group")
            rename.triggered.connect(lambda: self._rename_group(group))
            menu.addSeparator()
            delete = menu.addAction(
                f"🗑️ {self._text('Delete group and move its tabs to Main')}"
            )
            delete.triggered.connect(lambda: self._delete_group(group))
        apply_translations(menu, self.root, self._language_code)
        menu.exec(global_position)

    def _toggle_group_pin(self, group):
        if group in self.pinned_groups:
            self.pinned_groups.remove(group)
            if self.last_unpinned_group != group:
                self.last_unpinned_group = group
        else:
            self.pinned_groups.append(group)
        self._rebuild_group_buttons()

    def _create_group(self):
        name, ok = QInputDialog.getText(self, "New Group", "Group name:")
        name = name.strip()
        if not ok:
            return
        if not name or name == "Main" or name in self.group_order:
            QMessageBox.warning(self, "New Group", "Enter a unique group name other than Main.")
            return
        self.group_order.append(name)
        self._select_group(name)

    def _rename_group(self, old):
        name, ok = QInputDialog.getText(self, "Rename Group", "New group name:", text=old)
        name = name.strip()
        if not ok:
            return
        if not name or name == "Main" or (name != old and name in self.group_order):
            QMessageBox.warning(self, "Rename Group", "Enter a unique group name other than Main.")
            return
        index = self.group_order.index(old)
        self.group_order[index] = name
        self.pinned_groups = [name if item == old else item for item in self.pinned_groups]
        if self.last_unpinned_group == old:
            self.last_unpinned_group = name
        for tab in self.tabs.values():
            if tab.group == old:
                tab.group = name
        if self.active_group == old:
            self.active_group = name
        if old in self.active_by_group:
            self.active_by_group[name] = self.active_by_group.pop(old)
        self._rebuild_group_buttons()
        self._rebuild_tab_buttons()

    def _delete_group(self, group):
        for tab in self.tabs.values():
            if tab.group == group:
                tab.group = "Main"
        self.group_order.remove(group)
        if group in self.pinned_groups:
            self.pinned_groups.remove(group)
        if self.last_unpinned_group == group:
            self.last_unpinned_group = ""
        self.active_by_group.pop(group, None)
        if self.active_group == group:
            self.active_group = "Main"
        if self.active_tab_id in self.tabs and self.tabs[self.active_tab_id].group == "Main":
            self.active_by_group["Main"] = self.active_tab_id
        self._select_group(self.active_group)

    def _add_profile(self):
        dialog = AddProfileDialog(self.profiles, self.root, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.profile:
            self._switch_profile(dialog.profile.folder)

    def _show_profile_menu(self):
        menu = QMenu(self)
        current_folder = self.profile.folder
        for profile in self.profiles.all():
            row = QWidget(menu)
            row.setProperty("_minibrowser_i18n_exempt", True)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(2, 1, 2, 1)
            row_layout.setSpacing(2)
            select = QToolButton(row)
            select.setProperty("_minibrowser_i18n_exempt", True)
            select.setIcon(self._profile_icon(profile))
            select.setText(profile.name)
            select.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            select.setCheckable(True)
            select.setChecked(profile.folder == current_folder)
            select.setAutoRaise(True)
            select.clicked.connect(
                lambda _checked=False, folder=profile.folder:
                    self._run_profile_menu_action(menu, self._switch_profile, folder)
            )
            row_layout.addWidget(select, 1)
            edit = QToolButton(row)
            edit.setProperty("_minibrowser_i18n_exempt", True)
            edit.setText("✏️")
            edit.setToolTip(f"Edit {profile.name}")
            edit.setAutoRaise(True)
            edit.clicked.connect(
                lambda _checked=False, folder=profile.folder:
                    self._run_profile_menu_action(menu, self._edit_profile, folder)
            )
            row_layout.addWidget(edit)
            remove = QToolButton(row)
            remove.setProperty("_minibrowser_i18n_exempt", True)
            remove.setText("🗑️")
            remove.setToolTip(f"Remove {profile.name}")
            remove.setAutoRaise(True)
            remove.clicked.connect(
                lambda _checked=False, folder=profile.folder:
                    self._run_profile_menu_action(menu, self._remove_profile, folder)
            )
            row_layout.addWidget(remove)
            profile_action = QWidgetAction(menu)
            profile_action.setProperty("_minibrowser_i18n_exempt", True)
            profile_action.setDefaultWidget(row)
            menu.addAction(profile_action)
        menu.addSeparator()
        menu.addAction("+ Add Profile…", self._add_profile)
        apply_translations(menu, self.root, self._language_code)
        menu.exec(self.profile_button.mapToGlobal(self.profile_button.rect().bottomLeft()))

    @staticmethod
    def _run_profile_menu_action(menu, callback, folder):
        menu.close()
        callback(folder)

    def _profile_icon(self, profile):
        image = profile.folder / "picture.png"
        if not image.is_file():
            image = self.root / "System" / "picture_default.png"
        pixmap = QPixmap(str(image))
        if pixmap.isNull() and image != self.root / "System" / "picture_default.png":
            pixmap = QPixmap(str(self.root / "System" / "picture_default.png"))
        if pixmap.isNull():
            return QIcon()
        side = min(pixmap.width(), pixmap.height())
        square = pixmap.copy(
            (pixmap.width() - side) // 2, (pixmap.height() - side) // 2, side, side
        )
        return QIcon(square.scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                   Qt.TransformationMode.SmoothTransformation))

    def _edit_profile(self, folder):
        profile = next((item for item in self.profiles.all() if item.folder == Path(folder)), None)
        if not profile:
            return
        from edit_profile import EditProfileDialog

        if EditProfileDialog(profile, self.root, self).exec() == QDialog.DialogCode.Accepted:
            if profile.folder == self.profile.folder:
                self.profile.name = profile.name
                self.profile.info = profile.info
            self.profile_button.setText(f"{self.profile.name} ▾")
            self.profile_button.setIcon(self._profile_icon(self.profile))

    def _remove_profile(self, folder):
        profile = next((item for item in self.profiles.all() if item.folder == Path(folder)), None)
        if profile is None:
            QMessageBox.warning(self, "Remove Profile", "The selected profile no longer exists.")
            return
        profiles = self.profiles.all()
        if len(profiles) <= 1:
            QMessageBox.warning(self, "Remove Profile", "MiniBrowser must keep at least one profile.")
            return
        result = QMessageBox.question(
            self,
            "Remove Profile",
            f"Permanently remove “{profile.name}” and all data in its profile folder?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if result != QMessageBox.StandardButton.Yes:
            return
        if profile.folder == self.profile.folder:
            fallback = next(item for item in profiles if item.folder != profile.folder)
            try:
                self._switch_profile(fallback.folder)
            except (OSError, RuntimeError) as exc:
                QMessageBox.critical(self, "Remove Profile", f"Could not switch profiles safely: {exc}")
                return
        key = str(profile.folder)
        engine = self.engine_profiles.pop(key, None)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()
        if engine:
            engine.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            QCoreApplication.processEvents()
        try:
            self.profiles.delete(profile)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(
                self, "Remove Profile",
                f"Could not remove the profile folder. Close MiniBrowser and try again.\n{exc}",
            )
            return
        self.visited_profiles.pop(key, None)
        self.statusBar().showMessage(f"Removed profile “{profile.name}”.", 5000)

    def _switch_profile(self, folder):
        folder = Path(folder).resolve()
        if folder == self.profile.folder:
            return
        selected = next((item for item in self.profiles.all() if item.folder == folder), None)
        if selected is None:
            QMessageBox.warning(self, "Profiles", "The selected profile folder is no longer available.")
            return
        self.save_state()
        self._unload_tabs()
        self.profile = selected
        self.visited_profiles[str(selected.folder)] = selected
        self.profiles.remember(selected)
        self._load_profile_state()
        self._apply_profile_theme()
        self._restore_tabs()
        self._ensure_visible_tab()
        self._rebuild_group_buttons()
        self._rebuild_tab_buttons()
        self._rebuild_bookmark_bar()
        self._update_active_ui()

    def _unload_tabs(self):
        for tab in list(self.tabs.values()):
            self.page_stack.removeWidget(tab.view)
            tab.view.close()
            tab.view.deleteLater()
            if tab.incognito:
                tab.view.page().profile().deleteLater()
        self.tabs.clear()
        self.active_by_group.clear()
        self.active_tab_id = ""

    def _restore_tabs(self):
        data = self.profile.tabs
        main_data = data.get("Main", {})
        groups_data = data.get("Groups", {})
        group_urls = data.get("GroupURLs", {})
        if not isinstance(main_data, dict):
            main_data = {}
        if not isinstance(groups_data, dict):
            groups_data = {}
        if not isinstance(group_urls, dict):
            group_urls = {}
        self.group_order = ["Main"] + [
            str(name) for name in groups_data
            if str(name) != "Main" and str(name).strip()
        ]
        for name in self.group_order[1:]:
            if name not in self.profile.tabs.get("Groups", {}):
                self.profile.tabs.setdefault("Groups", {})[name] = []
        memberships = {}
        for name, ids in groups_data.items():
            if name not in self.group_order or not isinstance(ids, list):
                continue
            for tab_id in ids:
                memberships.setdefault(str(tab_id), str(name))
        pending = []
        for tab_id, url in main_data.items():
            tab_id = str(tab_id)
            group = memberships.get(tab_id, "Main")
            target_url = url
            if group != "Main":
                target_url = group_urls.get(group, {}).get(tab_id, url)
            pending.append((tab_id, group, self._restorable_url(target_url)))
        restored_ids = {tab_id for tab_id, _group, _url in pending}
        for group, urls in group_urls.items():
            if group not in self.group_order or not isinstance(urls, dict):
                continue
            for tab_id, url in urls.items():
                tab_id = str(tab_id)
                if tab_id not in restored_ids:
                    pending.append((tab_id, group, self._restorable_url(url)))
                    restored_ids.add(tab_id)
        self.pinned_groups = [
            name for name in data.get("Pined", [])
            if name in self.group_order and name != "Main"
        ]
        last = data.get("LastUnpinedGroup", data.get("LastUnpinnedGroup", ""))
        self.last_unpinned_group = last if last in self.group_order and last not in self.pinned_groups else ""
        selected_group = data.get("SelectedGroup", "Main")
        if selected_group not in self.group_order:
            selected_group = "Main"
        self.active_group = selected_group
        history_data = self.profile.history if self.profile.settings.get("SaveHistory", True) else {}
        for tab_id, group, url in pending:
            entry = history_data.get(tab_id)
            history = None
            if isinstance(entry, dict):
                urls = entry.get("URLs", [])
                if isinstance(urls, list) and urls:
                    try:
                        index = int(entry.get("Index", len(urls) - 1))
                    except (TypeError, ValueError):
                        index = len(urls) - 1
                    history = (urls, index)
            elif isinstance(entry, list) and entry:
                history = (entry, len(entry) - 1)
            tab = self.new_tab(url or None, group=group, tab_id=tab_id, history=history)
            self.next_tab_id = max(self.next_tab_id, int(tab_id) + 1) if tab_id.isdigit() else self.next_tab_id
        self.active_group = selected_group
        saved_active = str(data.get("ActiveTab", ""))
        if saved_active in self.tabs:
            self._activate_tab(saved_active)
        else:
            remembered = self.active_by_group.get(self.active_group)
            if remembered in self.tabs:
                self._activate_tab(remembered)
        if self.profile.settings.get("OpenNewTabAfterOpenBrowser", True) and self.tabs:
            new_tab = next((tab for tab in self.tabs.values() if tab.is_new_tab and not tab.incognito), None)
            if new_tab:
                self._activate_tab(new_tab.tab_id)
            else:
                self.new_tab()
        if not self.tabs:
            self.new_tab()
        if not any(tab.group == self.active_group for tab in self.tabs.values()):
            self.active_group = "Main"

    def _ensure_visible_tab(self):
        if self.active_tab_id not in self.tabs:
            tab = next((item for item in self.tabs.values() if item.group == self.active_group), None)
            if tab is None and self.tabs:
                tab = next(iter(self.tabs.values()))
            if tab:
                self._activate_tab(tab.tab_id)
            else:
                self.new_tab()
        elif self.active_tab_id in self.tabs:
            self.page_stack.setCurrentWidget(self.tabs[self.active_tab_id].view)

    def _restorable_url(self, value) -> str:
        if not isinstance(value, str) or not value:
            return ""
        target = QUrl(value)
        scheme = target.scheme().lower()
        if target.isValid() and (
            scheme == "file" or (scheme in ("http", "https") and bool(target.host()))
        ):
            return value
        print(f"MiniBrowser: ignoring invalid saved tab URL: {value!r}")
        return ""

    def save_state(self):
        main = {}
        groups = {name: [] for name in self.group_order if name != "Main"}
        group_urls = {name: {} for name in groups}
        for tab in self.tabs.values():
            if tab.incognito:
                continue
            url = "" if tab.is_new_tab else tab.view.url().toString()
            if tab.group == "Main":
                main[tab.tab_id] = url
            else:
                groups.setdefault(tab.group, []).append(tab.tab_id)
                group_urls.setdefault(tab.group, {})[tab.tab_id] = url
        data = {
            "Main": main,
            "Groups": groups,
            "Pined": [name for name in self.pinned_groups if name in groups],
            "ActiveTab": self.active_tab_id if self.active_tab_id in main or any(
                self.active_tab_id in ids for ids in groups.values()
            ) else next(iter(main), next((tab_id for entries in groups.values() for tab_id in entries), "")),
            "SelectedGroup": self.active_group if self.active_group in self.group_order else "Main",
            "LastUnpinedGroup": self.last_unpinned_group,
            "GroupURLs": group_urls,
        }
        save_json(self.profile.folder / "tabs.json", data)
        self.profile.tabs = data
        self._save_history()

    def _capture_history(self, tab):
        if tab.incognito or tab.is_new_tab:
            return
        try:
            history = tab.view.page().history()
            current_index = history.currentItemIndex()
            urls = []
            saved_index = -1
            for position, item in enumerate(history.items()):
                url = item.url().toString()
                if url.startswith(("http://", "https://", "file://")):
                    urls.append(url)
                    if position <= current_index:
                        saved_index = len(urls) - 1
            if urls:
                self.profile.history[tab.tab_id] = {
                    "URLs": urls,
                    "Index": max(0, saved_index),
                }
        except RuntimeError:
            return

    def _save_history(self):
        if self.profile.settings.get("SaveHistory", True):
            current_ids = {tab.tab_id for tab in self.tabs.values() if not tab.incognito}
            self.profile.history = {
                tab_id: entry for tab_id, entry in self.profile.history.items()
                if tab_id in current_ids
            }
            for tab in self.tabs.values():
                if tab.is_new_tab:
                    self.profile.history.pop(tab.tab_id, None)
                else:
                    self._capture_history(tab)
            try:
                save_json(self.profile.folder / "history.json", self.profile.history)
            except OSError as exc:
                self.statusBar().showMessage(f"Could not save history: {exc}", 8000)
        else:
            self.profile.history.clear()
            try:
                save_json(self.profile.folder / "history.json", {})
            except OSError as exc:
                self.statusBar().showMessage(f"Could not clear history: {exc}", 8000)

    def _close_tab(self, tab_id):
        tab = self.tabs.pop(tab_id, None)
        if not tab:
            return
        self.profile.history.pop(tab_id, None)
        if self.profile.settings.get("SaveHistory", True):
            try:
                save_json(self.profile.folder / "history.json", self.profile.history)
            except OSError as exc:
                self.statusBar().showMessage(f"Could not update history: {exc}", 8000)
        else:
            try:
                save_json(self.profile.folder / "history.json", {})
            except OSError as exc:
                self.statusBar().showMessage(f"Could not clear history: {exc}", 8000)
        self.page_stack.removeWidget(tab.view)
        profile = tab.view.page().profile() if tab.incognito else None
        tab.view.close()
        tab.view.deleteLater()
        if profile:
            profile.deleteLater()
        if self.active_by_group.get(tab.group) == tab_id:
            self.active_by_group.pop(tab.group, None)
        if self.active_tab_id == tab_id:
            self.active_tab_id = ""
            replacement = next((item for item in self.tabs.values() if item.group == self.active_group), None)
            if replacement is None and self.tabs:
                replacement = next(iter(self.tabs.values()))
            if replacement:
                self._activate_tab(replacement.tab_id)
            else:
                self.new_tab(group=self.active_group)
        else:
            self._rebuild_tab_buttons()

    def _back(self):
        tab = self._current_tab()
        if tab:
            tab.view.back()

    def _forward(self):
        tab = self._current_tab()
        if tab:
            tab.view.forward()

    def _reload(self):
        tab = self._current_tab()
        if tab:
            tab.view.reload()

    def _home(self):
        tab = self._current_tab()
        if tab is None:
            self.new_tab()
            return
        tab.is_new_tab = True
        tab.view.page().history().clear()
        tab.view.setHtml(self._new_tab_html(), QUrl("minibrowser://newtab/"))
        self._save_history()
        self._update_active_ui()

    def _pin_current(self):
        from pin_shortcut import PinShortcutDialog

        tab = self._current_tab()
        if tab is None:
            return
        url = "" if tab.is_new_tab or tab.incognito else tab.view.url().toString()
        title = "New shortcut" if tab.is_new_tab else (tab.view.title() or url)
        if PinShortcutDialog(self.profile, self.root, url, title, self).exec() == QDialog.DialogCode.Accepted:
            self.statusBar().showMessage("Shortcut saved.", 3000)
            self._refresh_new_tabs()

    def _open_settings(self):
        from settings import SettingsDialog

        if SettingsDialog(self.profile, self.root, self).exec() == QDialog.DialogCode.Accepted:
            self._apply_profile_theme()
            self._refresh_new_tabs()

    def _add_search_engine(self):
        from add_engaine import AddSearchEngineDialog

        if AddSearchEngineDialog(self.profile, self.root, self).exec() == QDialog.DialogCode.Accepted:
            self._refresh_new_tabs()

    def _apply_profile_theme(self):
        self._language_code = selected_language(
            self.root, self.profile.settings.get("Language")
        )
        self._translations = load_translations(self.root, self._language_code)
        apply_profile_appearance(self, self.profile, self.root)
        self.profile_button.setText(f"{self.profile.name} ▾")
        self.profile_button.setIcon(self._profile_icon(self.profile))

    def apply_customization(self):
        self._apply_profile_theme()
        self._rebuild_group_buttons()
        self._refresh_new_tabs()

    def _refresh_new_tabs(self):
        for tab in self.tabs.values():
            if tab.is_new_tab:
                tab.view.setHtml(self._new_tab_html(), QUrl("minibrowser://newtab/"))
        self._rebuild_bookmark_bar()

    def _rebuild_bookmark_bar(self):
        self._clear_layout(self.bookmark_layout)
        bookmarks = self.profile.shortcuts.get("BookMarks", {})
        if not isinstance(bookmarks, dict):
            bookmarks = {}
        shown = False
        for name, url in bookmarks.items():
            if not isinstance(name, str) or not valid_web_url(url):
                continue
            button = QToolButton()
            button.setProperty("_minibrowser_i18n_exempt", True)
            button.setText(name)
            button.setToolTip(f"{name}\n{url}")
            button.setAutoRaise(True)
            button.setMaximumWidth(180)
            button.clicked.connect(
                lambda _checked=False, target=url: self._navigate_current(target)
            )
            self.bookmark_layout.addWidget(button)
            shown = True
        self.bookmark_layout.addStretch(1)
        self.bookmark_scroll.setVisible(shown)

    def _import_local_storage(self, tab):
        domain = tab.view.url().host().lower()
        if not domain or domain in tab.imported_domains:
            return
        tab.imported_domains.add(domain)
        relative = self.profile.info.get("LocalStorages", {}).get(domain)
        if not relative:
            return
        try:
            path = self.profile.safe_path(relative)
            values = load_json(path, {})
            if not isinstance(values, dict):
                return
            encoded = json.dumps(values, ensure_ascii=False)
            script = (
                "for (const [k,v] of Object.entries(" + encoded + ")) "
                "localStorage.setItem(k, String(v));"
            )
            tab.view.page().runJavaScript(script)
        except (OSError, ValueError) as exc:
            self.statusBar().showMessage(f"Could not import site storage: {exc}", 8000)

    @staticmethod
    def _valid_storage_domain(domain):
        return bool(re.fullmatch(r"[a-z0-9.-]{1,253}", domain)) and ".." not in domain

    def _export_local_storage(self, tab, done=None):
        def complete_callback():
            if done:
                done()

        if (
            tab.incognito
            or self.tabs.get(tab.tab_id) is not tab
            or not self.profile.settings.get("SaveLocalStorage", True)
        ):
            complete_callback()
            return
        domain = tab.view.url().host().lower()
        if not self._valid_storage_domain(domain):
            complete_callback()
            return
        profile = self.profile
        script = "JSON.stringify(Object.fromEntries(Array.from({length:localStorage.length},(_,i)=>localStorage.key(i)).filter(k=>k!==null).map(k=>[k,localStorage.getItem(k)])))"

        def on_result(result):
            try:
                if result and str(profile.folder) in self.visited_profiles:
                    values = json.loads(result)
                    if isinstance(values, dict):
                        relative = f"LocalStorages/{domain}.json"
                        save_json(profile.safe_path(relative), values)
                        profile.info.setdefault("LocalStorages", {})[domain] = relative
                        save_json(profile.folder / "profile_info.json", profile.info)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                self.statusBar().showMessage(f"Could not export site storage: {exc}", 8000)
            finally:
                complete_callback()

        try:
            tab.view.page().runJavaScript(script, on_result)
        except RuntimeError as exc:
            self.statusBar().showMessage(f"Could not export site storage: {exc}", 8000)
            complete_callback()

    def _export_open_local_storage(self):
        for tab in list(self.tabs.values()):
            if not tab.incognito and not tab.is_new_tab:
                self._export_local_storage(tab)

    def _cleanup_unsaved_storage(self, profile):
        for collection_name in ("LocalStorages", "NotSaveLocalStorages"):
            entries = profile.info.get(collection_name, {})
            if not isinstance(entries, dict):
                continue
            for domain, relative in list(entries.items()):
                try:
                    path = profile.safe_path(str(relative))
                    if path.parent == (profile.folder / "LocalStorages").resolve() and path.is_file():
                        path.unlink()
                    entries.pop(domain, None)
                except (OSError, ValueError) as exc:
                    print(f"MiniBrowser: could not remove temporary site storage: {exc}")
                    self.statusBar().showMessage(f"Could not remove temporary site storage: {exc}", 8000)
        try:
            save_json(profile.folder / "profile_info.json", profile.info)
        except OSError as exc:
            print(f"MiniBrowser: could not update profile storage references: {exc}")
            self.statusBar().showMessage(f"Could not update profile storage references: {exc}", 8000)
        local_storage_dir = profile.folder / "LocalStorages"
        if local_storage_dir.is_dir() and not local_storage_dir.is_symlink():
            for path in local_storage_dir.iterdir():
                if path.is_file() or path.is_symlink():
                    try:
                        path.unlink()
                    except OSError as exc:
                        print(f"MiniBrowser: could not remove site storage file {path}: {exc}")
                        self.statusBar().showMessage(f"Could not remove site storage file: {exc}", 8000)
        try:
            storage = profile.folder / "BrowserData"
            if storage.exists():
                shutil.rmtree(storage)
        except OSError as exc:
            print(f"MiniBrowser: could not remove temporary browser storage: {exc}")
            self.statusBar().showMessage(f"Could not remove temporary browser storage: {exc}", 8000)

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_F6:
            tab = self._current_tab()
            if tab and not tab.incognito:
                folder = self.root / "Screenshots"
                try:
                    folder.mkdir(parents=True, exist_ok=True)
                    filename = folder / f"MiniBrowser-{tab.tab_id}-{__import__('time').strftime('%Y%m%d-%H%M%S')}.png"
                    if not tab.view.grab().save(str(filename), "PNG"):
                        raise OSError("Qt could not save the screenshot.")
                    self.statusBar().showMessage(f"Screenshot saved: {filename}", 6000)
                except OSError as exc:
                    QMessageBox.warning(self, "Screenshot", f"Could not save screenshot: {exc}")
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        if self._closing:
            event.accept()
            return
        if self._waiting_for_close:
            event.ignore()
            return
        if not self._closing:
            self._window_settings_timer.stop()
            self._save_window_settings()
            try:
                self.save_state()
                self.profiles.remember(self.profile)
            except OSError as exc:
                QMessageBox.critical(self, "MiniBrowser", f"Could not save the current profile: {exc}")
                event.ignore()
                return
            export_tabs = [
                tab for tab in self.tabs.values()
                if not tab.incognito and not tab.is_new_tab
            ] if self.profile.settings.get("SaveLocalStorage", True) else []
            if export_tabs:
                self._waiting_for_close = True
                event.ignore()
                remaining = len(export_tabs)

                def complete_one():
                    nonlocal remaining
                    remaining -= 1
                    if remaining <= 0:
                        self._finish_close()

                for tab in export_tabs:
                    self._export_local_storage(tab, complete_one)
                QTimer.singleShot(1800, self._finish_close)
                return
            self._closing = True
        event.accept()

    def _finish_close(self):
        if self._closing:
            return
        self._waiting_for_close = False
        self._closing = True
        self.close()

    def shutdown(self):
        self._storage_timer.stop()
        for tab in list(self.tabs.values()):
            if tab.incognito:
                tab.view.page().profile().deleteLater()
            self.page_stack.removeWidget(tab.view)
            tab.view.close()
            tab.view.deleteLater()
        self.tabs.clear()
        for engine in self.engine_profiles.values():
            engine.deleteLater()
        self.engine_profiles.clear()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()
        for profile in self.visited_profiles.values():
            if not profile.settings.get("SaveLocalStorage", True):
                self._cleanup_unsaved_storage(profile)
