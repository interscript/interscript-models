"""CLE17T015 by-file split: every 10th numbered file -> test (35/348, ~10%).

Content-independent and reproducible from the delivery tree alone: files
are ordered by their sequence number (100K_NNN_iob_tagged.txt, 001..348),
test = NNN % 10 == 0. Numbering runs across register/category blocks, so
the every-10th rule samples each category proportionally. No document can
span train and test.

Outputs (PRIVATE — restricted derivative content, bucket only):
  splits/train.iob, splits/test.iob   concatenated lines, order by NNN
  splits/manifest.json                file -> {role, sha256, lines}
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
OUT = ROOT / "splits"
NUM = re.compile(r"100K_(\d{3})_iob_tagged\.txt$")

files = sorted(
    (p for p in (ROOT / "data").rglob("*.txt") if NUM.search(p.name)),
    key=lambda p: int(NUM.search(p.name).group(1)),
)
assert len(files) == 348, len(files)
assert [int(NUM.search(p.name).group(1)) for p in files] == list(range(1, 349))

OUT.mkdir(exist_ok=True)
manifest = {}
outs = {"train": (OUT / "train.iob").open("wb"), "test": (OUT / "test.iob").open("wb")}
counts = {"train": 0, "test": 0}
tokens = {"train": 0, "test": 0}
per_cat = {}
for p in files:
    n = int(NUM.search(p.name).group(1))
    role = "test" if n % 10 == 0 else "train"
    rel = p.relative_to(ROOT).as_posix()
    raw = p.read_bytes()
    lines = raw.splitlines(keepends=True)
    outs[role].writelines(lines)
    counts[role] += len(lines)
    tokens[role] += sum(len(l.split()) for l in lines)
    cat = "/".join(p.relative_to(ROOT / "data").parts[:2])
    per_cat.setdefault(cat, {"train": 0, "test": 0})[role] += 1
    manifest[rel] = {"role": role, "sha256": file_sha, "lines": len(lines), "bom": bom}
for o in outs.values():
    o.close()

summary = {}
for role in ("train", "test"):
    b = (OUT / f"{role}.iob").read_bytes()
    summary[role] = {"files": sum(1 for v in manifest.values() if v["role"] == role),
                     "rows": counts[role], "tokens": tokens[role],
                     "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
(OUT / "manifest.json").write_text(json.dumps(
    {"rule": "every 10th file by sequence number (100K_NNN, NNN % 10 == 0) -> test",
     "splits": summary, "files": manifest}, ensure_ascii=False, indent=1) + "\n")
print(json.dumps(summary, indent=1))
print("per-category:", json.dumps(per_cat))
