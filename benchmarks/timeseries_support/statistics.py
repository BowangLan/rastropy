"""Fixed twelve-round paired bootstrap. Standard library only; no measurements."""

import itertools
import random
from fractions import Fraction

SEED, ROUNDS, RESAMPLES = 20261209, 12, 2000
ROLES = ("A1", "A2", "R")


def orders():
    warmup = list(ROLES)
    random.Random(SEED ^ 0x5741524D).shuffle(warmup)
    balanced = list(itertools.permutations(ROLES)) * 2
    random.Random(SEED).shuffle(balanced)
    return warmup, [list(row) for row in balanced]


def schedule():
    warmup, rounds = orders()
    rows = [("preflight", 0, i, role) for i, role in enumerate(ROLES)]
    rows += [("warmup", 0, i, role) for i, role in enumerate(warmup)]
    rows += [
        ("timed", r, i, role) for r, order in enumerate(rounds) for i, role in enumerate(order)
    ]
    return rows


def bootstrap_indices():
    rng = random.Random(SEED ^ 0x424F4F54)
    return [[rng.randrange(ROUNDS) for _ in range(ROUNDS)] for _ in range(RESAMPLES)]


def median(values):
    """Never route an even-sized integer median through binary64."""
    values = sorted(values)
    n = len(values)
    assert n
    return Fraction(values[n // 2]) if n % 2 else Fraction(values[n // 2 - 1] + values[n // 2], 2)


def linear_quantile(values, probability):
    values = sorted(values)
    position = (len(values) - 1) * probability
    lo = position.numerator // position.denominator
    fraction = position - lo
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + fraction * (values[hi] - values[lo])


def rational(value):
    return {"numerator": value.numerator, "denominator": value.denominator}


def summarize(samples):
    assert set(samples) == set(ROLES)
    assert all(
        len(samples[r]) == ROUNDS and all(type(v) is int and v > 0 for v in samples[r])
        for r in ROLES
    )
    centers = {r: median(samples[r]) for r in ROLES}
    speed_point, aa_point = centers["A1"] / centers["R"], centers["A1"] / centers["A2"]
    draws = bootstrap_indices()
    speed, aa = [], []
    for indices in draws:
        m = {r: median([samples[r][i] for i in indices]) for r in ROLES}
        speed.append(m["A1"] / m["R"])
        aa.append(m["A1"] / m["A2"])
    probabilities = (Fraction(1, 40), Fraction(39, 40))
    speed_ci = [linear_quantile(speed, p) for p in probabilities]
    aa_ci = [linear_quantile(aa, p) for p in probabilities]
    aa_pass = Fraction(19, 20) <= aa_ci[0] <= aa_ci[1] <= Fraction(21, 20)
    speed_pass = speed_ci[0] >= 100
    verdict = (
        "inconclusive_AA"
        if not aa_pass
        else "faster"
        if speed_ci[0] > 1
        else "slower"
        if speed_ci[1] < 1
        else "inconclusive_effect"
    )
    return {
        "method": "paired twelve-round ratio-of-medians bootstrap; exact Fraction "
        "even medians and linear quantiles; 2000 iid ordered round resamples",
        "seed": SEED,
        "rounds": ROUNDS,
        "resamples": RESAMPLES,
        "bootstrap_seed_xor": 0x424F4F54,
        "bootstrap_indices": draws,
        "raw_samples_ns": samples,
        "medians_ns_exact": {r: rational(v) for r, v in centers.items()},
        "ratio_exact": rational(speed_point),
        "AA_ratio_exact": rational(aa_point),
        "ratio_of_medians": float(speed_point),
        "AA_ratio_of_medians": float(aa_point),
        "paired_speed_CI95_exact": [rational(v) for v in speed_ci],
        "paired_AA_CI95_exact": [rational(v) for v in aa_ci],
        "paired_speed_CI95": [float(v) for v in speed_ci],
        "paired_AA_CI95": [float(v) for v in aa_ci],
        "entire_AA_CI95_inside_095_105": aa_pass,
        "speed_CI95_lower_at_least_100": speed_pass,
        "qualified_100x_on_this_boundary": aa_pass and speed_pass,
        "performance_verdict": verdict,
        "no_outlier_removal_or_sample_selection": True,
        "selected_ten_project_votes": 0,
        "population_coverage_claim": False,
    }
