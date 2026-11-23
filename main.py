
"""Application entry point for Tarkov Wiki Lite."""

import sys
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from app.ui.main_window import TarkovWikiLite


def main(argv: list[str] | None = None) -> int:
    """Start the desktop app, optionally with an ephemeral profile."""
    args = sys.argv[1:] if argv is None else argv
    sandbox = "--pmc-sandbox" in args
    qt_args = [sys.argv[0], *(arg for arg in args if arg != "--pmc-sandbox")]
    profile = TemporaryDirectory(prefix="tarkov-wiki-lite-sandbox-") if sandbox else nullcontext()
    with profile as directory:
        app = QApplication(qt_args)
        window = TarkovWikiLite(sandbox_root=Path(directory) if directory is not None else None)
        window.show()
        try:
            return app.exec()
        finally:
            if sandbox:
                # Companion saves preferences on close. Flush them and destroy
                # both windows while the temporary INI still exists.
                companion = getattr(window, "companion_window", None)
                if companion is not None:
                    companion.close()
                    companion.deleteLater()
                window.close()
                window.settings.sync()
                window.deleteLater()
                QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    raise SystemExit(main())
