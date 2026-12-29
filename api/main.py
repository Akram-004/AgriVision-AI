"""AgriVision scanner. All confidence scores use the original 38-way output."""
import json
import os
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from threading import Lock

import numpy as np
import tensorflow as tf
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image

from .advice import get_advice

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = Path(os.getenv("AGRIVISION_MODEL", ROOT / "models/agrivision_crop_disease.keras"))
LABEL_PATH = Path(os.getenv("AGRIVISION_LABELS", ROOT / "models/class_names.json"))
IMAGE_SIZE = (224, 224)
MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 24_000_000
CONFIDENCE_THRESHOLD = 0.55
MIN_MARGIN = 0.15  # Review heuristic, not a calibrated confidence interval.
model = None
class_names = []
inference_lock = Lock()


def crop_name(label):
    raw = label.split("___", 1)[0].replace("_", " ").strip()
    return raw.split(" (", 1)[0].split(",", 1)[0].strip()


def condition_name(label):
    return label.split("___", 1)[1].replace("_", " ").strip()


def load_artifacts():
    global model, class_names
    if not MODEL_PATH.is_file() or not LABEL_PATH.is_file():
        print("Missing model or class_names.json in models/")
        return
    names = json.loads(LABEL_PATH.read_text(encoding="utf-8-sig"))
    if (not isinstance(names, list) or len(names) != 38 or
            not all(isinstance(n, str) and "___" in n for n in names) or
            len(set(names)) != 38):
        raise RuntimeError("Expected the 38 unique labels exported with the model.")
    loaded = tf.keras.models.load_model(MODEL_PATH, compile=False)
    if loaded.output_shape[-1] != len(names) or tuple(loaded.input_shape[1:]) != (224, 224, 3):
        raise RuntimeError("Model dimensions do not match the AgriVision checkpoint.")
    model, class_names = loaded, names


@asynccontextmanager
async def lifespan(app):
    load_artifacts()
    yield


app = FastAPI(title="AgriVision AI API", version="4.2", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8001", "http://localhost:8001"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {"message": "AgriVision AI API is running", "model_loaded": model is not None}


@app.get("/health")
def health():
    return {"status": "ok" if model is not None else "missing_artifacts",
            "model_loaded": model is not None, "classes": len(class_names),
            "crop_context": True, "version": app.version}


def prepare(content):
    # Training used image_dataset_from_directory with RGB, bilinear resizing
    # and a Rescaling layer INSIDE the model. Preserve the 0..255 input range.
    try:
        with Image.open(BytesIO(content)) as im:
            if im.format not in {"JPEG", "PNG", "WEBP"}:
                raise HTTPException(415, "Choose a JPEG, PNG or WebP photo.")
            if im.width * im.height > MAX_PIXELS:
                raise HTTPException(413, "Resize the image to 24 megapixels or smaller.")
            if im.format == "WEBP":
                pixels = tf.convert_to_tensor(np.asarray(im.convert("RGB")))
            else:
                pixels = tf.io.decode_image(content, channels=3, expand_animations=False)
        resized = tf.image.resize(pixels, IMAGE_SIZE, method="bilinear")
        return tf.expand_dims(resized, 0)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError,
            tf.errors.InvalidArgumentError) as exc:
        raise HTTPException(400, "Could not read the photo. Try a different image.") from exc


def rank(probs, requested="Auto"):
    probs = np.asarray(probs, dtype=float)
    if (probs.shape != (len(class_names),) or not np.isfinite(probs).all()
            or (probs < 0).any() or not np.isclose(probs.sum(), 1, atol=0.001)):
        raise HTTPException(500, "Invalid model scores.")
    order = np.argsort(-probs, kind="stable").tolist()
    requested = requested.strip().casefold()
    auto = requested in ("", "auto", "auto-detect")
    eligible = order if auto else [
        i for i in order if crop_name(class_names[i]).casefold() == requested
    ]
    if not eligible:
        raise HTTPException(422, "Crop not supported. Choose a listed crop or Auto-detect.")

    def item(i):
        return {"label": class_names[i], "confidence": round(float(probs[i]) * 100, 2)}

    best = eligible[0]
    winner = order[0]
    label = class_names[best]
    crop = crop_name(label)
    condition = condition_name(label)
    conflict = best != winner
    gap = float(probs[winner] - probs[order[1]])
    reasons = []
    if conflict:
        top = class_names[winner]
        reasons.append(f"Crop mismatch. You selected {crop}, but the model ranked "
                       f"{crop_name(top)} ({condition_name(top)}) first at {probs[winner]:.1%}. "
                       "The selected crop's closest match is tentative.")
    if probs[best] < CONFIDENCE_THRESHOLD:
        reasons.append("Low score for the displayed match.")
    if gap < MIN_MARGIN:
        reasons.append("The two highest overall scores are close.")
    if reasons:
        advice = {"summary": "No reliable diagnosis from this photo.",
                  "actions": ["Check the crop selection and photograph one whole leaf in daylight.",
                              "Confirm the condition with an agricultural adviser before treatment."]}
    else:
        advice = get_advice(condition)
    return {
        "status": "low_confidence" if reasons else "prediction",
        "crop": crop, "condition": condition, "predicted_class": label,
        "confidence": item(best)["confidence"],
        "selected_crop": None if auto else crop,
        "crop_mismatch": conflict,
        "top_predictions": [item(i) for i in eligible[:3]],
        "overall_predictions": [item(i) for i in order[:3]],
        "advice": advice,
        "message": " ".join(reasons) or "Model prediction. Confirm the result before treatment.",
        "disclaimer": "Educational reference only. Scores are not a confirmed diagnosis.",
    }


@app.post("/predict")
def predict(file: UploadFile = File(...), crop: str = Form("Auto")):
    if model is None:
        raise HTTPException(503, "Model unavailable. Check the models folder and restart.")
    if file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(415, "Upload a JPG, PNG or WebP image.")
    content = file.file.read(MAX_BYTES + 1)
    if not content or len(content) > MAX_BYTES:
        raise HTTPException(413, "Image is empty or exceeds 8 MB.")
    with inference_lock:
        batch = prepare(content)
        scores = model(batch, training=False).numpy()[0]
    return rank(scores, crop)
