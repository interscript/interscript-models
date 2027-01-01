"""Repository entry path for the thai-g2p-v4 evaluation runner.

The runner lives in the distributed package as
``interscript_ml_tools.runners.thai_g2p_v4_eval`` and is installed as
the ``interscript-tha-g2p-v4-eval`` console command (see
``docs/protocols.md``). This path is kept so repository tools and docs
that invoke ``benchmarks/tha_g2p_v4_eval.py`` keep working from a
checkout.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for extra in (REPO / "src", REPO / "runtime" / "src"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from interscript_ml_tools.runners.thai_g2p_v4_eval import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
