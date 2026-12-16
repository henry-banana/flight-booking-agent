import random
from collections import defaultdict
from itertools import combinations
from statistics import mean
from typing import Any


def paired_comparisons(rows: list[dict[str, Any]], seed: int) -> list[dict[str, Any]]:
    blocks: dict[tuple[str, int], dict[str, bool]] = defaultdict(dict)
    for row in rows:
        if row["primary"]:
            blocks[row["scenario"], row["repetition"]][row["variant"]] = row[
                "task_success"
            ]
    variants = sorted({variant for results in blocks.values() for variant in results})
    pairs = []
    for left, right in combinations(variants, 2):
        clustered: dict[str, list[int]] = defaultdict(list)
        for (scenario, _), results in blocks.items():
            if left in results and right in results:
                clustered[scenario].append(int(results[left]) - int(results[right]))
        differences = [value for group in clustered.values() for value in group]
        if not differences:
            continue
        interval = None
        clusters = list(clustered.values())
        if len(clusters) >= 3:
            rng = random.Random(seed)
            estimates = sorted(
                mean(
                    value
                    for group in rng.choices(clusters, k=len(clusters))
                    for value in group
                )
                for _ in range(1000)
            )
            interval = [estimates[25], estimates[974]]
        pairs.append(
            {
                "left": left,
                "right": right,
                "paired_n": len(differences),
                "scenario_clusters": len(clusters),
                "mean_task_success_difference": mean(differences),
                "exploratory_95_percent_interval": interval,
            }
        )
    return pairs
