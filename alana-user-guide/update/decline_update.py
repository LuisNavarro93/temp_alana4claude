"""Remember that the user said "not now", so this version is not offered again automatically.

Prints the result as JSON for Claude to read and explain to the user in plain words.
"""

import json
import sys
from pathlib import Path

# Make the updater importable no matter which folder this script is started from
sys.path.insert(0, str(Path(__file__).resolve().parent))
from skill_updater import decline_update  # noqa: E402

if __name__ == "__main__":
    print(json.dumps(decline_update(), indent=2))
