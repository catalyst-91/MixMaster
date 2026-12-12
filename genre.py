"""Conservative genre classification from labelled examples in the local library."""
import json
import math
import statistics
from collections import defaultdict


def classify(vector, labelled):
    groups = defaultdict(list)
    for genre, encoded in labelled:
        try:
            example = json.loads(encoded)
            if len(example) == len(vector) and all(math.isfinite(value) for value in example):
                groups[genre].append(example)
        except (ValueError, TypeError):
            continue
    groups = {label: examples for label, examples in groups.items() if len(examples) >= 2}
    if len(groups) < 2:
        return None
    samples = [sample for examples in groups.values() for sample in examples]
    scales = [max(.05, statistics.pstdev(dimension)) for dimension in zip(*samples)]

    def distance(example):
        return math.sqrt(sum(((a - b) / scale) ** 2 for a, b, scale in zip(vector, example, scales)) / len(vector))

    scores = sorted((statistics.mean(sorted(map(distance, samples))[:2]), label)
                    for label, samples in groups.items())
    best, label = scores[0]
    runner_up, _ = scores[1]
    return label if best <= 2 and best < .8 * runner_up else None
