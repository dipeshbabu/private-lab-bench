"""Report aggregate deviations on a fixed, public synthetic roster."""

import json
from statistics import fmean

from privatelabbench.privacy.formal import PrivacyBudget
from privatelabbench.privacy.subject_metrics import SubjectMetric


def main():
    rows = [(str(i), 0.0, (i % 2) * 0.5) for i in range(100)]
    curve = []
    for epsilon in (0.125, 0.5, 2.0):
        query = SubjectMetric("mae", 100, epsilon, 1, 1.0)
        errors = []
        for _ in range(25):
            released = query.release(rows, budget=PrivacyBudget(epsilon))
            errors.append(abs(released["value"] - 0.25))
        curve.append({"epsilon": epsilon, "mean_absolute_deviation": fmean(errors)})
    print(json.dumps({"synthetic": True, "replicates": 25, "curve": curve}))


if __name__ == "__main__":
    main()
