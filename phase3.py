"""Fine-tune a local Phase 2 checkpoint. Run from the repository root."""
import json
from pathlib import Path
from datetime import datetime
import tensorflow as tf
from tensorflow import keras

root = Path('models')
names = json.loads((root/'class_names.json').read_text())
out = root/datetime.now().strftime('Phase3_%Y%m%d_%H%M%S')
out.mkdir()
(out/'class_names.json').write_text(json.dumps(names,indent=2))
def dataset(split):
    return keras.utils.image_dataset_from_directory(
        Path('data/plantvillage')/split, image_size=(224,224), batch_size=32,
        class_names=names, label_mode='int', shuffle=split=='train', seed=42
    ).prefetch(tf.data.AUTOTUNE)
train, val = dataset('train'), dataset('val')
model = keras.models.load_model(root/'agrivision_crop_disease.keras',compile=False)
for layer in model.get_layer('mobilenetv2_1.00_224').layers:
    if isinstance(layer,keras.layers.BatchNormalization):
        layer.trainable=False
model.compile(optimizer=keras.optimizers.Adam(3e-6),
              loss='sparse_categorical_crossentropy', metrics=['accuracy'])
priority={'Tomato___Early_blight':1.30,'Tomato___Tomato_mosaic_virus':1.25,
          'Tomato___Septoria_leaf_spot':1.15,'Potato___healthy':1.15}
weights={i:priority.get(name,1.0) for i,name in enumerate(names)}
cb=keras.callbacks
model.fit(train,validation_data=val,epochs=8,shuffle=False,class_weight=weights,callbacks=[
    cb.ModelCheckpoint(str(out/'epoch_{epoch:02d}.keras')),
    cb.ModelCheckpoint(str(out/'best_phase3.keras'),monitor='val_accuracy',mode='max',save_best_only=True),
    cb.EarlyStopping(monitor='val_accuracy',mode='max',patience=3,restore_best_weights=True),
    cb.ReduceLROnPlateau(monitor='val_loss',factor=0.5,patience=2,min_lr=1e-7),
    cb.CSVLogger(str(out/'training_history.csv'))])
