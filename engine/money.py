"""Risk in money: a simplified FAIR-style estimate of yearly loss from the AI risks in the register.

Assumptions live in knowledge/fair.yaml and can be replaced per company (quantification: in the company
file). The simulation is seeded with the company's file name, so the same inputs always give the same figures.
Limits: risks are treated as independent, and the ranges are assumptions, not loss data.
"""
import hashlib
import math
import random

from .assess import MAX_REDUCTION


def pert_mean(lo, ml, hi):
    return (lo + 4 * ml + hi) / 6


def pert(rng, lo, ml, hi):
    """A draw from a beta-PERT distribution: the usual FAIR way to turn lowest / most likely / highest into a range."""
    if hi <= lo:
        return lo
    a = 1 + 4 * (ml - lo) / (hi - lo)
    b = 1 + 4 * (hi - ml) / (hi - lo)
    return lo + rng.betavariate(a, b) * (hi - lo)


def poisson(rng, lam):
    """How many events happen in one year at rate lam (Knuth's method; rates here stay small)."""
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def settings(company, knowledge):
    base = knowledge["fair"]
    own = company.get("quantification") or {}
    staff = company["company"].get("employees")
    size = float(own.get("size_factor") or (min(5.0, max(0.2, (staff / 1000) ** 0.5)) if staff else 1.0))
    freq = {int(k): v for k, v in (own.get("events_per_year") or base["events_per_year"]).items()}
    loss = {int(k): [x * size for x in v] for k, v in (own.get("loss_per_event") or base["loss_per_event"]).items()}
    return {"currency": own.get("currency", base["currency"]), "size_factor": size, "years": int(base["years_simulated"]),
            "freq": freq, "loss": loss, "basis": base["basis"], "own": bool(own)}


def of(a):
    """The estimate for an assessment, worked out once and kept on it."""
    if "money" not in a:
        a["money"] = quantify(a)
    return a["money"]


def quantify(a, max_reduction=MAX_REDUCTION):
    """Yearly loss before and after controls, per risk and in total, and what fixing each finding is worth."""
    s = settings(a["company"], a["knowledge"])
    scores = {c["id"]: c["score"] for c in a["controls"] if c["applies"]}
    rows = []
    for r in a["risks"]:
        freq, loss = s["freq"][r["likelihood"]], s["loss"][r["impact"]]
        cut = 1 - max_reduction * r["effect"]
        before = pert_mean(*freq) * pert_mean(*loss)
        rows.append({"id": r["id"], "title": r["title"], "system": r["system"], "rating": r["rating"], "freq": freq, "loss": loss,
                     "cut": cut, "before": before, "after": before * cut})

    rng = random.Random(int(hashlib.sha256(a["company"]["slug"].encode()).hexdigest()[:12], 16))
    years = []
    for _ in range(s["years"]):
        total = 0.0
        for x in rows:
            for _ in range(poisson(rng, pert(rng, *x["freq"]) * x["cut"])):
                total += pert(rng, *x["loss"])
        years.append(total)
    years.sort()

    def pct(p):
        return years[min(len(years) - 1, int(p * len(years)))]

    # What fully implementing each finding's control would take off the average yearly loss (exact, not simulated).
    worth = []
    for f in a["findings"]:
        if f["status"] not in ("Open", "In progress"):
            continue
        gain = 0.0
        for r, x in zip(a["risks"], rows):
            if f["control"] in r["needed"]:
                new = sum(1.0 if i == f["control"] else scores[i] for i in r["needed"]) / len(r["needed"])
                gain += x["before"] * max_reduction * (new - r["effect"])
        if gain > 0:
            worth.append({"finding": f["id"], "title": f["title"], "owner": f["owner"], "severity": f["severity"], "gain": gain})
    worth.sort(key=lambda w: (-w["gain"], w["finding"]))
    return {**s, "risks": sorted(rows, key=lambda x: (-x["after"], x["id"])), "before": sum(x["before"] for x in rows),
            "after": sum(x["after"] for x in rows), "median": pct(0.5), "p90": pct(0.9), "p95": pct(0.95), "p99": pct(0.99),
            "chance_none": sum(y == 0 for y in years) / len(years), "worth": worth}


def money(value, currency):
    """Two significant figures: the inputs are ranges, so more digits would be false precision."""
    if value <= 0:
        return f"{currency} 0"
    rounded = float(f"{value:.2g}")
    for unit, size in (("bn", 1e9), ("m", 1e6), ("k", 1e3)):
        if rounded >= size:
            return f"{currency} {rounded / size:g}{unit}"
    return f"{currency} {rounded:,.0f}"
