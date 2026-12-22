# /// script
# requires-python = "==3.12.*"
# dependencies = ["rfdetr[train,onnx]==1.13.2", "torch", "torchvision"]
#
# [[tool.uv.index]]
# name = "pytorch"
# url = "https://download.pytorch.org/whl/cu126"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch" }
# torchvision = { index = "pytorch" }
# ///
"""Train the damage model and export it for the app:  uv run ml/train.py ml/data/<export>

Settings are chosen for a 6 GB GPU and a laptop that runs hot: a small segmentation model, small batches,
no extra data workers: each would reserve gigabytes of memory, which Windows backs with its page file on C:.
"""
import argparse
import shutil
import sys
import tempfile
from pathlib import Path

from check_dataset import check


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("dataset", type=Path)
    args.add_argument("--epochs", type=int, default=50)
    args.add_argument("--batch", type=int, default=2)
    args.add_argument("--out", type=Path, default=Path(__file__).parent / "data" / "run")
    args.add_argument("--size", choices=("Nano", "Small"), default="Nano")
    a = args.parse_args()

    problems, counts = check(a.dataset)
    for split, per_type in counts.items():
        print(split, dict(per_type))
    if any(p.startswith("missing") or "no outline" in p or "both" in p for p in problems):
        sys.exit("\n".join(problems[:40]))
    print("\n".join(problems[:40]))  # a class with no examples, or one the app ignores: trainable, but note it

    a.out.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(a.out.resolve())  # each 500 MB checkpoint is written here first; C: may be nearly full

    import rfdetr

    model = getattr(rfdetr, f"RFDETRSeg{a.size}")(gradient_checkpointing=True)
    model.train(dataset_dir=str(a.dataset), epochs=a.epochs, batch_size=a.batch, grad_accum_steps=max(1, 4 // a.batch),
                num_workers=0, early_stopping=True, output_dir=str(a.out))
    model.export(output_dir=str(a.out))
    exported = max(a.out.glob("*.onnx"), key=lambda p: p.stat().st_mtime)
    shutil.copy(exported, a.out / "model.onnx")
    print(f"\nModel: {a.out / 'model.onnx'}\nCopy it to api/var/ (from source) or %LOCALAPPDATA%\\Rebuilt\\ "
          "(installed) and restart the app.")


if __name__ == "__main__":
    main()
