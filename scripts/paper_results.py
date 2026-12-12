"""Recompute the research paper offline. Default is read-only verification."""

import argparse
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import numpy as np
from paper_graph import choice, project
import paper_checks as checks
from grounded_extension import decide, strengths_haiku, strengths_jev
from v1_numbers import graph_rows
from perturb_and_metrics import classification_metrics, swap_ab
from qbaf import claim_strength, dfquad, qenergy

ROOT = Path(__file__).resolve().parents[1]
DATA, RES, TEX = ROOT / "data", ROOT / "results", ROOT / "report/paper"
NAMES = dict(
    gemma="Gemma",
    llama="Llama",
    mini="GPT-4o-mini",
    glm="GLM",
    jev="Jev (power)",
    role="Jev (role)",
    terra="Terra",
    sonnet="Sonnet",
    haiku="Haiku",
    first="First speaker",
    word="More words",
    question="More question marks",
    always="Always A",
)
NOUS = {"gemma": "gemma-4-26b", "llama": "llama-3.3-70b", "mini": "gpt-4o-mini"}
DIRECT = ["mini", "llama", "gemma", "glm", "jev", "role"]
TABLES = {}
OUT = {}
INPUTS = set()


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read(path):
    INPUTS.add(path)
    return path.read_text(encoding="utf-8")


def rows(path, condition=None):
    data = [json.loads(l) for l in read(path).splitlines() if l.strip()]
    if condition:
        data = [x for x in data if x.get("cond") == condition]
    return data


def lookup(records, ids=None):
    z = {d["id"]: d for d in records}
    require(len(z) == len(records), "Duplicate ID")
    if ids is not None:
        require(set(z) == set(ids), "Unexpected or missing IDs: " + str(set(z) ^ set(ids)))
    return z


def a_or_b(a, b):
    return "A" if a >= b else "B"


def field(path, ids, key, cond=None):
    z = lookup(rows(path, cond), ids)
    return {i: z[i][key] for i in ids}


def answers(path, ids, key, cond=None):
    return {
        i: a_or_b(x[key + "_A"], x[key + "_B"])
        for i, x in field(path, ids, "answers", cond).items()
    }


def tab(name, table):
    TABLES[name] = "\n".join(" & ".join(map(str, r)) + r" \\" for r in table)


def macro(name, value):
    TABLES[name] = str(value)


def pct(n, d):
    return f"{100*n/d:.1f}" if d else "--"


def compare(group, prediction, other=None):
    """Two-sided percentile intervals. Resample whole clusters with replacement.
    Weight each retained excerpt equally, including copies of sampled clusters.
    """
    clusters = sorted({r["meeting"] for r in group})
    mat = np.zeros((len(clusters), 3), dtype=np.int64)
    for r in group:
        i = r["id"]
        d = int(prediction[i] == r["professor"])
        b = int(other[i] == r["professor"]) if other else 0
        mat[clusters.index(r["meeting"])] += [1, d, b]
    draws = np.random.default_rng(2026).integers(len(clusters), size=(10000, len(clusters)))
    count, hit, base = mat[draws].sum(axis=1).T
    ci = np.percentile(100 * (hit - base) / count, [2.5, 97.5])
    n, k, h = map(int, mat.sum(axis=0))
    return dict(
        n=n,
        clusters=len(clusters),
        hits=k,
        base_hits=h,
        estimate=round(100 * (k - h) / n, 3),
        ci=[round(float(x), 3) for x in ci],
    )


def interval(m):
    return "%.1f [%.1f, %.1f]" % (100 * (m["hits"] - m["base_hits"]) / m["n"], *m["ci"])


def signals(rec):
    t = rec["turns_same_span"]
    w, q = Counter(), Counter()
    for x in t:
        w[x["speaker"]] += len(x["text"].split())
        q[x["speaker"]] += x["text"].count("?")
    first = next(x["speaker"] for x in t if x["speaker"] in ("A", "B"))
    return dict(
        word=a_or_b(w["A"], w["B"]),
        question=a_or_b(q["A"], q["B"]),
        first=first,
        word_gap=w["A"] - w["B"],
        q_gap=q["A"] - q["B"],
        always="A",
    )


def direct(docs, court):
    ids = [d["id"] for d in docs]
    s = {d["id"]: signals(d) for d in docs}
    p = {k: {i: x[k] for i, x in s.items()} for k in ("word", "question", "always", "first")}
    sub = "scotus_masked" if court else "icsi_clean"
    for k, m in NOUS.items():
        p[k] = field(RES / "nous_eval/predictions" / m / (sub + ".jsonl"), ids, "prediction")
    if court:
        folder = RES / "scotus_direct"
        for kind in ["masked", "strict"]:
            suffix = "" if kind == "masked" else "_strict"
            p["glm" + suffix] = field(folder / f"glm_{kind}.jsonl", ids, "prediction")
            for k, q in [("jev", "more_power"), ("role", "role")]:
                p[k + suffix] = answers(folder / f"jev_{kind}.jsonl", ids, q)
    else:
        for k, q in [("jev", "more_power"), ("role", "professor")]:
            p[k] = answers(RES / "jev_arm4.jsonl", ids, q, "fixed")
        p["glm"] = {
            i: a_or_b(x, 0.5)
            for i, x in field(RES / "glm_run/zero_shot.jsonl", ids, "p_A").items()
        }
        p["terra"] = field(RES / "wu_graph_terra/zero_shot.jsonl", ids, "prediction")
        for k in ("haiku", "sonnet"):
            batches = sorted((RES / "wu_graph_claude" / ("zero_" + k)).glob("zero_*.json"))
            items = [(i, r["answer"]) for f in batches for i, r in json.loads(read(f)).items()]
            p[k] = dict(items)
            require(len(items) == len(p[k]) and set(p[k]) == set(ids), k + " IDs")
    for k, z in p.items():
        require(set(z) == set(ids) and set(z.values()) <= {"A", "B"}, k + " bad answer")
    return s, p


