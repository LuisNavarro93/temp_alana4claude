"""Undo the last update by restoring the most recent backup.

Prints the result as JSON for Claude to read and explain to the user in plain words.
"""

import json
import sys
from pathlib import Path

# Make the updater importable no matter which folder this script is started from
sys.path.insert(0, str(Path(__file__).resolve().parent))
from skill_updater import rollback_update  # noqa: E402

if __name__ == "__main__":
    print(json.dumps(rollback_update(), indent=2))
