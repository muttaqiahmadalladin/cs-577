"""Exploratory checks specified in docs/SENSITIVITY.md. No model calls."""

from collections import Counter
from itertools import groupby, permutations
from paper_graph import choice, margins, pairing, SUBSETS

SCALES = (0, 1, 2, 5, 10, 20)
EPS = 1e-9


def pairing_bounds(reasons, full, relations=True):
    """Exact extrema over 6^8 assignments. Weights move only within one side and aspect."""
    low, high = [], []
    for r, g, edges in zip(reasons, full, pairing().values()):
        attacks = [round(x - y, 8) for x, y in zip(r[:3], g[:3])]
        weights = g[3:] if relations else [0] * 3

        def best(order):
            return max(
                sum(r[j] - order[j] for j in s)
                - sum(w for (a, b), w in zip(edges, weights) if a in s and b in s)
                for s in SUBSETS
            )

        options = list(map(best, permutations(attacks)))
        low.append(min(options))
        high.append(max(options))

    def score(values):
        return sum(max(0, v) for v in values) if max(values) > 0 else max(values)

    # Each side is monotone in its four optima. The low and high endpoints
    # per group can be realized independently, including when all are negative.
    left = score(low[::2]) - score(high[1::2])
    right = score(high[::2]) - score(low[1::2])
    a, b = margins(full if relations else [g[:3] + [0] * 3 for g in full])
    if not left - EPS <= a - b <= right + EPS or abs(a - b) <= EPS:
        raise ValueError("Identity permutation or unique winner missing")
    worst = left if a > b else -right
    return dict(
        min_gap=round(left, 9),
        max_gap=round(right, 9),
        status="stable" if worst > EPS else ("flip" if worst < -EPS else "boundary"),
    )


def ablate(reasons, full):
    """Vary the penalty multiplier, holding all scores and the rule list fixed."""

    def solve(groups, factor, fallback):
        a, b = margins([g[:3] + [factor * x for x in g[3:]] for g in groups])
        tied = abs(a - b) <= EPS
        return dict(
            winner=fallback if tied else ("A" if a > b else "B"),
            gap=round(abs(a - b), 10),
            tie=tied,
        )

    without = [g[:3] + [0] * 3 for g in full]
    baseline = choice(without)
    # Charge only for simultaneously active positive margins on the winning
    # side. If none are positive, one singleton suffices, at no pair cost.
    cost = sum(
        w
        for idx, (g, edges) in enumerate(zip(full, pairing().values()))
        if "AB"[idx % 2] == baseline
        for (j, k), w in zip(edges, g[3:])
        if g[j] > 0 and g[k] > 0
    )
    scans = {str(x): solve(full, x, baseline) for x in SCALES}
    for factor in SCALES:
        s = scans[str(factor)]
        s["certified"] = scans["0"]["gap"] > factor * cost + EPS
        if s["certified"] and (s["winner"] != baseline or s["tie"]):
            raise ValueError("Strict stability bound violated")
    only = [r[:3] + g[3:] for r, g in zip(reasons, full)]
    return dict(
        cost=round(cost, 10),
        scales=scans,
        reasons_rel=solve(only, 1, choice(reasons)),
        matching={k: pairing_bounds(reasons, full, k == "all") for k in ("rr", "all")},
    )


def summarize_graph(rows, raw, pred, compare):
    """Include losses and gains in the same units as the stage-by-stage comparisons."""

    def contrast(new, old):
        c = compare(rows, new, old)
        c["lost"] = sum(old[r["id"]] == r["professor"] != new[r["id"]] for r in rows)
        c["gained"] = c["hits"] - c["base_hits"] + c["lost"]
        return c

    def summarize(items, previous):
        z = {i: r["winner"] for i, r in items.items()}
        return (
            dict(
                contrast(z, previous),
                ties=sum(x["tie"] for x in items.values()),
                certified=sum(x.get("certified", False) for x in items.values()),
            ),
            z,
        )

    scales = {}
    for scale in map(str, SCALES):
        scales[scale], z = summarize({i: r["scales"][scale] for i, r in raw.items()}, pred["rr"])
        if scale in ("0", "1") and z != pred[{"0": "rr", "1": "all"}[scale]]:
            raise ValueError("Original graph comparison changed")
        if scale not in ("0", "1"):
            pred["scale" + scale] = z
    rel, pred["reasons_rel"] = summarize(
        {i: r["reasons_rel"] for i, r in raw.items()}, pred["reasons"]
    )
    matching = {}
    for mode in ("rr", "all"):
        counts = Counter(d["matching"][mode]["status"] for d in raw.values())
        matching[mode] = {k: counts[k] for k in ("stable", "flip", "boundary")}
        before = pred["reasons" if mode == "rr" else "reasons_rel"]
        matching[mode]["stable_among_changes"] = sum(
            raw[i]["matching"][mode]["status"] == "stable" and before[i] != pred[mode][i]
            for i in raw
        )
        matching[mode]["correct_flippable"] = sum(
            raw[r["id"]]["matching"][mode]["status"] == "flip"
            and pred[mode][r["id"]] == r["professor"]
            for r in rows
        )
    del rel["certified"]
    return dict(
        matching=matching,
        scales=scales,
        relations_without_rebuttals=rel,
        rebuttals_without_relations=contrast(pred["rr"], pred["reasons"]),
        rebuttals_with_relations=contrast(pred["all"], pred["reasons_rel"]),
        details=raw,
    )