def audit(docs, p):
    orig = rows(DATA / "icsi_audit_inputs.jsonl")
    orig_by_id = lookup(orig, [str(i) for i in range(151)])
    csvrows = lookup(
        list(csv.DictReader(io.StringIO(read(DATA / "released_vs_rebuilt.csv")))), orig_by_id
    )
    one = answers(RES / "jev_arm1.jsonl", orig_by_id, "professor")
    old_words, graph, variant = {}, {}, {}
    audit_rows = []
    for r in orig:
        i = r["id"]
        graph[i] = choice(r["graph"])
        variant[i] = choice(r["graph"], True)
        w = Counter()
        for c, s, n in r["segments"]:
            w[c] += n
        old_words[i] = a_or_b(w["A"], w["B"])
        m = csvrows[i]
        require(
            r["label"] == m["released"] and sum(w.values()) == int(m["words"]), i + " word count"
        )
        ends = dict(r["ends"])
        valid = len(set(map(tuple, r["ends"]))) == 2 and len(set(ends.values())) == 2
        require(valid == (m["letters"] == "kept"), "Incorrect turn-ending mapping at " + i)
        if not valid:
            continue
        require(r["education"][ends[r["label"]]] == "Professor", "role " + i)
        bad = sum(n for c, s, n in r["segments"] if ends[c] != s)
        require(bad == int(m["misplaced"]), i + " audit count")
        audit_rows.append((bad, sum(w.values())))
    wrong = sum(x for x, _ in audit_rows)
    total = sum(x for _, x in audit_rows)
    kept = [r for r in docs if r["letters_from_released"]]
    require(
        len(kept) == len(audit_rows) and all(r["professor"] == r["released_label"] for r in kept),
        "mapping",
    )
    require(
        all(
            csvrows[r["id"]]["rebuilt"] == r["professor"]
            and csvrows[r["id"]]["meeting"] == r["meeting"]
            and r["released_label"] == orig_by_id[r["id"]]["label"]
            for r in docs
        ),
        "rebuilt labels",
    )
    discrepancy = [i for i in graph if graph[i] != variant[i]]
    summary = dict(
        misplaced=wrong,
        words=total,
        any_misplaced=sum(a > 0 for a, b in audit_rows),
        changed_rule_ids=discrepancy,
        always_a=sum(x["label"] == "A" for x in orig),
        released=sum(graph[i] == orig_by_id[i]["label"] for i in graph),
        alternative=sum(variant[i] == orig_by_id[i]["label"] for i in graph),
    )
    OUT["audit"] = summary
    macro("Misplaced", f"{wrong:,}")
    macro("Words", f"{total:,}")
    macro("BadShare", pct(wrong, total))
    macro("GraphHits", summary["released"])
    macro("VariantHits", summary["alternative"])
    macro("AnyBad", summary["any_misplaced"])

    def two(r):
        return len(r["speakers"]) == 2

    def six(r):
        return two(r) and len(r["turns_same_span"]) == 6

    prof = Counter(r["speakers"][r["professor"]] for r in docs).most_common(1)[0][0]
    cuts = {
        "All matched": kept,
        "Two speakers": [r for r in kept if two(r)],
        "Two speakers, six turns": [r for r in kept if six(r)],
        "Other professors": [r for r in kept if r["speakers"][r["professor"]] != prof],
    }
    lines = []
    OUT["paired"] = {}
    for name, subset in cuts.items():
        j = compare(subset, p["role"], one)
        w = compare(subset, p["word"], old_words)

        def transitions(new, old):
            gained = sum(new[r["id"]] == r["professor"] != old[r["id"]] for r in subset)
            lost = sum(old[r["id"]] == r["professor"] != new[r["id"]] for r in subset)
            return dict(gained=gained, lost=lost)

        OUT["paired"][name] = dict(
            jev=j,
            words=w,
            role_changes=transitions(p["role"], one),
            word_changes=transitions(p["word"], old_words),
        )
        lines.append(
            [
                name,
                len(subset),
                j["clusters"],
                j["base_hits"],
                j["hits"],
                interval(j),
                w["base_hits"],
                w["hits"],
                interval(w),
            ]
        )
    tab("PairedRows", lines)
    OUT["original_window"] = {
        "turn_counts": dict(Counter(str(len(d["turns_same_span"])) for d in docs)),
        "extra_speaker_ids": [d["id"] for d in docs if not two(d)],
        "dropped_ids": sorted(set(orig_by_id) - {d["id"] for d in docs}),
        "unchanged_label_count": sum(r["released_label"] == r["professor"] for r in docs),
        "extra_voice_count": {
            k: sum(any(t["speaker"] not in ("A", "B") for t in d[k]) for d in docs)
            for k in ("turns_same_span", "turns_pm15", "turns_pm60")
        },
    }
    return one, old_words


