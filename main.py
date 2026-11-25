
"""Application entry point for ExfilDesk · LITE."""

import argparse
import sqlite3
import sys
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from app.branding import APP_NAME
from app.services.profile_storage import ProfileConflict, ProfileError
from app.ui.main_window import TarkovWikiLite


def main(argv: list[str] | None = None) -> int:
    """Start the desktop app, optionally with an ephemeral profile."""
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--pmc-sandbox", action="store_true")
    parser.add_argument("--onboarding", action="store_true")
    parser.add_argument("--sandbox-profile-dir", type=Path)
    parser.add_argument("--legacy-profile", type=Path)
    args, qt_args = parser.parse_known_args(sys.argv[1:] if argv is None else argv)
    sandbox = args.pmc_sandbox
    sandbox_profile = args.sandbox_profile_dir
    if sandbox_profile is not None:
        if not sandbox or args.legacy_profile is not None:
            parser.error("--sandbox-profile-dir requires --pmc-sandbox without --legacy-profile")
        sandbox_profile = sandbox_profile.resolve()
        temporary_root = Path(gettempdir()).resolve()
        if sandbox_profile == temporary_root or not sandbox_profile.is_relative_to(temporary_root):
            parser.error("--sandbox-profile-dir must be a dedicated directory below the system temp directory")
        profile = nullcontext(sandbox_profile)
    elif sandbox:
        profile = TemporaryDirectory(prefix="tarkov-wiki-lite-sandbox-")
    else:
        profile = nullcontext()
    with profile as directory:
        app = QApplication([sys.argv[0], *qt_args])
        app.setApplicationDisplayName(APP_NAME)
        options = {"sandbox_root": Path(directory) if directory is not None else None}
        if sandbox and args.onboarding:
            options["onboarding_preview"] = True
        try:
            if args.legacy_profile is not None:
                if not args.legacy_profile.is_dir() or not any(
                    (args.legacy_profile / name).is_file()
                    for name in ("data/progress.db", "config/preferences.ini")
                ):
                    raise ProfileError("Select the earlier installation or recovery folder containing progress or preferences.")
                options["legacy_root"] = args.legacy_profile
            try:
                window = TarkovWikiLite(**options)
            except ProfileConflict as error:
                answer = QMessageBox.question(
                    None, "Choose the active profile", str(error),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return 1
                window = TarkovWikiLite(**options, accept_legacy_conflict=True)
        except (OSError, sqlite3.Error, ProfileError) as error:
            QMessageBox.critical(None, "Could not open the profile", str(error))
            return 1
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
            else:
                window.close()
            if window.profile_session is not None:
                window.profile_session.close()


if __name__ == "__main__":
    raise SystemExit(main())
