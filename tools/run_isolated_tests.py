"""Run unittest with every SQLite connection confined to temporary storage."""

import unittest

from tools.pmc_profile_safety import isolated_sqlite


if __name__ == "__main__":
    with isolated_sqlite():
        unittest.main(module=None)