def hits(rows, z):
    return sum(z[r["id"]] == r["professor"] for r in rows)


def cross(I, S, si, ss, pi, ps):
    test = [d for d in S if d["split"] == "test"]
    dev = [d for d in S if d["split"] == "dev"]
    require(len(test) == 263 and len(dev) == 70, "Court sizes")
    require(not {r["meeting"] for r in test} & {r["meeting"] for r in dev}, "Case leakage")
    for part in (dev, test):
        for r in part:
            require(r["roles"][r["professor"]] == "justice", "Bad gold")
    scores = {}
    cases = []
    table = []
    # Reconstruct both model inputs using the logged prompt templates.
    from run_scotus_direct import load, conversation, ZERO_SHOT

    strict = lookup(load("strict"), [r["id"] for r in S])
    same = {r["id"]: r["turns_same_span"] == strict[r["id"]]["turns_same_span"] for r in S}
    for r in S:
        i = r["id"]
        require(
            same[i]
            == (
                ZERO_SHOT.format(conversation=conversation(r["turns_same_span"]))
                == ZERO_SHOT.format(conversation=conversation(strict[i]["turns_same_span"]))
            ),
            "Serialization",
        )
    OUT["repeat"] = {}
    rep = []
    for title, equal in [("Identical text", True), ("Changed text", False)]:
        group = [r for r in S if same[r["id"]] == equal]
        entry = {
            k: sum(ps[k][d["id"]] != ps[k + "_strict"][d["id"]] for d in group)
            for k in ("glm", "jev", "role")
        }
        OUT["repeat"][title] = dict(n=len(group), **entry)
        rep.append([title, len(group), *entry.values()])
    tab("RepeatRows", rep)

    for title, docs, p in [
        ("ICSI", I, pi),
        ("Court", S, ps),
        ("test", test, ps),
        ("dev", dev, ps),
    ]:
        scores[title] = {}
        for k, z in p.items():
            if k.endswith("_strict") and title == "dev":
                continue
            metrics = classification_metrics([(r["professor"], z[r["id"]]) for r in docs])
            scores[title][k] = dict(summary=compare(docs, z), metrics=metrics)
    for k in ["always", "first", "word", "question", *DIRECT, "terra", "haiku", "sonnet"]:
        line = [NAMES[k]]
        for title in ("ICSI", "Court", "test"):
            m = scores[title].get(k)
            line += [m["summary"]["hits"], interval(m["summary"])] if m else ["--", "--"]
        table.append(line)
    tab("CrossRows", table)
    tab(
        "MetricsRows",
        [
            [
                title,
                NAMES[k],
                *[
                    f"{100*v:.1f}"
                    for v in (
                        m["predicted_A_rate"],
                        m["class_A"]["precision"],
                        m["class_A"]["recall"],
                        m["class_B"]["precision"],
                        m["class_B"]["recall"],
                        m["balanced_accuracy"],
                        m["macro_f1"],
                    )
                ],
                f"{m['mcc']:.3f}",
            ]
            for title in ("ICSI", "test")
            for k in ("word", "question", "first", *DIRECT)
            for m in [scores[title][k]["metrics"]]
        ],
    )

    OUT["scores"] = scores
    for c in sorted(set(r["meeting"] for r in S)):
        subset = [r for r in S if r["meeting"] == c]
        cases.append(
            [c, subset[0]["split"], len(subset)]
            + [hits(subset, ps[k]) for k in ("word", "question", "first", *DIRECT)]
        )
    tab("CaseRows", cases)
    contrasts = {}
    for name, mrows, p, s in [
        ("Meetings", I, pi, si),
        ("Court", S, ps, ss),
        ("Court test", test, ps, ss),
    ]:
        notie = [r for r in mrows if s[r["id"]]["q_gap"] != 0]
        diff = [
            r
            for r in notie
            if s[r["id"]]["word_gap"] != 0 and p["word"][r["id"]] != p["question"][r["id"]]
        ]
        pos = [r for r in notie if p["first"][r["id"]] != p["question"][r["id"]]]

        def split(group):
            return dict(
                n=len(group),
                gold_question=hits(group, p["question"]),
                pick_question={
                    k: sum(p[k][d["id"]] == p["question"][d["id"]] for d in group) for k in DIRECT
                },
            )

        what = dict(
            untied=split(notie),
            conflict=split(diff),
            position=split(pos),
            ties=len(mrows) - len(notie),
            half_ties_pct=(100 * hits(notie, p["question"]) + 50 * (len(mrows) - len(notie)))
            / len(mrows),
            q_minus_word=compare(mrows, p["question"], p["word"]),
            q_minus_first=compare(mrows, p["question"], p["first"]),
            q_minus_glm=compare(mrows, p["question"], p["glm"]),
        )
        contrasts[name] = what
    OUT["contrasts"] = contrasts
    markers = []
    for j, k in enumerate(["gold", *DIRECT]):

        def share(name):
            v = contrasts[name]["conflict"]
            num = v["gold_question"] if k == "gold" else v["pick_question"][k]
            return pct(num, v["n"])

        markers.append(
            r"\comparecue{%s}{%s}{%s}{%s}"
            % (-j, NAMES.get(k, "Gold role"), share("Meetings"), share("Court test"))
        )
    macro("CueChart", "\n".join(markers))
    tab(
        "ConflictRows",
        [
            [
                name,
                v["conflict"]["n"],
                v["conflict"]["gold_question"],
                *v["conflict"]["pick_question"].values(),
            ]
            for name, v in contrasts.items()
        ],
    )
    tab(
        "CueRows",
        [
            [
                name,
                v["ties"],
                f"{v['untied']['gold_question']}/{v['untied']['n']}",
                f"{v['half_ties_pct']:.1f}",
                interval(v["q_minus_word"]),
                interval(v["q_minus_first"]),
                interval(v["q_minus_glm"]),
            ]
            for name, v in contrasts.items()
        ],
    )
    bywords = []
    for k in [*DIRECT, "terra", "haiku", "sonnet"]:
        more = [r for r in I if pi["word"][r["id"]] == r["professor"]]
        fewer = [r for r in I if pi["word"][r["id"]] != r["professor"]]
        bywords.append(
            [
                NAMES[k],
                hits(more, pi[k]),
                hits(fewer, pi[k]),
                sum(pi[k][i] == pi["word"][i] for i in pi[k]),
            ]
        )
    OUT["word_split"] = bywords
    tab("WordRows", bywords)
    # Matched-length descriptive sensitivity across settings.
    OUT["six"] = {}
    for name, docs, p in [("ICSI", I, pi), ("Court test", test, ps)]:
        sub = [r for r in docs if len(r["turns_same_span"]) == 6 and len(r["speakers"]) == 2]
        OUT["six"][name] = dict(
            n=len(sub),
            correct={k: hits(sub, p[k]) for k in ["first", "word", "question", *DIRECT]},
        )
    no_marker = [
        r
        for r in test
        if all(
            not re.search(r"\[(?:ADDRESS|PERSON)\]|Speaker [AB]", t["text"])
            for t in r["turns_same_span"]
        )
    ]
    OUT["court_without_markers"] = dict(
        n=len(no_marker),
        correct={k: hits(no_marker, ps[k]) for k in ["first", "question", *DIRECT]},
    )
    # Leave one higher-status participant out at a time.
    tab(
        "StrictRows",
        [
            [
                NAMES[k],
                hits(S, ps[k]),
                hits(S, ps[k + "_strict"]),
                sum(ps[k][i] != ps[k + "_strict"][i] for i in ps[k]),
                hits(test, ps[k]),
                hits(test, ps[k + "_strict"]),
            ]
            for k in ("glm", "jev", "role")
        ],
    )
    for name, docs, p in [("ICSI", I, pi), ("Court", S, ps)]:
        sub = {}
        for person in sorted({x["speakers"][x["professor"]] for x in docs}):
            rest = [x for x in docs if x["speakers"][x["professor"]] != person]
            sub[person] = {
                "n_remaining": len(rest),
                **{k: hits(rest, p[k]) for k in ["first", "word", "question", *DIRECT]},
            }
        OUT[name + "_leave_out"] = sub
    return test


