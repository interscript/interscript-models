"""Repository entry path for the Nakdimon evaluation runner.

The runner lives in the distributed package as
``interscript_ml_tools.runners.nakdimon_eval`` and is installed as the
``interscript-nakdimon-eval`` console command (see ``docs/protocols.md``).
This path is kept so repository tools and docs that invoke
``benchmarks/heb_nakdimon_eval.py`` keep working from a checkout.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from interscript_ml_tools.runners.nakdimon_eval import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
