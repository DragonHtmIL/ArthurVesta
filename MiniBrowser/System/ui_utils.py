"""Shared appearance and validation helpers for MiniBrowser windows."""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QWidget

from language_manager import apply_translations, selected_language


def normalize_color(value: str) -> str:
    text = value.strip()
    rgb = re.fullmatch(
        r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)",
        text,
        re.IGNORECASE,
    )
    hsl = re.fullmatch(
        r"hsl\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)%\s*,\s*(\d+(?:\.\d+)?)%\s*\)",
        text,
        re.IGNORECASE,
    )
    if rgb:
        channels = tuple(int(part) for part in rgb.groups())
        if any(channel > 255 for channel in channels):
            raise ValueError("RGB channels must be between 0 and 255.")
        color = QColor(*channels)
    elif hsl:
        hue, saturation, lightness = (float(part) for part in hsl.groups())
        if not 0 <= saturation <= 100 or not 0 <= lightness <= 100:
            raise ValueError("HSL saturation and lightness must be between 0% and 100%.")
        color = QColor.fromHsl(round(hue) % 360, round(saturation * 2.55), round(lightness * 2.55))
    else:
        color = QColor(text)
    if not color.isValid():
        raise ValueError("Enter a valid RGB, HEX, or HSL color.")
    return color.name(QColor.NameFormat.HexRgb)


def apply_profile_appearance(widget: QWidget, profile, root: Path) -> None:
    color = "#ff64aa"
    try:
        color = normalize_color(str(profile.customization.get("Color", color)))
    except ValueError:
        pass
    dark = bool(profile.settings.get("DarkMode", False))
    background = "#24252b" if dark else "#f5f5f7"
    foreground = "#f4f4f5" if dark else "#202124"
    border = "#4a4b52" if dark else "#d2d3d8"
    widget.setStyleSheet(
        f"QWidget{{background:{background};color:{foreground};}}"
        f"QLineEdit,QComboBox{{padding:6px;border:1px solid {border};border-radius:5px;}}"
        f"QPushButton{{padding:6px 10px;border:1px solid {border};border-radius:5px;}}"
        f"QPushButton:hover{{border-color:{color};}}"
        f"QCheckBox{{spacing:8px;}}"
    )
    font_name = str(profile.customization.get("Font", "font.ttf"))
    app = QApplication.instance()
    if app:
        app.setFont(QFont())
    try:
        font_path = validated_profile_asset(profile, font_name, root, "font_default.ttf")
        candidates = [font_path]
        fallback_font = root / "System" / "font_default.ttf"
        if fallback_font != font_path:
            candidates.append(fallback_font)
        for candidate in candidates:
            if not candidate.is_file():
                continue
            font_id = QFontDatabase.addApplicationFont(str(candidate))
            if font_id >= 0:
                families = QFontDatabase.applicationFontFamilies(font_id)
                if families:
                    font = QFont(families[0])
                    if app:
                        app.setFont(font)
                    widget.setFont(font)
                    break
    except (OSError, ValueError):
        pass
    apply_translations(widget, root, selected_language(root, profile.settings.get("Language")))


def validated_profile_asset(profile, value: str, root: Path, fallback: str) -> Path:
    try:
        candidate = profile.safe_path(value)
        if candidate.is_file():
            return candidate
    except (OSError, ValueError):
        pass
    return root / "System" / fallback
