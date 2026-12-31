"""Simple, evidence-driven IaC tool-selection scorecard. Scores are illustrative."""
WEIGHTS = {
    "coverage": 20,
    "security": 15,
    "recovery": 15,
    "testing": 15,
    "maintainability": 10,
    "ecosystem": 10,
    "cost": 10,
    "portability": 5,
}

def weighted_score(scores, weights=WEIGHTS):
    if not isinstance(scores, dict) or not isinstance(weights, dict):
        raise ValueError("Scores and weights must be dictionaries")
    if any(type(w) not in (int, float) or not 0 <= w <= 100 for w in weights.values()):
        raise ValueError("Weights must be numbers between 0 and 100")
    if not weights or sum(weights.values()) != 100:
        raise ValueError("Weights must sum to 100")
    if set(scores) != set(weights):
        raise ValueError("Every criterion needs exactly one score")
    if any(type(s) not in (int, float) or not 1 <= s <= 5 for s in scores.values()):
        raise ValueError("Scores must be numbers from 1 to 5")
    return round(sum(scores[k] * weights[k] for k in weights) / 100, 2)

if __name__ == "__main__":
    examples = {
        "Profile A - hypothetical multi-cloud engine": [5, 4, 4, 4, 4, 5, 4, 4],
        "Profile B - hypothetical AWS-native engine": [4, 5, 4, 4, 4, 4, 5, 2],
        "Profile C - hypothetical configuration engine": [2, 4, 4, 4, 5, 4, 5, 3],
    }
    for label, values in examples.items():
        print(f"{label}: {weighted_score(dict(zip(WEIGHTS, values))):.2f}/5")
