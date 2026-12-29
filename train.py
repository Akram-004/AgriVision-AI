"""
MobileNetV2 transfer learning + fine tuning.
Run: python train.py
"""
from pathlib import Path
import json
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers

DATA = Path("data/plantvillage")
MODEL_DIR = Path("models")
MODEL_DIR.mkdir(exist_ok=True)

IMG_SIZE = (224, 224)
BATCH_SIZE = 32
SEED = 42
EPOCHS_HEAD = 12
EPOCHS_FINE = 8

if not (DATA / "train").exists():
    raise SystemExit("Dataset missing. Run: python prepare_dataset.py")

train_ds = keras.utils.image_dataset_from_directory(
    DATA / "train", image_size=IMG_SIZE, batch_size=BATCH_SIZE,
    label_mode="int", shuffle=True, seed=SEED
)
val_ds = keras.utils.image_dataset_from_directory(
    DATA / "val", image_size=IMG_SIZE, batch_size=BATCH_SIZE,
    label_mode="int", shuffle=False
)
test_ds = keras.utils.image_dataset_from_directory(
    DATA / "test", image_size=IMG_SIZE, batch_size=BATCH_SIZE,
    label_mode="int", shuffle=False
)

class_names = train_ds.class_names
if val_ds.class_names != class_names or test_ds.class_names != class_names:
    raise ValueError("Train/validation/test class folders do not match.")

(DATA / "class_names.json").write_text(json.dumps(class_names, indent=2))
AUTOTUNE = tf.data.AUTOTUNE
train_ds = train_ds.prefetch(AUTOTUNE)
val_ds = val_ds.prefetch(AUTOTUNE)
test_ds = test_ds.prefetch(AUTOTUNE)

num_classes = len(class_names)
augmentation = keras.Sequential([
    layers.RandomFlip("horizontal"),
    layers.RandomRotation(0.08),
    layers.RandomZoom(0.12),
    layers.RandomContrast(0.10),
], name="augmentation")

base = keras.applications.MobileNetV2(
    input_shape=IMG_SIZE + (3,), include_top=False,
    weights="imagenet"
)
base.trainable = False

inputs = keras.Input(shape=IMG_SIZE + (3,), name="leaf_image")
x = augmentation(inputs)
# MobileNetV2 expects pixels scaled to [-1, 1].
x = layers.Rescaling(1.0 / 127.5, offset=-1)(x)
x = base(x, training=False)
x = layers.GlobalAveragePooling2D()(x)
x = layers.Dropout(0.30)(x)
outputs = layers.Dense(num_classes, activation="softmax", name="predictions")(x)
model = keras.Model(inputs, outputs)

model.compile(
    optimizer=keras.optimizers.Adam(learning_rate=1e-3),
    loss="sparse_categorical_crossentropy",
    metrics=["accuracy"]
)

callbacks = [
    keras.callbacks.ModelCheckpoint(
        MODEL_DIR / "agrivision_best.keras",
        monitor="val_accuracy", save_best_only=True
    ),
    keras.callbacks.EarlyStopping(
        monitor="val_loss", patience=4, restore_best_weights=True
    ),
    keras.callbacks.ReduceLROnPlateau(
        monitor="val_loss", factor=0.3, patience=2, min_lr=1e-7
    )
]

print("\nPhase 1: train classification head")
model.fit(train_ds, validation_data=val_ds, epochs=EPOCHS_HEAD, callbacks=callbacks)

print("\nPhase 2: fine-tune last MobileNetV2 layers")
base.trainable = True
for layer in base.layers[:-30]:
    layer.trainable = False
# Keep BatchNormalization layers frozen for stable fine-tuning.
for layer in base.layers:
    if isinstance(layer, layers.BatchNormalization):
        layer.trainable = False

model.compile(
    optimizer=keras.optimizers.Adam(learning_rate=1e-5),
    loss="sparse_categorical_crossentropy",
    metrics=["accuracy"]
)
model.fit(
    train_ds, validation_data=val_ds,
    epochs=EPOCHS_FINE, callbacks=callbacks
)

best_model = keras.models.load_model(MODEL_DIR / "agrivision_best.keras")
test_loss, test_acc = best_model.evaluate(test_ds, verbose=1)
print(f"\nHeld-out test accuracy: {test_acc:.4f}")
print(f"Held-out test loss: {test_loss:.4f}")

best_model.save(MODEL_DIR / "agrivision_crop_disease.keras")
(MODEL_DIR / "class_names.json").write_text(json.dumps(class_names, indent=2))
print("Saved model and class names in models/")
