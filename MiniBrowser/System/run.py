"""MiniBrowser desktop entry point."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SYSTEM = ROOT / "System"
if str(SYSTEM) not in sys.path:
    sys.path.insert(0, str(SYSTEM))

try:
    from PySide6.QtWidgets import QApplication, QMessageBox
except ImportError as exc:
    message = (
        "MiniBrowser requires PySide6 with Qt WebEngine.\n"
        "Install dependencies with: py -3 -m pip install -r requirements.txt"
    )
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "MiniBrowser", 0x10)
    else:
        print(message)
    raise SystemExit(1) from exc

try:
    from browser_window import BrowserWindow
except Exception as exc:
    app = QApplication(sys.argv)
    QMessageBox.critical(None, "MiniBrowser", f"Could not load MiniBrowser:\n{exc}")
    raise SystemExit(1)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("MiniBrowser")
    try:
        window = BrowserWindow(ROOT)
    except Exception as exc:
        QMessageBox.critical(None, "MiniBrowser", f"Could not start MiniBrowser:\n{exc}")
        return 1
    window.show()
    result = app.exec()
    window.shutdown()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
