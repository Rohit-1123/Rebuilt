# Training data

No model has been trained and there are no accuracy figures yet.

Before an image goes into `ml/data/` (ignored by Git), add a row to `sources.csv`. Only images licensed for
commercial use, including your own Roboflow annotations. Do not use CarDD. Keep the test split separate and never
train on it. Training and evaluation scripts (precision, recall, mAP per damage type) come once annotated images exist.
