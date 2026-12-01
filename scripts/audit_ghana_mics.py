"""Run the Ghana MICS cohort audit from a source checkout."""

import sys
from pathlib import Path

# Also support the documented uv --no-project invocation.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from haki_africa.mics_audit import main


if __name__ == "__main__":
    main()