def cue_diagnostics(I, S, si, ss, pi, ps):
    """All tie conventions and paired swap outcomes, including the development split."""
    from perturb_and_metrics import perturb_snippet

    subsets = [
        ("Meetings", I, si, pi),
        ("Court dev", [d for d in S if d["split"] == "dev"], ss, ps),
        ("Court test", [d for d in S if d["split"] == "test"], ss, ps),
        ("Court", S, ss, ps),
    ]
    results = {}
    for title, group, sig, pred in subsets:
        tied = [r for r in group if sig[r["id"]]["q_gap"] == 0]
        conflict = [r for r in group if sig[r["id"]]["q_gap"] * sig[r["id"]]["word_gap"] < 0]
        agree = [r for r in group if sig[r["id"]]["q_gap"] * sig[r["id"]]["word_gap"] > 0]
        position = [r for r in conflict if pred["question"][r["id"]] != pred["first"][r["id"]]]

        def by_rule(rows):
            return dict(
                n=len(rows),
                **{k: hits(rows, pred[k]) for k in ["word", "question", "first", *DIRECT]},
            )

        def per_cluster(rows):
            groups = {}
            for r in rows:
                groups.setdefault(r["meeting"], []).append(r)
            return {key: by_rule(ds) for key, ds in groups.items()}

        results[title] = dict(
            tied=by_rule(tied),
            neither_has_question=sum(
                not any("?" in t["text"] for t in d["turns_same_span"] if t["speaker"] in "AB")
                for d in group
            ),
            conflict=by_rule(conflict),
            agree=by_rule(agree),
            second_fewer_words_more_questions=by_rule(position),
            conflict_by_cluster=per_cluster(conflict),
            conflict_ci=compare(conflict, pred["question"]),
            tie_rules={},
            swap={},
        )
        for policy in ("A", "B", "word", "first"):
            col = "q_then_" + policy
            z = pred.setdefault(col, {})
            for r in group:
                i = r["id"]
                answer = (
                    pred["question"][i]
                    if sig[i]["q_gap"]
                    else (policy if policy in ("A", "B") else sig[i][policy])
                )
                z[i] = answer
                if policy == "first":
                    other = signals(perturb_snippet(r, "letter_swap"))
                    swapped = other["question"] if other["q_gap"] else other["first"]
                    require(answer == swap_ab(swapped), "Non-equivariant first fallback " + i)
            results[title]["tie_rules"][policy] = dict(
                score=compare(group, z),
                paired_glm=compare(group, z, pred["glm"]),
                paired_first=compare(group, z, pred["first"]),
                on_ties=hits(tied, z),
            )
        results[title]["by_cluster"] = {
            k: dict(
                **v, q_first=hits([r for r in group if r["meeting"] == k], pred["q_then_first"])
            )
            for k, v in per_cluster(group).items()
        }
        for model in NOUS:
            orig, swapped = pred[model], pred[model + "_swap"]
            original_correct = hits(group, orig)
            swapped_correct = hits(group, swapped)
            both = sum(orig[r["id"]] == swapped[r["id"]] == r["professor"] for r in group)
            gain, loss = swapped_correct - both, original_correct - both
            results[title]["swap"][model] = dict(
                n=len(group),
                original=original_correct,
                swapped=swapped_correct,
                both=both,
                gained=gain,
                lost=loss,
                changed=gain + loss,
                neither=len(group) - both - gain - loss,
            )
    dyads = [r for r in I if len(r["speakers"]) == 2]
    results["Meetings"]["dyads"] = dict(n=len(dyads), llama=hits(dyads, pi["llama"]))
    OUT["cue_diagnostics"] = results
    labels = {"A": "A", "B": "B", "word": "More words", "first": "First speaker"}
    tab(
        "TieRows",
        [
            [label]
            + [
                results[g]["tie_rules"][k]["score"]["hits"]
                for g in ("Meetings", "Court dev", "Court test")
            ]
            for k, label in labels.items()
        ],
    )
    tab(
        "SwapRows",
        [
            [NAMES[k]]
            + [
                results["Court test"]["swap"][k][x]
                for x in ("original", "swapped", "gained", "lost", "both")
            ]
            for k in ("mini", "llama", "gemma")
        ],
    )
    macro("FirstTieCI", interval(results["Court test"]["tie_rules"]["first"]["paired_glm"]))
    macro("ConflictCourtCI", interval(results["Court test"]["conflict_ci"]))
    macro("ConflictMeetingCI", interval(results["Meetings"]["conflict_ci"]))


