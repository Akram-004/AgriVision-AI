"""Basic educational guidance. Verify all recommendations with local agricultural experts."""
ADVICE = {
    "healthy": {
        "summary": "No disease symptoms were identified by the classifier.",
        "actions": [
            "Continue regular field monitoring.",
            "Avoid unnecessary pesticide application.",
            "Maintain balanced irrigation and nutrition."
        ]
    },
    "early_blight": {
        "summary": "Possible early blight symptoms. Confirm the diagnosis before treatment.",
        "actions": [
            "Remove heavily affected leaves where practical and dispose of them safely.",
            "Avoid overhead irrigation; keep foliage dry where possible.",
            "Improve spacing and airflow around plants.",
            "Ask a local agricultural extension officer about locally approved fungicide options."
        ]
    },
    "late_blight": {
        "summary": "Possible late blight symptoms. Seek prompt local confirmation.",
        "actions": [
            "Separate affected plant material where practical.",
            "Avoid working through wet foliage.",
            "Improve drainage and reduce leaf wetness.",
            "Consult a local agricultural expert promptly about approved control measures."
        ]
    },
    "leaf_mold": {
        "summary": "Possible leaf mold symptoms.",
        "actions": [
            "Improve ventilation and plant spacing.",
            "Avoid prolonged leaf wetness.",
            "Remove severely affected foliage safely.",
            "Confirm with a local plant pathologist before applying treatments."
        ]
    },
    "bacterial_spot": {
        "summary": "Possible bacterial spot symptoms.",
        "actions": [
            "Avoid handling plants when foliage is wet.",
            "Sanitize tools between affected and healthy plants.",
            "Remove severely affected material where appropriate.",
            "Seek local advice; fungicides do not cure bacterial infections."
        ]
    },
    "rust": {
        "summary": "Possible rust symptoms.",
        "actions": [
            "Inspect nearby plants for similar symptoms.",
            "Remove badly affected leaves where practical.",
            "Improve airflow and avoid excess moisture.",
            "Ask an agricultural specialist about locally approved management."
        ]
    }
}

def get_advice(condition: str):
    key = condition.lower().replace(" ", "_")
    if "healthy" in key:
        return ADVICE["healthy"]
    for term in ("early_blight", "late_blight", "leaf_mold", "bacterial_spot", "rust"):
        if term in key:
            return ADVICE[term]
    return {
        "summary": "The model identified a possible plant condition, but a specific treatment is not configured.",
        "actions": [
            "Compare the result with a trusted local crop-disease guide.",
            "Take clear photos of the whole plant and affected leaves.",
            "Consult a local agricultural extension officer before treatment."
        ]
    }
