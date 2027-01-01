"""Repository entry path for the MILIM-Bench evaluation runner.

The runner lives in the distributed package as
``interscript_ml_tools.runners.milim_bench`` and is installed as the
``interscript-milim-bench`` console command (see ``docs/protocols.md``).
This path is kept so repository tools and docs that invoke
``benchmarks/heb_milim_bench.py`` keep working from a checkout.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from interscript_ml_tools.runners.milim_bench import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