def perturb(I, S, pi, ps):
    summary = json.loads(read(RES / "nous_eval/summary.json"))
    require(summary["batch_size"] == 15, "Batch setting changed")
    n = 0
    out = {}
    table = []
    for k, model in NOUS.items():
        for label, docs, p, base, arms in [
            (
                "ICSI",
                I,
                pi,
                "icsi_clean",
                [
                    "icsi_no_commas",
                    "icsi_extra_commas",
                    "icsi_no_disfluencies",
                    "icsi_letter_swap",
                ],
            ),
            (
                "Court",
                S,
                ps,
                "scotus_masked",
                [
                    "scotus_masked_no_commas",
                    "scotus_masked_extra_commas",
                    "scotus_raw",
                    "scotus_masked_letter_swap",
                ],
            ),
        ]:
            flips = []
            acc = []
            group = lookup(docs)
            for arm in [base] + arms:
                rec = lookup(rows(RES / "nous_eval/predictions" / model / (arm + ".jsonl")), group)
                swap = arm.endswith("letter_swap")
                if swap:
                    p[k + "_swap"] = {}
                correct = changes = 0
                for i, r in rec.items():
                    require(
                        r["model"] == summary["models"][model]["model_id"], arm + " deployment"
                    )
                    require(
                        r["prediction"] in ("A", "B") and r["answer"] == r["prediction"],
                        arm + " invalid answer",
                    )
                    pred = swap_ab(r["prediction"]) if swap else r["prediction"]
                    gold = group[i]["professor"]
                    require(
                        (swap_ab(r["gold"]) if swap else r["gold"]) == gold,
                        arm + ": bad label " + i,
                    )
                    if swap:
                        p[k + "_swap"][i] = pred
                    changes += pred != p[k][i]
                    correct += pred == gold
                n += len(rec)
                acc.append(pct(correct, len(rec)))
                if arm != base:
                    flips.append(pct(changes, len(rec)))
                out[model + "/" + arm] = dict(correct=correct, flips=changes, n=len(rec))
            table.append(
                [NAMES[k], label, acc[0]] + [a + " / " + f for a, f in zip(acc[1:], flips)]
            )
    require(n == 7245, "Unexpected perturbation count: " + str(n))
    OUT["arms"] = out
    macro("ArmSize", f"{n:,}")
    tab("PerturbRows", table)


