# Crop classifier

The model maps one 224 × 224 RGB image to 38 crop and condition combinations. Input pixels are on the 0–255 scale. The model rescales them internally before MobileNetV2 extracts features. Some crops have only one represented condition. For example, soybean has a healthy class only.

## Evaluation

| Split | Images | Phase 3 accuracy |
|---|---:|---:|
| Training | 36,683 | 98.44% |
| Validation | 6,673 | 97.39% |
| Test | 10,948 | 97.30% |

On the same test split, Phase 2 made 356 errors and Phase 3 made 296. Phase 3 macro F1 was 96.42%. Tomato early blight was identified in 142 of 200 examples. Healthy potato was identified in 22 of 32. Controlled leaf images may differ from phone photos. Performance on an independent field dataset has not been measured.

## Decision logic

The scanner flags results below 55%, a gap of less than 15 percentage points between the two leading scores, or disagreement with the user's selected crop. These are review heuristics. Scores are uncalibrated. Selecting a crop filters the ranked list and retains the original scores. A single photo cannot establish a diagnosis.

## Training record

Phase 3 used a Tesla T4, batch size 32, Adam at 0.000003 and eight epochs. The best validation accuracy occurred at epoch 8. Four classes received extra loss weight. See phase3.py for the settings. The CSV numbers epochs from zero. The archived checkpoint and ordered labels should always be used together.
