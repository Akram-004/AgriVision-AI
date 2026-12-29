"""
Downloads PlantVillage from Hugging Face and writes train/val/test folders.
Run: python prepare_dataset.py
"""
from pathlib import Path
from datasets import load_dataset
from PIL import Image
import json
import re

OUT = Path("data/plantvillage")
SEED = 42

def safe_name(name):
    # Preserve the crop___condition convention; replace unsafe path characters.
    if not name or name in (".", ".."):
        raise ValueError("Invalid class label")
    return re.sub(r'[\\\x00/:*?"<>|]', "_", name)

def write_split(split, split_name, label_names):
    count = 0
    for index, row in enumerate(split):
        label_id = int(row["label"])
        class_name = safe_name(label_names[label_id])
        target_dir = OUT / split_name / class_name
        target_dir.mkdir(parents=True, exist_ok=True)
        image = row["image"].convert("RGB")
        image.save(target_dir / f"{split_name}_{index:06d}.jpg", quality=95)
        count += 1
    print(f"{split_name}: saved {count} images")

def main():
    print("Downloading PlantVillage (color) dataset...")
    ds = load_dataset("mohanty/PlantVillage", "color")
    label_names = ds["train"].features["label"].names

    # Keep the dataset's supplied test split untouched. Split only its train set.
    split = ds["train"].train_test_split(test_size=0.15, seed=SEED, stratify_by_column="label")
    write_split(split["train"], "train", label_names)
    write_split(split["test"], "val", label_names)
    write_split(ds["test"], "test", label_names)

    class_names = sorted([safe_name(x) for x in label_names])
    (OUT / "class_names.json").write_text(json.dumps(class_names, indent=2))
    print(f"Classes: {len(class_names)}")
    print(f"Dataset ready at: {OUT.resolve()}")

if __name__ == "__main__":
    main()
