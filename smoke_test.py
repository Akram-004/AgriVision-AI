"""Check the shipped classifier through FastAPI without a MySQL or SMTP connection."""
from pathlib import Path
import json
from fastapi.testclient import TestClient
from api.main import app

root = Path(__file__).resolve().parent
labels = json.loads((root/'models/class_names.json').read_text())
image = (root/'frontend/assets/tomato1.jpg').read_bytes()

with TestClient(app) as client:
    health = client.get('/health').json()
    assert health['model_loaded'] and health['classes'] == len(labels) == 38, health

    def scan(crop):
        response = client.post('/predict', files={'file': ('sample.jpg', image, 'image/jpeg')},
                               data={'crop': crop})
        response.raise_for_status()
        return response.json()

    result = scan('Auto')
    print('Sample prediction:', result['predicted_class'], result['confidence'])
    assert result['predicted_class'] in labels
    assert len(result['top_predictions']) == 3
    assert 0 <= result['confidence'] <= 100
    other = 'Apple' if result['crop'] != 'Apple' else 'Tomato'
    filtered = scan(other)
    assert filtered['crop_mismatch'] and filtered['status'] == 'low_confidence'
    assert filtered['crop'] == other
    assert filtered['overall_predictions'][0]['label'] == result['predicted_class']
    assert client.post('/predict', files={'file': ('broken.jpg', b'bad', 'image/jpeg')}).status_code == 400
    print('PASS: model loading, automatic scan, crop mismatch and invalid upload.')
