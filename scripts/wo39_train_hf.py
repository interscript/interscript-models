#!/usr/bin/env python3
"""WO39 re-launch — step-checkpointed HF-Jobs trainer (issue #584).

One trainer for the two pre-registered re-launch arms:

  C1  continue-train from the recovered run-055/e6 checkpoint (the
      3.5607 arm) on the 2-arm oracle targets: 1 epoch, lr 1e-5
      (repair of the recorded WO39 stage-2 schedule, whose lr 3e-5 /
      2-epoch run was measured NEGATIVE in run-065), bs 8 x accum 2.
  C2  byt5-large from scratch on the same oracle targets under the
      recorded run-047 recipe: 4 epochs, lr 5e-5, warmup 500,
      bs 16 x accum 2.

Every run saves step checkpoints (HF checkpoint + optimizer state)
every O_SAVE_STEPS optimizer steps and exits gracefully at
O_TIME_LIMIT seconds after saving; relaunching the same O_RUN resumes
from the latest step checkpoint (model + optimizer + cosine-schedule
position replayed).  Each HF job window is --timeout 4h; a run takes
several windows.

Env:
  O_RUN          run subdir under /ckpt/wo39-relaunch/<O_RUN>
  O_INIT         init checkpoint dir (path) or hub id (scratch)
  O_DATA         oracle-targets jsonl ({"src","tgt","pick"})
  O_EPOCHS       total epochs from zero (int; default 1)
  O_LR           peak learning rate (default 1e-5)
  O_WARMUP       warmup steps (default 200)
  O_BS           micro batch size (default 16)
  O_ACCUM        gradient accumulation (default 2)
  O_SHUFFLE_SEED data-order shuffle seed (default 43)
  O_SAVE_STEPS   save every N optimizer steps (default 2000)
  O_KEEP         step checkpoints kept (default 2)
  O_TIME_LIMIT   seconds before graceful exit (default 11400 = 3h10m)
  O_SEED         torch/data seed (default 42)
  O_WINDOW       byte window (default 600)

Counts only in logs (step, loss, lr); no corpus text.

Usage (a100-large; arabic-r8 dataset at /train_data or /data-arabic,
isx-training mounted rw at /ckpt):
    python /ckpt/wo39-relaunch/code/wo39_train_hf.py
"""

from __future__ import annotations

import json
import os
import random
import shutil
import sys
import time
from pathlib import Path

import torch
from torch.utils.data import DataLoader, Dataset

RUN = os.environ.get("O_RUN", "c1-continue-e6-lr1e-5")
INDEX = __import__("re").compile("[ؐ-ًؚ-ٰٟۖ-ۜ۟-۪ۨ-ۭ]")

ROOT = Path(os.environ.get("O_ROOT", "/ckpt/wo39-relaunch"))
CKPT = ROOT / RUN
INIT = os.environ.get("O_INIT", "/ckpt/run-047-large-strip/best")
DATA = Path(os.environ.get("O_DATA",
                           "/ckpt/wo39-relaunch/relabel-2arm/oracle-targets.jsonl"))
EPOCHS = int(os.environ.get("O_EPOCHS", "1"))
LR = float(os.environ.get("O_LR", "1e-5"))
WARMUP = int(os.environ.get("O_WARMUP", "200"))
BS = int(os.environ.get("O_BS", "16"))
ACCUM = int(os.environ.get("O_ACCUM", "2"))
SHUFFLE_SEED = int(os.environ.get("O_SHUFFLE_SEED", "43"))
SAVE_STEPS = int(os.environ.get("O_SAVE_STEPS", "2000"))
KEEP = int(os.environ.get("O_KEEP", "2"))
TIME_LIMIT = int(os.environ.get("O_TIME_LIMIT", "11400"))
SEED = int(os.environ.get("O_SEED", "42"))
WINDOW = int(os.environ.get("O_WINDOW", "600"))


