# Damage model

Without a model file, people mark damage by hand.

## The first model (2026-12-22)

Trained on 206 photos of "Car Damage Images" v3 (see `sources.csv`), RF-DETR Seg Nano, 40 epochs. At `SCORE_MIN` 0.4,
counting a finding as right when its outline overlaps the label by half and the type matches:

| Damage type | Test photos (30): found | Validation photos (60): found |
|---|---|---|
| collision_damage | 16 of 23 | 37 of 50 |
| broken_glass | 1 of 3 | 2 of 7 |
| dent | 0 of 1 | 1 of 5 |
| scratch | 0 of 4 | 1 of 2 |

There were 11 false alarms on test and 14 on validation. It is usable for crash damage and **not** for dents,
scratches or glass. It has never seen cracks, broken lamps, tyre damage or an undamaged car, so its false alarms on
clean cars are unknown. Some of the photos carry stock-agency watermarks (Getty, Alamy), so the uploader's licence may not
hold for them. The photos are not in Git; the model trained on them is.

## 1. Collect photos you are allowed to use

Your own photos, or ones licensed for commercial use. Add a row to `sources.csv` for each source first. Do not use
CarDD, including copies of it uploaded under another licence (file names `000001.jpg` to `004000.jpg` with its six
classes are one sign). Take whole-side and close-up shots, in different light, and include undamaged panels.

Inspections completed in the app are already labelled. Close the app, then export them from `api/`:

```powershell
$env:REBUILT_DATA = "$env:LOCALAPPDATA\Rebuilt"   # the installed app's data; leave out for a source checkout
uv run python -m app.export_training ../ml/data/<name>
```

Only photos whose face and plate blurring was confirmed (on the Report screen) are exported. Go straight to `ml/train.py`;
you still need people's permission to train on photos of their vehicles.

## 2. Annotate in Roboflow

Create an **Instance Segmentation** project with these classes: `scratch`, `dent`, `crack`, `broken_glass`,
`broken_lamp`, `tyre_damage`, `collision_damage` (a crushed front, rear or side). Outline each piece of damage with a polygon. Keep photos of one vehicle in one split.
Export as **COCO Segmentation** into `ml/data/<name>/` (ignored by Git).

## 3. Check, train, use

```powershell
python ml/prepare.py <export folder> ml/data/<name>   # app class names, merged classes; checks the result
uv run ml/train.py ml/data/<name>     # downloads PyTorch and pretrained weights, several GB; uses the GPU
cd api; uv run python ../ml/evaluate.py ../ml/data/run/model.onnx ../ml/data/<name>
```

Replace `api/app/detector/model.onnx` with `ml/data/run/model.onnx`, or put it in the data folder (`api/var/` from
source, `%LOCALAPPDATA%\Rebuilt\` installed) to override the bundled one, and restart.
`SCORE_MIN` sets how sure the model must be to show a finding. Judge it on the test split, per damage type, before
relying on it.
