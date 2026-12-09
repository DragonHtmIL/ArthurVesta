"""Profile display-name and image editor."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QVBoxLayout,
)

from ui_utils import apply_profile_appearance


class EditProfileDialog(QDialog):
    def __init__(self, profile, root: Path, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.root = root
        self.selected_image = ""
        self.setWindowTitle("✏️ Edit Profile")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Profile name"))
        self.name_input = QLineEdit(profile.name)
        layout.addWidget(self.name_input)
        row = QHBoxLayout()
        self.preview = QLabel()
        self.preview.setFixedSize(88, 88)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        picture = profile.folder / "picture.png"
        self._show_image(picture if picture.is_file() else root / "System" / "picture_default.png")
        row.addWidget(self.preview)
        choose = QPushButton("Choose image…")
        choose.clicked.connect(self._choose_image)
        row.addWidget(choose)
        layout.addLayout(row)
        buttons = QHBoxLayout()
        save = QPushButton("Save")
        save.clicked.connect(self._save)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(save)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)
        apply_profile_appearance(self, profile, root)

    def _show_image(self, path: Path):
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            pixmap = QPixmap(str(self.root / "System" / "picture_default.png"))
        if not pixmap.isNull():
            side = min(pixmap.width(), pixmap.height())
            pixmap = pixmap.copy((pixmap.width() - side) // 2, (pixmap.height() - side) // 2, side, side)
            self.preview.setPixmap(pixmap.scaled(
                self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))

    def _choose_image(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Choose profile image", "", "Images (*.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if filename:
            if QPixmap(filename).isNull():
                QMessageBox.warning(self, "Edit Profile", "That image could not be loaded.")
                return
            self.selected_image = filename
            self._show_image(Path(filename))

    def _save(self):
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "Edit Profile", "Enter a profile name.")
            return
        try:
            if self.selected_image:
                shutil.copy2(self.selected_image, self.profile.folder / "picture.png")
            self.profile.name = name
            self.profile.write_info()
        except OSError as exc:
            QMessageBox.critical(self, "Edit Profile", f"Could not save profile: {exc}")
            return
        self.accept()