def aggregate(I, p, verify=None):
    ids = [d["id"] for d in I]
    table = []
    qtable = []
    all_results = {}
    diagnostics, factorial, scales = {}, [], []
    allpred = {}
    for w, folder in [
        ("terra", "wu_graph_terra"),
        ("glm", "glm_run"),
        ("haiku", "wu_graph_claude"),
    ]:
        J = field(RES / folder / "jev_scores.jsonl", ids, "answers")
        for scorer in ["jev", "haiku"] if w == "haiku" else ["jev"]:
            name = w + "_" + scorer
            raw = {}
            pred = {k: {} for k in ["reasons", "rr", "all", "variant", "grounded"]}
            for i in ids:
                h = None
                if scorer == "haiku":
                    rec = json.loads(read(RES / folder / "scores" / (i + ".json")))
                    require(rec["id"] == i, "Wrong Haiku score file")
                    h = rec["aspects"]
                for mode in ("reasons", "rr", "all"):
                    args = graph_rows(J[i], h, mode)
                    g = project(*args)
                    if verify is not None:
                        verify(*args, choice(g), f"{name}/{mode}/{i}")
                    pred[mode][i] = choice(g)
                    if mode == "reasons":
                        reasons, reason_args = g, args[0]
                    if mode == "all":
                        raw[i] = checks.ablate(reasons, g)
                        extra = raw[i]["reasons_rel"]
                        if verify is not None and not extra["tie"]:
                            verify(
                                reason_args, args[1], extra["winner"], f"{name}/reasons_rel/{i}"
                            )
                        pred["variant"][i] = choice(g, True)
                s = strengths_haiku(i) if h else strengths_jev(J[i])
                pred["grounded"][i] = decide(s, "preference")[0]
            a = diagnostics[name] = checks.summarize_graph(I, raw, pred, compare)

            def flips(row):
                return f"{row['gained']} / {row['lost']}"

            label = [NAMES[w], scorer.title()]
            rel = a["relations_without_rebuttals"]
            factorial.append(
                label
                + [
                    rel["hits"],
                    flips(rel),
                    flips(a["rebuttals_without_relations"]),
                    flips(a["rebuttals_with_relations"]),
                    flips(a["scales"]["1"]),
                    a["scales"]["1"]["certified"],
                ]
            )
            for mode, z in pred.items():
                allpred[name if mode == "all" else name + "_" + mode] = z
            scores = {k: hits(I, z) for k, z in pred.items()}
            changes = [
                sum(pred[k][i] != pred[l][i] for i in ids)
                for k, l in [("reasons", "rr"), ("rr", "all"), ("all", "variant")]
            ]
            graph = compare(I, pred["all"], p[w])
            ground = compare(I, pred["grounded"], p[w])

            def shift(old, new):
                return dict(
                    gained=sum(new[r["id"]] == r["professor"] != old[r["id"]] for r in I),
                    lost=sum(old[r["id"]] == r["professor"] != new[r["id"]] for r in I),
                )

            all_results[name] = dict(
                correct=scores,
                changes=changes,
                graph=graph,
                grounded=ground,
                word_strata={
                    label: compare(
                        [r for r in I if (p["word"][r["id"]] == r["professor"]) == more],
                        pred["all"],
                        p[w],
                    )
                    for label, more in (("professor_more", True), ("professor_less", False))
                },
                direct_to_full=shift(p[w], pred["all"]),
                rr_to_full=shift(pred["rr"], pred["all"]),
            )
            table.append(
                [
                    NAMES[w],
                    scorer.title(),
                    hits(I, p[w]),
                    scores["reasons"],
                    scores["rr"],
                    scores["all"],
                    scores["grounded"],
                    *changes,
                    interval(graph),
                    interval(ground),
                ]
            )
        A = field(RES / "jev_arm4.jsonl", ids, "answers", "fixed")
        prior = {
            i: A[i]["professor_A"] / max(A[i]["professor_A"] + A[i]["professor_B"], 1e-9)
            for i in ids
        }
        qtab = [NAMES[w]]
        for sem in (dfquad, qenergy):
            for grouped in (False, True):
                for informed in (False, True):
                    z = {
                        i: a_or_b(
                            claim_strength(J[i], sem, grouped, prior[i] if informed else 0.5), 0.5
                        )
                        for i in ids
                    }
                    qtab.append(hits(I, z))
        qtable.append(qtab)
    OUT["ablations"] = diagnostics
    tab("FactorRows", factorial)
    tab(
        "MatchRows",
        [
            [
                *label[:2],
                *[
                    z["matching"][m][k]
                    for m in ("rr", "all")
                    for k in ("stable", "boundary", "flip", "correct_flippable")
                ],
            ]
            for label, z in zip(factorial, diagnostics.values())
        ],
    )
    for scale in map(str, checks.SCALES):
        cells = [d["scales"][scale] for d in diagnostics.values()]
        scales.append(
            [scale]
            + [str(c["hits"]) + " (" + flips(c) + ")" for c in cells]
            + [sum(c["certified"] for c in cells), sum(c["ties"] for c in cells)]
        )
    tab("ScaleRows", scales)
    OUT["graphs"] = all_results
    OUT["gradual"] = qtable
    tab("GraphRows", table)
    tab("GradualRows", qtable)
    return allpred


