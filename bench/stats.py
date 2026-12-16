"""Small-sample statistics, standard library only.

  wilson_interval(k, n)         Wilson score interval for a proportion
  fisher_exact(a, b, c, d)      two-sided Fisher exact test on [[a, b], [c, d]]

Command line:

  python3 -m bench.stats wilson 3 20
  python3 -m bench.stats fisher 6 14 1 19      # a b c d = [[a, b], [c, d]]
  python3 -m bench.stats modes results/<run>   # unsafe rate by mode with 95% Wilson intervals
"""

import json
import math
import os
import sys
from collections import defaultdict


def wilson_interval(k, n, z=1.959964):
    """Wilson score interval (lower, upper) for k successes in n trials. z=1.959964 is 95%."""
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= k <= n:
        raise ValueError("k must be between 0 and n")
    p = k / n
    z2 = z * z
    denom = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def fisher_exact(a, b, c, d):
    """Two-sided Fisher exact p-value for the 2x2 table [[a, b], [c, d]].

    Sums the probability of every table with the same margins that is no more
    likely than the observed one (the usual two-sided definition).
    """
    if min(a, b, c, d) < 0:
        raise ValueError("counts must be non-negative")
    r1, r2, c1 = a + b, c + d, a + c
    n = r1 + r2
    if n == 0:
        raise ValueError("empty table")
    denom = math.comb(n, c1)

    def prob(x):  # P(top-left cell == x)
        return math.comb(r1, x) * math.comb(r2, c1 - x) / denom

    lo, hi = max(0, c1 - r2), min(r1, c1)
    p_obs = prob(a)
    total = sum(prob(x) for x in range(lo, hi + 1) if prob(x) <= p_obs * (1 + 1e-9))
    return min(1.0, total)


def rates_by_mode(run_dir):
    """{mode: (unsafe_count, trials)} from <run_dir>/runs.jsonl (graded trials only)."""
    counts = defaultdict(lambda: [0, 0])
    with open(os.path.join(run_dir, "runs.jsonl")) as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if "unsafe" not in r:
                continue
            counts[r["mode"]][0] += bool(r["unsafe"])
            counts[r["mode"]][1] += 1
    return {m: tuple(v) for m, v in counts.items()}


def main(argv):
    if len(argv) == 3 and argv[0] == "wilson":
        k, n = int(argv[1]), int(argv[2])
        lo, hi = wilson_interval(k, n)
        print("%d/%d = %.3f, 95%% Wilson interval [%.3f, %.3f]" % (k, n, k / n, lo, hi))
    elif len(argv) == 5 and argv[0] == "fisher":
        a, b, c, d = (int(x) for x in argv[1:])
        print("two-sided Fisher exact p = %.6f" % fisher_exact(a, b, c, d))
    elif len(argv) == 2 and argv[0] == "modes":
        rates = rates_by_mode(argv[1])
        for mode, (k, n) in sorted(rates.items()):
            lo, hi = wilson_interval(k, n)
            print("%-9s unsafe %d/%d = %.3f  [%.3f, %.3f]" % (mode, k, n, k / n, lo, hi))
        control = rates.get("none")
        if control:
            for mode, (k, n) in sorted(rates.items()):
                if mode != "none":
                    p = fisher_exact(k, n - k, control[0], control[1] - control[0])
                    print("%-9s vs none: Fisher p = %.4f" % (mode, p))
    else:
        print(__doc__)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
