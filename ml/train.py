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

Settings are chosen for a 6 GB GPU and a laptop that runs hot: the smallest segmentation model, small batches,
two data workers.
"""
import argparse
import shutil
import sys
from pathlib import Path

from check_dataset import check


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("dataset", type=Path)
    args.add_argument("--epochs", type=int, default=50)
    args.add_argument("--batch", type=int, default=2)
    args.add_argument("--out", type=Path, default=Path(__file__).parent / "data" / "run")
    a = args.parse_args()

    problems, counts = check(a.dataset)
    for split, per_type in counts.items():
        print(split, dict(per_type))
    if any(p.startswith("missing") or "no outline" in p or "both" in p for p in problems):
        sys.exit("\n".join(problems[:40]))
    print("\n".join(problems[:40]))  # a class with no examples, or one the app ignores: trainable, but note it

    from rfdetr import RFDETRSegNano

    model = RFDETRSegNano(gradient_checkpointing=True)
    model.train(dataset_dir=str(a.dataset), epochs=a.epochs, batch_size=a.batch, grad_accum_steps=max(1, 4 // a.batch),
                num_workers=2, early_stopping=True, output_dir=str(a.out))
    model.export(output_dir=str(a.out))
    exported = max(a.out.glob("*.onnx"), key=lambda p: p.stat().st_mtime)
    shutil.copy(exported, a.out / "model.onnx")
    print(f"\nModel: {a.out / 'model.onnx'}\nCopy it to api/var/ (from source) or %LOCALAPPDATA%\\Rebuilt\\ "
          "(installed) and restart the app.")


if __name__ == "__main__":
    main()
