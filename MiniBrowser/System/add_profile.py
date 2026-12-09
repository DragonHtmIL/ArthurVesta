"""Profile creation dialog."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QVBoxLayout,
)

from profile_manager import ProfileManager
from ui_utils import apply_profile_appearance


class AddProfileDialog(QDialog):
    def __init__(self, manager: ProfileManager, root: Path, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.root = root
        self.image_path = ""
        self.profile = None
        self.setWindowTitle("Add Profile")
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Profile name"))
        self.name_input = QLineEdit()
        layout.addWidget(self.name_input)
        row = QHBoxLayout()
        self.preview = QLabel("Choose profile image")
        self.preview.setFixedSize(88, 88)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.preview)
        choose = QPushButton("Choose image…")
        choose.clicked.connect(self._choose_image)
        row.addWidget(choose)
        layout.addLayout(row)
        buttons = QHBoxLayout()
        create = QPushButton("Create")
        create.clicked.connect(self._create)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(create)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)
        if parent and hasattr(parent, "profile"):
            apply_profile_appearance(self, parent.profile, root)

    def _choose_image(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Choose profile image", "", "Images (*.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if filename:
            pixmap = QPixmap(filename)
            if pixmap.isNull():
                QMessageBox.warning(self, "Add Profile", "That image could not be loaded.")
                return
            self.image_path = filename
            side = min(pixmap.width(), pixmap.height())
            pixmap = pixmap.copy((pixmap.width() - side) // 2, (pixmap.height() - side) // 2, side, side)
            self.preview.setPixmap(pixmap.scaled(
                self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))

    def _create(self):
        try:
            self.profile = self.manager.create(self.name_input.text(), self.image_path or None)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Add Profile", str(exc))
            return
        self.accept()