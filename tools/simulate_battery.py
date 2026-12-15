# SPDX-License-Identifier: GPL-3.0-or-later
"""Development entry point for synthetic battery readings."""

from karbaal_guardian.ui import GuardianApplication

if __name__ == "__main__":
    raise SystemExit(GuardianApplication(simulation=True).run(None))