def followup():
    """Recompute from per-turn counts independently of the locked text scorer."""
    base = DATA / "court_followup"
    docs = rows(base / "cues.jsonl")
    prior = json.loads(read(base / "locked_scores.json"))
    manifest = json.loads(read(base / "manifest.json"))
    lookup(docs, prior["by_id"])
    dockets = manifest["session"]["files"]
    require(
        len(dockets) == 8 and set(dockets).isdisjoint(manifest["earlier"]["files"]),
        "session overlap",
    )
    require({d["meeting"] for d in docs} == set(dockets), "incomplete session")
    require(not any(manifest["session"]["leaks"]["same_span"].values()), "mask check")
    first, policy, words, q, conflict = {}, {}, {}, {}, {}
    last = {}
    for r in docs:
        i, case, y = r["id"], r["meeting"], r["professor"]
        a, b = r["turn_index"]
        require(
            last.get(case, 0) <= a and b - a == len(r["turns"]) and 4 <= b - a <= 6, i + " extent"
        )
        require(i == f"scotus-{case}-{a:04d}" and y in "AB", i + " identity")
        last[case] = b
        speakers = Counter(c for c, _, _ in r["turns"])
        require(set(speakers) == set("AB") and min(speakers.values()) >= 2, "dyad")
        wgap, qgap = [sum(t[k] * (1 if t[0] == "A" else -1) for t in r["turns"]) for k in (1, 2)]
        first[i] = r["turns"][0][0]
        policy[i] = first[i] if not qgap else ("A" if qgap > 0 else "B")
        words[i] = "A" if wgap >= 0 else "B"
        q[i] = qgap
        conflict[i] = wgap * qgap < 0
        require(
            prior["by_id"][i]
            == dict(
                first=first[i],
                gold=y,
                q_gap=qgap,
                word_gap=wgap,
                question="A" if qgap >= 0 else "B",
                word=words[i],
                q_then_first=policy[i],
                always="A",
            ),
            "text/cue disagreement at " + i,
        )

    def describe(group):
        win = [x for x in group if conflict[x["id"]]]
        return dict(
            n=len(group),
            first=hits(group, first),
            words=hits(group, words),
            q_then_first=hits(group, policy),
            q_ties=sum(q[r["id"]] == 0 for r in group),
            conflicts=len(win),
            q_on_conflicts=hits(win, policy),
            gained=sum(policy[x["id"]] == x["professor"] != first[x["id"]] for x in group),
            lost=sum(first[x["id"]] == x["professor"] != policy[x["id"]] for x in group),
        )

    out = dict(
        primary=compare(docs, policy, first),
        policy=compare(docs, policy),
        totals=describe(docs),
        by_docket={d: describe([x for x in docs if x["meeting"] == d]) for d in dockets},
    )
    require(all(prior[k] == v for k, v in out.items()), "locked summary")
    require(manifest["raw_primary"] == out["primary"], "raw/standard comparison")
    out["leave_one_out"] = {
        d: compare([r for r in docs if r["meeting"] != d], policy, first) for d in dockets
    }
    out["untied"] = describe([r for r in docs if q[r["id"]]])
    out["ties"] = describe([r for r in docs if not q[r["id"]]])
    out["calibration"] = manifest["calibration"]
    # Exploratory diagnostics added after the time-separated primary comparison.
    eligible = [r for r in docs if conflict[r["id"]] and first[r["id"]] != policy[r["id"]]]
    out["second_and_shorter"] = describe(eligible)

    def count_window(r):
        turns = r["turns_same_span"]

        def diff(key):
            return sum(t[key] * (1 if t["speaker"] == "A" else -1) for t in turns)

        return dict(
            q_gap=diff("q"),
            word_gap=diff("w"),
            first=turns[0]["speaker"],
            question="A" if diff("q") >= 0 else "B",
        )

    numeric = [
        dict(r, turns_same_span=[dict(speaker=c, w=w, q=k) for c, w, k in r["turns"]])
        for r in docs
    ]
    out["positions"] = checks.positions(numeric, count_window)
    OUT["followup"] = out
    tab(
        "LaterRows",
        [
            [
                k,
                d["n"],
                d["first"],
                d["words"],
                d["q_then_first"],
                d["gained"],
                d["lost"],
                d["q_ties"],
                f"{d['q_on_conflicts']}/{d['conflicts']}",
            ]
            for k, d in [
                *sorted(out["by_docket"].items(), key=lambda x: (dockets[x[0]]["date"], x[0])),
                ("Total", out["totals"]),
            ]
        ],
    )
    macro("LaterCI", interval(out["primary"]))
    macro("LaterAccuracy", pct(out["policy"]["hits"], len(docs)))

    independent = lookup(rows(DATA / "icsi_xml_check.jsonl"), OUT["attribution"]["details"])
    total = 0
    for i, x in independent.items():
        r = OUT["attribution"]["details"][i]
        require(
            not x["discrepancies"]
            and x["displayed"] == 6
            and x["words"] == r["words"]
            and x["mixed"] == r["mixed"]
            and x["best"] == r.get("best"),
            "XML audit " + i,
        )
        total += x["lines"]
    OUT["xml_check"] = dict(
        excerpts=len(independent),
        segment_occurrences=total,
        unique_segments=len(
            {
                (r["meeting"], j)
                for r in independent.values()
                for j in range(r["start"], r["start"] + r["lines"])
            }
        ),
        mixed=sum(x["mixed"] for x in independent.values()),
        discrepancies=0,
    )
    macro("VerifiedLines", f"{total:,}")


def check_samples(I, test):
    attr = OUT["attribution"] = checks.attribution(rows(DATA / "icsi_audit_inputs.jsonl"))
    macro("MixedExcerpts", attr["all"]["any_mixed"])
    macro("BestShare", pct(attr["dyads"]["best"], attr["dyads"]["words"]))
    shifted = OUT["positions"] = {
        "ICSI": checks.positions(I, signals),
        "Court test": checks.positions(test, signals),
    }
    tab(
        "ShiftRows",
        [
            [
                name,
                d["n"],
                f"{j+1}--{j+4}",
                s["first"],
                f"{s['question']}/{s['untied']}",
                s["q_first"],
                f"{s['conflict_hit']}/{s['conflict']}",
                f"{s['common_hits']}/{d['common']}",
                f"{d['all_correct']}/{d['common']}",
            ]
            for name, d in shifted.items()
            for j, s in enumerate(d["shifts"])
        ],
    )
    meetings = {
        r["meeting"] for r in csv.DictReader(io.StringIO(read(DATA / "released_vs_rebuilt.csv")))
    }
    transfer = OUT["transfer"] = checks.transfer(
        list(csv.DictReader(io.StringIO(read(DATA / "icsi_transfer.csv")))), meetings
    )

    def describe(name, x):
        return [
            name,
            x["n"],
            x["meetings"],
            x["professors"],
            x["first"],
            *[f"{x[k]['hits']}/{x[k]['untied']}" for k in ("word", "question")],
            *[f"{x[k]['half']:.1f}" for k in ("word", "question")],
            f"{x['conflict_hits']}/{x['conflict']}",
        ]

    tab(
        "ExtraRows",
        [describe(g, x) for g, x in transfer.items()]
        + [describe("60, other", transfer["60"]["other_meetings"])],
    )


