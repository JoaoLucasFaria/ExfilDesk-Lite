"""First-run state kept alongside the authoritative PMC profile."""

from contextlib import closing

from PySide6.QtCore import QSettings

from app.services.pmc_profile_settings import store_profile
from app.services.progress_manager import ProgressManager


def preferences_are_blank(settings):
    return not settings.allKeys() and settings.status() == QSettings.Status.NoError


def _blank_progress(connection):
    from app.services.progress_transfer import TABLES

    return not any(connection.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
                   for table in (*TABLES, "pmc_profile_snapshot"))


def onboarding_state(progress, settings):
    """Return (show_setup, saved_mode). Existing profiles have no marker."""
    with closing(progress._connect()) as connection:
        row = connection.execute("SELECT active_mode FROM pmc_onboarding WHERE id = 1").fetchone()
        if row is None:
            return False, None
        if row[0] is not None:
            return False, row[0]
        return preferences_are_blank(settings) and _blank_progress(connection), None


def require_pending(connection, settings):
    row = connection.execute("SELECT active_mode FROM pmc_onboarding WHERE id = 1").fetchone()
    if row != (None,) or not preferences_are_blank(settings) or not _blank_progress(connection):
        raise ValueError("Setup is no longer pending for a blank profile. Reopen the app to continue.")


def finish_onboarding(connection, mode):
    if mode not in ProgressManager.VALID_MODES:
        raise ValueError("Choose PvP or PvE.")
    result = connection.execute(
        "UPDATE pmc_onboarding SET active_mode = ? WHERE id = 1 AND active_mode IS NULL", (mode,),
    )
    if result.rowcount != 1:
        raise ValueError("This installation has already been set up.")


def initialize_pmc(progress, settings, name, faction, mode):
    if not isinstance(name, str) or len(name) > 48 or faction not in ("USEC", "BEAR"):
        raise ValueError("Choose a valid name and faction.")
    with closing(progress._connect()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        require_pending(connection, settings)
        prefix = f"pmc/{mode}/"
        store_profile(connection, {
            prefix + "name": name.strip(),
            prefix + "faction": faction,
            prefix + "level": 1,
            prefix + "ll_semantics_version": 2,
        })
        finish_onboarding(connection, mode)


def save_active_mode(progress, mode):
    if mode in ProgressManager.VALID_MODES:
        with closing(progress._connect()) as connection, connection:
            connection.execute(
                "UPDATE pmc_onboarding SET active_mode = ? WHERE id = 1 AND active_mode IS NOT NULL", (mode,),
            )
