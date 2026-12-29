# AgriVision AI

A local academic project for identifying leaf conditions across 14 crops and 38 PlantVillage classes. The web app includes email verification, crop guides, scanner history, report downloads, weather and a multilingual interface.

## Explore the project

![Tomato guide in the AgriVision web app](docs/tomato.jpg)

## Phase 3 results

The MobileNetV2 checkpoint classified 10,652 of 10,948 test images correctly (97.30%). Validation accuracy reached 97.39% at epoch 8. Tomato early blight recall was 71%. These results come from the author's Colab run. Field performance remains unverified. Treat predictions as educational and confirm possible disease with an agricultural specialist.

![Phase 3 training and validation curves](reports/accuracy_loss_graph.png)

| Component | Implementation |
|---|---|
| [Scanner API](api/main.py) | FastAPI, Keras and MobileNetV2 with 224 × 224 RGB input |
| [Web app](frontend/) | JavaScript, HTML and CSS with language and theme controls |
| [Account service](auth_backend/) | Email verification, sessions and MySQL |
| [Phase 3](phase3.py) | Targeted class weighting, learning rate scheduling and checkpointing |

The [model and ordered labels](models/) ship together. No retraining is needed. [Confusion matrix](reports/confusion_matrix.png) · [Per-class scores](reports/classification_report.csv) · [Training history](reports/training_history.csv)

The source includes a reconstruction of the Phase 3 Colab training steps. The original private notebook, credentials, database contents and raw training images are excluded.

## Quick model demo

Use Python 3.12 from the repository root. This test sends a local sample image through the real API in memory. It checks all 38 labels are loaded, tests a mismatched crop, and checks rejection of damaged images. No account or database is required.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe smoke_test.py
```

## Full Windows setup

Use Python 3.11 or 3.12 and MySQL. In MySQL Workbench run schema.sql then upgrade.sql once for a fresh database. Use a dedicated MySQL application user with SELECT, INSERT, UPDATE and DELETE on agrivision_auth. Copy .env.example to .env and set DB_USER and DB_PASSWORD locally. Never commit .env.

Run these PowerShell commands from the project root. Skip the two model environment setup lines if you already ran the quick demo.

```powershell
python -m venv .authvenv
.\.authvenv\Scripts\python.exe -m pip install -r requirements-auth.txt
.\.authvenv\Scripts\python.exe configure.py
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

The configuration prompt generates an OTP secret and accepts a Gmail sender and app password for email codes. Check http://127.0.0.1:8000/health for model_loaded true and 38 classes. In a second terminal at the project root run `.\start.cmd` and open http://127.0.0.1:8001. Choose live scanner mode. Selecting a crop retains original model scores and flags disagreement with the overall prediction.

## Training and tests

Train in a separate copy after moving the bundled weights and labels out of its models folder. In the model environment run prepare_dataset.py, then train.py for the initial training and fine-tuning stages. Run phase3.py on the Phase 2 checkpoint for the additional weighted fine-tuning used in Colab. This script reconstructs the training settings. [PlantVillage source](https://huggingface.co/datasets/mohanty/PlantVillage) · [Model notes](docs/model.md)

New splits, library versions and randomness can change results. Keep the labels paired with their own model.

Run `.\.authvenv\Scripts\python.exe -m unittest discover -s tests` for account tests with mocked services.

## Verify the scanner

Open http://127.0.0.1:8000/docs and try POST /predict with a known leaf image and crop set to Auto. The response contains ranked predictions and a model score. Repeat with a different crop to check the mismatch warning. Use the web app to test PDF export and scan history.

## Assets

See Photo-credits.txt and frontend/assets/OFL.txt. Images retain their original terms, including noncommercial restrictions. Review rights before public redistribution.
