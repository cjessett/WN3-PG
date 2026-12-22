"""Fixed-size shortlists and sensitivity to individual positive test dates."""

from math import isclose
from statistics import mean


def shortlist(result, size=24):
    """Bounds on hits when a tied group crosses the selection boundary."""
    ranks = result["event_ranks"].values()
    hits = sum(hi <= size for lo, hi in ranks)
    split = [(lo, hi) for lo, hi in ranks if lo <= size < hi]
    if not split:
        return hits, hits
    lo, hi = split[0]
    return hits + max(0, len(split) - (hi - size)), hits + min(len(split), size - lo + 1)


def contributions(result):
    """Per-event fraction of negative dates outranked, counting ties as half."""
    ranks = result["event_ranks"]
    negatives = result["n"] - len(ranks)
    values = {}
    for day, (lo, hi) in ranks.items():
        above = sum(b < lo for a, b in ranks.values())
        tied = sum((a, b) == (lo, hi) for a, b in ranks.values())
        losses = lo - 1 - above + (hi - lo + 1 - tied) / 2
        values[day] = 1 - losses / negatives
    auc = result.get("triangle_auc", result.get("free_auc"))
    if not isclose(mean(values.values()), auc, abs_tol=1e-10):
        raise ValueError("Ranks do not reproduce AUC")
    return values


def paired_range(reference, candidate):
    """Omit each positive once, holding the models and all negatives fixed."""
    a, b = contributions(reference), contributions(candidate)
    if a.keys() != b.keys() or reference["n"] != candidate["n"] or len(a) < 2:
        raise ValueError("Need at least two matched events")
    deltas = [b[d] - a[d] for d in a]
    estimates = [(sum(deltas) - x) / (len(deltas) - 1) for x in deltas]
    return min(estimates), max(estimates)