def log_event(event: dict) -> None:
    event = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             **event}
    with (CKPT / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")


def step_dirs() -> list[tuple[int, Path]]:
    out = []
    for p in CKPT.glob("step-*"):
        if not (p / "COMPLETE").exists():
            continue
        try:
            out.append((int(p.name.split("-", 1)[1]), p))
        except ValueError:
            continue
    return sorted(out)


def main() -> int:
    t0 = time.time()
    CKPT.mkdir(parents=True, exist_ok=True)

    units = []
    for line in DATA.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            units.append((r["src"], r["tgt"]))
    random.Random(SHUFFLE_SEED).shuffle(units)
    print(f"[data] units={len(units)} init={INIT} run={RUN} "
          f"epochs={EPOCHS} lr={LR} bs={BS}x{ACCUM}",
          flush=True)

    from transformers import (AutoModelForSeq2SeqLM, AutoTokenizer,
                              get_cosine_schedule_with_warmup)

    torch.manual_seed(SEED)
    random.seed(SEED)

    tok = AutoTokenizer.from_pretrained(INIT)
    steps = step_dirs()
    total_steps = (len(units) // BS // ACCUM) * EPOCHS
    print(f"[plan] total_steps={total_steps}", flush=True)

    if steps:
        step0, ckpt0 = steps[-1]
        model = AutoModelForSeq2SeqLM.from_pretrained(ckpt0)
        print(f"[resume] {ckpt0.name} step={step0}", flush=True)
    else:
        step0, ckpt0 = 0, None
        model = AutoModelForSeq2SeqLM.from_pretrained(INIT)
        print(f"[init] {INIT}", flush=True)
    model = model.cuda().train()
    model.gradient_checkpointing_enable()
    model.config.use_cache = False

    class DS(Dataset):
        def __len__(self):
            return len(units)

        def __getitem__(self, i):
            return units[i]

    def collate(b):
        es = [tok(s, truncation=True, max_length=WINDOW).input_ids
              for s, _ in b]
        dsl = [tok(t, truncation=True, max_length=WINDOW * 2).input_ids
               for _, t in b]
        mx, md = max(len(e) for e in es), max(len(x) for x in dsl)
        ids = torch.zeros((len(b), mx), dtype=torch.long)
        am = torch.zeros((len(b), mx), dtype=torch.long)
        lb = torch.full((len(b), md), -100, dtype=torch.long)
        for i, (e, d) in enumerate(zip(es, dsl)):
            ids[i, :len(e)] = torch.tensor(e)
            am[i, :len(e)] = 1
            lb[i, :len(d)] = torch.tensor(d)
        return ids, am, lb

    loader = DataLoader(DS(), batch_size=BS, shuffle=True,
                        collate_fn=collate, num_workers=2, drop_last=True)
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.01)
    sched = get_cosine_schedule_with_warmup(opt, WARMUP, total_steps)
    step = step0
    if ckpt0 is not None and (ckpt0 / "optim.pt").exists():
        opt.load_state_dict(torch.load(ckpt0 / "optim.pt",
                                       map_location="cpu",
                                       weights_only=True))
        for _ in range(step):
            sched.step()
        print(f"[resume] optimizer restored, scheduler advanced {step}",
              flush=True)

    def save(s: int) -> None:
        d = CKPT / f"step-{s}"
        d.mkdir(exist_ok=True)
        model.config.use_cache = True
        model.save_pretrained(d)
        model.config.use_cache = False
        tok.save_pretrained(d)
        torch.save(opt.state_dict(), d / "optim.pt")
        (d / "COMPLETE").write_text("ok\n", encoding="utf-8")
        keep = step_dirs()[-KEEP:]
        keep_names = {p.name for _, p in keep}
        for p in CKPT.glob("step-*"):
            if p.name not in keep_names:
                try:
                    shutil.rmtree(p)
                    print(f"[ckpt] pruned {p.name}", flush=True)
                except Exception as e:  # noqa: BLE001
                    print(f"[ckpt] prune-failed {p.name}: {e}", flush=True)
        print(f"[ckpt] step-{s} saved ({time.time() - t0:.0f}s)", flush=True)

    log_event({"event": "start", "run": RUN, "init": INIT,
               "total_steps": total_steps, "resume_step": step,
               "epochs": EPOCHS, "lr": LR, "warmup": WARMUP,
               "bs": BS, "accum": ACCUM, "save_steps": SAVE_STEPS,
               "time_limit": TIME_LIMIT})

    if step >= total_steps:
        print(f"[done] step={step} >= total_steps={total_steps}",
              flush=True)
    else:
        opt.zero_grad()
        micro = 0
        last_save = step
        for _epoch in range(EPOCHS):
            for ids, am, lb in loader:
                if step >= total_steps:
                    break
                ids, am, lb = ids.cuda(), am.cuda(), lb.cuda()
                with torch.autocast("cuda", torch.bfloat16):
                    out = model(input_ids=ids, attention_mask=am, labels=lb)
                if not torch.isfinite(out.loss):
                    print(f"[nan] step {step}", flush=True)
                    opt.zero_grad()
                    micro = 0
                    continue
                (out.loss / ACCUM).backward()
                micro += 1
                if micro % ACCUM:
                    continue
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
                sched.step()
                opt.zero_grad()
                step += 1
                if step % 100 == 0:
                    print(f"[train] {step}/{total_steps} "
                          f"loss={float(out.loss):.4f} "
                          f"lr={sched.get_last_lr()[0]:.3e} "
                          f"({time.time() - t0:.0f}s)", flush=True)
                if step % SAVE_STEPS == 0:
                    save(step)
                    last_save = step
                    log_event({"event": "save", "step": step})
                if time.time() - t0 > TIME_LIMIT:
                    if step != last_save:
                        save(step)
                    log_event({"event": "time_limit", "step": step})
                    print(f"[time-limit] step={step} exiting for relaunch",
                          flush=True)
                    return 0
            if step >= total_steps:
                break

    # final checkpoint + marker
    final = CKPT / "final"
    final.mkdir(exist_ok=True)
    model.config.use_cache = True
    model.save_pretrained(final)
    tok.save_pretrained(final)
    summary = {
        "run": RUN,
        "init": INIT,
        "data": str(DATA),
        "epochs": EPOCHS,
        "lr": LR,
        "warmup": WARMUP,
        "bs": BS,
        "accum": ACCUM,
        "shuffle_seed": SHUFFLE_SEED,
        "seed": SEED,
        "window": WINDOW,
        "total_steps": total_steps,
        "final_step": step,
        "wall_s": round(time.time() - t0, 1),
    }
    (CKPT / "train_summary.json").write_text(
        json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    (CKPT / "TRAIN_DONE").write_text("ok\n", encoding="utf-8")
    log_event({"event": "train_done", "step": step})
    print(f"[done] final saved step={step} wall={summary['wall_s']}s",
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
