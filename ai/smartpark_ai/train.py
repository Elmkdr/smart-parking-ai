"""Train a patch classifier on CPU with the Phase 4 train / val subsets.

    python -m smartpark_ai.train --model malexnet --run malexnet_main --epochs 10

* Reads images on demand from the pack files (small batches; RAM does not grow
  with the dataset).
* The test sets are never read here: a guard refuses test manifests and checks
  that train / val share no image, file or (camera, day) group with them.
* Model selection = best validation F1 (occupied class), ties → lower val loss.
* Every epoch: last.pt + best.pt (atomic writes), history.csv, train_log.jsonl;
  `--resume` continues from last.pt.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import time
from pathlib import Path

import numpy as np
import pandas as pd
import psutil
import torch
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from torch import nn
from torch.utils.data import DataLoader, Sampler

from . import config as C
from .data.dataset import PatchDataset
from .models import MODELS, build_model, count_parameters

RUNS = C.REPORTS / "phase5" / "runs"
TEST_MANIFESTS = ("test_cnr_ext", "test_pklot")


# ---------------------------------------------------------------- data ----------
class EpochSampler(Sampler):
    """Yields (epoch, index): a seeded permutation per epoch, known to every worker."""

    def __init__(self, n: int, seed: int, shuffle: bool):
        self.n, self.seed, self.shuffle, self.epoch = n, seed, shuffle, 0

    def set_epoch(self, epoch: int):
        self.epoch = epoch

    def __iter__(self):
        idx = np.random.default_rng((self.seed, self.epoch)).permutation(self.n) if self.shuffle else np.arange(self.n)
        return iter([(self.epoch, int(i)) for i in idx])

    def __len__(self):
        return self.n


def _worker_init(_):
    torch.set_num_threads(1)  # loader workers decode JPEGs; the main process does the maths


def make_loader(ds, batch_size, workers, shuffle, seed):
    sampler = EpochSampler(len(ds), seed, shuffle)
    return DataLoader(ds, batch_size=batch_size, sampler=sampler, num_workers=workers,
                      persistent_workers=workers > 0, worker_init_fn=_worker_init, pin_memory=False,
                      prefetch_factor=2 if workers else None), sampler


def leak_guard(train_path: Path, val_path: Path, train: pd.DataFrame, val: pd.DataFrame) -> dict:
    for p in (train_path, val_path):
        if p.stem.startswith("test"):
            raise SystemExit(f"refusing to train or select a model on a test manifest: {p.name}")
    report = {}
    for name in TEST_MANIFESTS:
        t = pd.read_csv(C.PROCESSED / f"{name}.csv", usecols=["uid", "md5", "dataset", "camera", "date"], dtype=str)
        groups = set(zip(t["dataset"], t["camera"], t["date"]))
        for sname, s in (("train", train), ("val", val)):
            shared = {
                "uid": int(s["uid"].isin(t["uid"]).sum()),
                "md5": int(s["md5"].astype(str).isin(t["md5"]).sum()),
                "group": int(sum(g in groups for g in zip(s["dataset"], s["camera"], s["date"].astype(str)))),
            }
            report[f"{sname}_vs_{name}"] = shared
            if any(shared.values()):
                raise SystemExit(f"leakage between {sname} and {name}: {shared}")
    return report


# -------------------------------------------------------------- metrics ---------
def metrics(y_true, y_pred) -> dict:
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist(),  # rows = true, cols = predicted
    }


@torch.no_grad()
def predict(model, loader):
    model.eval()
    loss_fn = nn.CrossEntropyLoss(reduction="sum")
    total, ys, ps, probs = 0.0, [], [], []
    for x, y in loader:
        out = model(x)
        total += float(loss_fn(out, y))
        ys.append(y.numpy())
        ps.append(out.argmax(1).numpy())
        probs.append(out.softmax(1)[:, 1].numpy())
    y, p = np.concatenate(ys), np.concatenate(ps)
    return total / len(y), y, p, np.concatenate(probs)


def rss_mb() -> float:
    """Resident memory of this process + its loader workers."""
    me = psutil.Process()
    return (me.memory_info().rss + sum(c.memory_info().rss for c in me.children(recursive=True))) / 2**20


def _save(obj, path: Path):
    tmp = path.with_suffix(".tmp")
    torch.save(obj, tmp)
    os.replace(tmp, path)


# ---------------------------------------------------------------- main ----------
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=MODELS, required=True)
    ap.add_argument("--run", required=True, help="run name (folder under reports/phase5/runs)")
    ap.add_argument("--train", default=str(C.PROCESSED / "train.csv"))
    ap.add_argument("--val", default=str(C.PROCESSED / "val.csv"))
    ap.add_argument("--datasets", default="cnr_ext,pklot", help="restrict train/val to these datasets")
    ap.add_argument("--size", type=int, default=128)
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--weight-decay", type=float, default=1e-4)
    ap.add_argument("--warmup-steps", type=int, default=200)
    ap.add_argument("--patience", type=int, default=3, help="early stop after N epochs without val-F1 gain")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--limit-train", type=int, default=0, help="smoke test: use only N training patches")
    ap.add_argument("--limit-val", type=int, default=0)
    ap.add_argument("--max-steps", type=int, default=0, help="smoke test: stop each epoch after N steps")
    ap.add_argument("--log-every", type=int, default=50)
    ap.add_argument("--seed", type=int, default=C.SEED)
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args(argv)

    torch.set_num_threads(args.threads)
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    out = RUNS / args.run
    out.mkdir(parents=True, exist_ok=True)

    keep = args.datasets.split(",")
    train_df = pd.read_csv(args.train, dtype={"md5": str, "date": str})
    val_df = pd.read_csv(args.val, dtype={"md5": str, "date": str})
    train_df, val_df = train_df[train_df["dataset"].isin(keep)], val_df[val_df["dataset"].isin(keep)]
    guard = leak_guard(Path(args.train), Path(args.val), train_df, val_df)
    if args.limit_train:
        train_df = train_df.sample(args.limit_train, random_state=args.seed)
    if args.limit_val:
        val_df = val_df.sample(args.limit_val, random_state=args.seed)

    train_ds = PatchDataset(train_df.reset_index(drop=True), size=args.size, train=True, seed=args.seed)
    val_ds = PatchDataset(val_df.reset_index(drop=True), size=args.size, train=False)
    train_loader, train_sampler = make_loader(train_ds, args.batch_size, args.workers, True, args.seed)
    val_loader, _ = make_loader(val_ds, 128, args.workers, False, args.seed)

    model = build_model(args.model, args.size)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    steps_per_epoch = min(len(train_loader), args.max_steps or len(train_loader))
    total_steps = steps_per_epoch * args.epochs

    def lr_at(step):  # linear warm-up then cosine decay to 0
        if step < args.warmup_steps:
            return (step + 1) / args.warmup_steps
        t = (step - args.warmup_steps) / max(1, total_steps - args.warmup_steps)
        return 0.5 * (1 + np.cos(np.pi * min(1.0, t)))

    sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_at)
    loss_fn = nn.CrossEntropyLoss()
    start_epoch, best, history, bad_epochs, peak = 0, {"f1": -1.0, "loss": float("inf"), "epoch": -1}, [], 0, 0.0

    if args.resume and (out / "last.pt").exists():
        ck = torch.load(out / "last.pt", weights_only=False)
        model.load_state_dict(ck["model"])
        opt.load_state_dict(ck["optimizer"])
        sched.load_state_dict(ck["scheduler"])
        start_epoch, best, history, bad_epochs = ck["epoch"] + 1, ck["best"], ck["history"], ck["bad_epochs"]
        torch.set_rng_state(ck["torch_rng"])
        print(f"resumed after epoch {ck['epoch']}")

    config = {**vars(args), "parameters": count_parameters(model), "train_rows": len(train_ds), "val_rows": len(val_ds),
              "steps_per_epoch": steps_per_epoch, "leak_guard": guard, "test_sets_read_during_training": False,
              "torch": torch.__version__, "pretrained": args.model == "mobilenet_v3_small"}
    (out / "config.json").write_text(json.dumps(config, indent=2))
    print(f"{args.model}: {config['parameters']:,} parameters · train {len(train_ds):,} · val {len(val_ds):,} · "
          f"{steps_per_epoch} steps/epoch", flush=True)

    log = open(out / "train_log.jsonl", "a", encoding="utf-8")
    for epoch in range(start_epoch, args.epochs):
        model.train()
        train_sampler.set_epoch(epoch)
        t0, seen, run_loss, run_correct = time.time(), 0, 0.0, 0
        for step, (x, y) in enumerate(train_loader):
            if args.max_steps and step >= args.max_steps:
                break
            opt.zero_grad(set_to_none=True)
            outp = model(x)
            loss = loss_fn(outp, y)
            loss.backward()
            opt.step()
            sched.step()
            seen += len(y)
            run_loss += loss.item() * len(y)
            run_correct += int((outp.argmax(1) == y).sum())
            if step % args.log_every == 0:
                peak = max(peak, rss_mb())
                rec = {"epoch": epoch, "step": step, "loss": round(loss.item(), 5), "lr": sched.get_last_lr()[0],
                       "imgs_per_s": round(seen / (time.time() - t0), 1), "rss_mb": round(rss_mb())}
                log.write(json.dumps(rec) + "\n")
                log.flush()
                print(f"  epoch {epoch} step {step}/{steps_per_epoch} loss {rec['loss']:.4f} "
                      f"{rec['imgs_per_s']} img/s rss {rec['rss_mb']} MB", flush=True)
        train_time = time.time() - t0
        val_loss, vy, vp, _ = predict(model, val_loader)
        peak = max(peak, rss_mb())
        vm = metrics(vy, vp)
        row = {"epoch": epoch, "lr": sched.get_last_lr()[0], "train_loss": run_loss / seen, "train_acc": run_correct / seen,
               "val_loss": val_loss, "val_acc": vm["accuracy"], "val_precision": vm["precision"], "val_recall": vm["recall"],
               "val_f1": vm["f1"], "train_seconds": round(train_time, 1), "epoch_seconds": round(time.time() - t0, 1),
               "train_imgs_per_s": round(seen / train_time, 1), "peak_rss_mb": round(peak)}
        history.append(row)
        improved = vm["f1"] > best["f1"] or (vm["f1"] == best["f1"] and val_loss < best["loss"])
        if improved:
            best = {"f1": vm["f1"], "loss": val_loss, "epoch": epoch}
            bad_epochs = 0
            _save({"model": model.state_dict(), "model_name": args.model, "size": args.size, "epoch": epoch,
                   "val": vm, "val_loss": val_loss, "config": config}, out / "best.pt")
        else:
            bad_epochs += 1
        _save({"model": model.state_dict(), "optimizer": opt.state_dict(), "scheduler": sched.state_dict(),
               "epoch": epoch, "best": best, "history": history, "bad_epochs": bad_epochs,
               "torch_rng": torch.get_rng_state(), "config": config}, out / "last.pt")
        with open(out / "history.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            w.writeheader()
            w.writerows(history)
        print(f"epoch {epoch}: train loss {row['train_loss']:.4f} acc {row['train_acc']:.4f} | val loss {val_loss:.4f} "
              f"acc {vm['accuracy']:.4f} F1 {vm['f1']:.4f} | {row['epoch_seconds']} s · peak {row['peak_rss_mb']} MB"
              f"{' · best' if improved else ''}", flush=True)
        if bad_epochs >= args.patience:
            print(f"early stop: no val-F1 gain for {args.patience} epochs")
            break
    log.close()
    (out / "summary.json").write_text(json.dumps({"best": best, "epochs_run": len(history), "peak_rss_mb": round(peak),
                                                  "history": history}, indent=2))


if __name__ == "__main__":
    main()