def attribution(original):
    """Costs under a free per-turn choice, best global bijection, and key constraint."""
    detail = {}
    for r in original:
        seg = r["segments"]
        groups = [list(g) for _, g in groupby(seg, key=lambda t: t[0])]
        if len(groups) != 6 or [g[-1][:2] for g in groups] != r["ends"]:
            raise ValueError("Cannot recover six turn boundaries")
        mixed = local = 0
        for turn in groups:
            counts = Counter()
            for _, s, n in turn:
                counts[s] += n
            mixed += len(counts) > 1
            local += sum(counts.values()) - max(counts.values())
        words = sum(t[2] for t in seg)
        row = dict(words=words, mixed=mixed, local=local)
        ids = {s for _, s, _ in seg}
        if len(ids) == 2:
            (prof,) = [s for s in ids if r["education"][s] == "Professor"]
            fixed = sum(n for c, s, n in seg if (c == r["label"]) != (s == prof))
            row.update(
                fixed=fixed,
                best=min(fixed, words - fixed),
                key_costlier=fixed > words - fixed,
                tie=fixed == words - fixed,
                kept=len(set(map(tuple, r["ends"]))) == 2
                and len(set(dict(r["ends"]).values())) == 2,
            )
        detail[r["id"]] = row
    allrows = list(detail.values())

    def total(sub):
        return dict(
            n=len(sub),
            words=sum(r["words"] for r in sub),
            mixed=sum(r["mixed"] for r in sub),
            any_mixed=sum(r["mixed"] > 0 for r in sub),
            local=sum(r["local"] for r in sub),
            **(
                {k: sum(r[k] for r in sub) for k in ("best", "fixed", "key_costlier", "tie")}
                if all("best" in r for r in sub)
                else {}
            ),
            any_best=(
                sum(r.get("best", 0) > 0 for r in sub) if all("best" in r for r in sub) else None
            )
        )

    return dict(
        all=total(allrows),
        dyads=total([r for r in allrows if "best" in r]),
        kept_dyads=total([r for r in allrows if r.get("kept")]),
        details=detail,
    )


def positions(docs, signals):
    """Pair adjacent four-turn windows by parent ID before applying the no-tie filter."""
    by_id = {}
    for r in docs:
        t = r["turns_same_span"]
        if "".join(x["speaker"] for x in t) not in ("ABABAB", "BABABA"):
            continue
        windows = []
        for j in range(3):
            x = signals({"turns_same_span": t[j : j + 4]})
            q = x["q_gap"] != 0
            first = x["first"] == r["professor"]
            hit = q and x["question"] == r["professor"]
            conflict = x["word_gap"] * x["q_gap"] < 0
            windows.append(
                dict(
                    first=first,
                    untied=q,
                    question=hit,
                    conflict=conflict,
                    conflict_hit=conflict and hit,
                    q_first=hit if q else first,
                )
            )
        by_id[r["id"]] = windows
    common = [v for v in by_id.values() if all(w["untied"] for w in v)]
    shifts = [
        dict(
            {k: sum(w[k] for w in group) for k in group[0]},
            common_hits=sum(v[j]["question"] for v in common),
        )
        for j, group in enumerate(zip(*by_id.values()))
    ]
    return dict(
        n=len(by_id),
        common=len(common),
        all_correct=sum(all(x["question"] for x in v) for v in common),
        shifts=shifts,
        details=by_id,
    )


def transfer(rows, meetings):
    """Describe the three disjoint-within-buffer meeting samples, never pooling them."""

    def stats(items):
        data = dict(
            n=len(items),
            meetings=len({r["meeting"] for r in items}),
            professors=len({r["professor_id"] for r in items}),
            first=sum(int(r["professor_first"]) for r in items),
        )
        for cue in ("word", "question"):
            counts = [int(r[cue + "_diff"]) for r in items]
            hits = sum(x > 0 for x in counts)
            ties = counts.count(0)
            data[cue] = dict(
                hits=hits,
                ties=ties,
                untied=len(items) - ties,
                half=round(100 * (hits + ties / 2) / len(items), 3),
            )
        conflict = [
            int(r["question_diff"])
            for r in items
            if int(r["word_diff"]) * int(r["question_diff"]) < 0
        ]
        return dict(data, conflict=len(conflict), conflict_hits=sum(x > 0 for x in conflict))

    out = {}
    if {r["gap"] for r in rows} != {"0", "15", "60"}:
        raise ValueError("Expected three segment buffers")
    for gap in ("0", "15", "60"):
        items = [r for r in rows if r["gap"] == gap]
        last = {}
        for r in items:
            a, b = int(r["start"]), int(r["end"])
            if not last.get(r["meeting"], 0) <= a < b or int(r["tokens"]) < 40:
                raise ValueError("Overlapping or short window")
            last[r["meeting"]] = b
        outside = [r for r in items if r["meeting"] not in meetings]
        out[gap] = dict(
            stats(items),
            other_meetings=stats(outside) if outside else None,
            by_professor={
                p: stats([x for x in items if x["professor_id"] == p])
                for p in sorted({r["professor_id"] for r in items})
            },
        )
    return out
