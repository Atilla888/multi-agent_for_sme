"""Near-duplicate check of hand-written test utterances against training data.

Similarity = Jaccard index of character 5-gram sets after normalisation (lower case, Kazakh
letters folded to their Russian-keyboard look-alikes, punctuation removed, spaces collapsed).
Stdlib only. Exit code 1 when any pair reaches the threshold, so it can gate a commit.

    python data/messages/near_duplicates.py --test test_set.jsonl \
        --train data/messages/generated/train.jsonl data/messages/generated/val.jsonl \
        --threshold 0.5 --report near_duplicates.csv

Input files are JSONL with a "text" field, or plain .txt with one utterance per line.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

N = 5
KK_FOLD = str.maketrans("әіңғүұқөһ", "аингуукох")


def normalise(text: str) -> str:
    text = text.lower().translate(KK_FOLD).replace("ё", "е")
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def shingles(text: str, n: int = N) -> frozenset[str]:
    t = f" {normalise(text)} "
    if len(t) <= n:
        return frozenset({t})
    return frozenset(t[i:i + n] for i in range(len(t) - n + 1))


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a and not b:
        return 1.0
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter)


@dataclass(frozen=True)
class Hit:
    test_index: int
    train_index: int
    similarity: float


def find_near_duplicates(test: list[str], train: list[str], threshold: float) -> list[Hit]:
    """Best training match per test utterance, if it reaches the threshold."""
    train_sets = [shingles(t) for t in train]
    index: dict[str, list[int]] = defaultdict(list)
    for i, s in enumerate(train_sets):
        for g in s:
            index[g].append(i)
    hits = []
    for ti, text in enumerate(test):
        a = shingles(text)
        shared: Counter[int] = Counter()
        for g in a:
            shared.update(index.get(g, ()))
        best, best_sim = -1, 0.0
        for j, inter in shared.items():
            # cheap upper bound before the exact value
            if inter / max(len(a), len(train_sets[j])) < threshold:
                continue
            sim = inter / (len(a) + len(train_sets[j]) - inter)
            if sim > best_sim:
                best, best_sim = j, sim
        if best >= 0 and best_sim >= threshold:
            hits.append(Hit(ti, best, round(best_sim, 4)))
    return hits


def read_texts(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if path.suffix == ".jsonl":
        return [json.loads(line)["text"] for line in lines if line.strip()]
    return [line for line in lines if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--test", type=Path, required=True)
    parser.add_argument("--train", type=Path, nargs="+", required=True)
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--report", type=Path, help="CSV of all hits")
    args = parser.parse_args()

    test = read_texts(args.test)
    train = [t for p in args.train for t in read_texts(p)]
    hits = find_near_duplicates(test, train, args.threshold)
    if args.report:
        with args.report.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["test_index", "similarity", "test_text", "train_text"])
            for h in hits:
                w.writerow([h.test_index, h.similarity, test[h.test_index], train[h.train_index]])
    for h in hits[:20]:
        print(f"{h.similarity:.2f}  test[{h.test_index}] {test[h.test_index]!r}\n"
              f"      train   {train[h.train_index]!r}")
    print(f"{len(hits)} of {len(test)} test utterances have a training match with "
          f"5-gram Jaccard >= {args.threshold} (checked against {len(train)} training texts)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