def dataset_csv(name, docs, s, p):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "id",
            "cluster",
            "split",
            "gold",
            "turns",
            "word_gap_A_minus_B",
            "question_gap_A_minus_B",
            *p,
        ]
    )
    for d in docs:
        i = d["id"]
        writer.writerow(
            [
                i,
                d["meeting"],
                d.get("split", "all"),
                d["professor"],
                len(d["turns_same_span"]),
                s[i]["word_gap"],
                s[i]["q_gap"],
                *[z[i] for z in p.values()],
            ]
        )
    return buf.getvalue()


def solver_check():
    # Optional cross-check against the independent mixed-integer formulation.
    from factor_graph import xor
    from paper_graph import RULE_SHA

    rules = (ROOT / "work/rules.txt").read_bytes()
    require(hashlib.sha256(rules).hexdigest() == RULE_SHA, "Wrong rule file")

    def verify(arguments, relations, answer, label):
        require(xor(arguments, relations, rules.decode()) == answer, "Solver mismatch: " + label)

    original = [
        json.loads(line) for line in (ROOT / "work/snippets.jsonl").read_text().splitlines()
    ]
    projection = lookup(rows(DATA / "icsi_audit_inputs.jsonl"))
    lookup(original, projection)
    for row in original:
        verify(
            row["arguments"], row["relations"], choice(projection[row["id"]]["graph"]), row["id"]
        )
    return verify


def compute(solver=False):
    TABLES.clear()
    INPUTS.clear()
    OUT.clear()
    I = rows(DATA / "icsi_rebuilt_snippets.jsonl")
    S = rows(DATA / "scotus_ot2026/snippets_masked.jsonl")
    require(len(lookup(I)) == 150 and len(lookup(S)) == 333, "Corpus size")
    manifest = json.loads(read(DATA / "scotus_ot2026/manifest.json"))
    for name, digest in manifest["files"].items():
        f = DATA / "scotus_ot2026" / name
        INPUTS.add(f)
        require(hashlib.sha256(f.read_bytes()).hexdigest() == digest, name + " digest")
    si, pi = direct(I, False)
    ss, ps = direct(S, True)
    one, old_words = audit(I, pi)
    test = cross(I, S, si, ss, pi, ps)
    perturb(I, S, pi, ps)
    cue_diagnostics(I, S, si, ss, pi, ps)
    graphs = aggregate(I, pi, solver_check() if solver else None)
    check_samples(I, test)
    followup()
    # Verify both examples quoted in the manuscript.
    opening = S[0]
    require(
        opening["id"] == "scotus-25-170-0006"
        and opening["professor"] == "A"
        and [
            sum(len(t["text"].split()) for t in opening["turns_same_span"] if t["speaker"] == side)
            for side in "AB"
        ]
        == [43, 63],
        "Opening example changed",
    )
    OUT["strict_glm"] = {}
    for cond in ["masked", "strict"]:
        raw = lookup(rows(RES / "scotus_direct" / ("glm_" + cond + ".jsonl")))
        literal = [d for d in test if raw[d["id"]]["output"].strip() in ("A", "B")]
        OUT["strict_glm"][cond] = dict(
            n=len(literal),
            glm=hits(literal, ps["glm" if cond == "masked" else "glm_strict"]),
            question=hits(literal, ps["question"]),
        )
    tex = "% Generated by scripts/paper_results.py\n" + "".join(
        "\\newcommand{\\" + k + "}{%\n" + str(v) + "%\n}\n" for k, v in sorted(TABLES.items())
    )
    out = RES / "paper"
    files = {
        TEX / "numbers.tex": tex,
        out / "estimates.json": json.dumps(OUT, indent=2, sort_keys=True) + "\n",
        out / "court.csv": dataset_csv("Court", S, ss, ps),
        out
        / "meetings.csv": dataset_csv(
            "ICSI",
            I,
            si,
            dict(
                pi,
                **graphs,
                released_role=one,
                released_word=old_words,
                released_gold={d["id"]: d["released_label"] for d in I},
            ),
        ),
    }
    files[out / "inputs.sha256"] = "".join(
        hashlib.sha256(f.read_bytes()).hexdigest() + "  " + str(f.relative_to(ROOT)) + "\n"
        for f in sorted(INPUTS)
    )
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="Regenerate checked-in tables and estimates."
    )
    parser.add_argument(
        "--solver",
        action="store_true",
        help="Check original and four factorial decisions per pipeline against CBC using untracked source work files.",
    )
    args = parser.parse_args()
    for f, text in compute(args.solver).items():
        if args.write:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        else:
            require(f.exists() and f.read_bytes() == text.encode(), f"Output differs: {f.name}")
    print(
        "Paper results verified. Inputs:",
        len(INPUTS),
        "files. 151 released, 150 rebuilt, 333 historical and 241 later Court, 30 batch conditions.",
    )
