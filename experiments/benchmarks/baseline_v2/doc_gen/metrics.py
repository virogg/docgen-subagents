"""Version-2 composite and artifact selection. Composite retains the legacy 0–5 scale."""
import math


def calculate_composite_score(md_to_code, code_to_md, dus):
    scores = (md_to_code, code_to_md, dus)
    if any(s is None for s in scores):
        return None
    if any(not math.isfinite(s) or not 0 <= s <= 1 for s in scores):
        raise ValueError('Scores must be finite values in [0, 1]')
    return (5 / 3) * sum(scores)


def select_best_artifact(artifacts):
    """First valid artifact wins ties, including zero. Failed evaluations never win."""
    valid = [a for a in artifacts if a.get('status') == 'ok' and a.get('path')
             and a.get('composite_score') is not None
             and math.isfinite(a['composite_score']) and 0 <= a['composite_score'] <= 5]
    return max(valid, key=lambda a: a['composite_score']) if valid else None
