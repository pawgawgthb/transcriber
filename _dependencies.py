"""Make bundled packages available locally and in AWS Lambda."""

import sys
from pathlib import Path

dependencies = str(Path(__file__).resolve().parent / "deps")
if dependencies not in sys.path:
    sys.path.insert(0, dependencies)
