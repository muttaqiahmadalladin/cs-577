#!/usr/bin/env python3
"""Score a Wu-pipeline run made with a local model (wu_pipeline.py stages gen, zero, llm) on the rebuilt snippets.

The graph is built exactly as in analyze.py's Table 3 for the "Haiku arguments, Haiku scores" row:
reason weight P(valid) x P(grounded), rebuttal weight P(valid) x P(grounded), relation scores from the 1-5 Likert
answers divided by 5, solved with Wu's XOR factor graph. Here the model writes AND scores its own arguments, with
Wu's yes/no token-probability prompts, which is what the paper does.

It also reports two-class precision, recall, F1 and MCC, the grounded extension, and an objection check: small models
sometimes object to the prompt instead of arguing the assigned side, and that text can be parsed as a reason. OBJECTION
is a rough text search for it. The check gives each flagged reason and its rebuttal almost no weight and solves again.

  python3 scripts/score_local_wu.py                                        # the committed Qwen 3.5 4B run
  python3 scripts/score_local_wu.py --run work/other_run --name "Other" --out results/wu_graph_other/results.json
  python3 scripts/score_local_wu.py --data scotus --run work/qwen35_scotus --out results/wu_graph_qwen35_scotus/results.json
Snippets that are not finished in every stage are left out, and the count is printed.
"""
import argparse, json, math, re
from pathlib import Path
import numpy as np
from factor_graph import xor
from analyze import mcnemar, L, ASPECTS
from grounded_extension import decide

ROOT = Path(__file__).resolve().parent.parent
CLAUDE = ROOT / "results" / "wu_graph_claude"
OBJECTION = re.compile(r"(?i:\bthe prompt\b|\byour (prompt|request|task|premise|question|stated|conclusion|instruction)|\b(task|request) (premise|requires|asks|contains|description)"
                       r"|\bpremise\b.{0,60}\b(incorrect|flawed|inverted|contradict|request|task|prompt)|\bI (cannot|can't)\b|if you (strictly|require|intended|must|need)"
                       r"|\bnot possible to\b|\bimpossible to (list|give|provide|support)|logical (error|contradiction|inconsistency)|three (valid |supporting |specific |most )*(reasons|observations|significant)"
                       r"|let me re-?evaluate|looking at the data again|no valid reasons|zero evidence)|\bNote:|(?<![-\w])Correction\b")   # not "self-correction"


def graph(sc, mode):
    args, rels = [], []
    for ai, a in enumerate(ASPECTS):
        base = 2 + 24 * ai
        for si, s in enumerate("AB"):
            for j in range(3):
                v, g = sc[a]["reason"][s][j]
                args.append(dict(variable=base + 3 * si + j, kind="reason", side=s, validity=L(v), grounding=L(g)))
                if mode != "reasons":
                    v, g = sc[a]["rebuttal"][s][j]
                    args.append(dict(variable=base + 6 + 3 * si + j, kind="rebuttal", side=s, validity=L(v), grounding=L(g)))
        if mode == "all":
            rels += [dict(variable=base + 12 + k, score=v) for k, v in enumerate(sc[a]["similar"] + sc[a]["contra_A"] + sc[a]["contra_B"])]
    return args, rels


def strengths(sc):
    s = {}
    for a in ASPECTS:
        for side in "AB":
            for j in range(3):
                for kind in ("reason", "rebuttal"): v, g = sc[a][kind][side][j]; s[(kind, a, side, j)] = v * g
    return s


def two_class(pred, gold):
    tp, fp, fn, tn = (int(x.sum()) for x in (pred & gold, pred & ~gold, ~pred & gold, ~pred & ~gold))
    d = lambda x, y: x / y if y else 0.0
    pa, ra, pb, rb = d(tp, tp + fp), d(tp, tp + fn), d(tn, tn + fn), d(tn, tn + fp)
    f1 = (d(2 * pa * ra, pa + ra) + d(2 * pb * rb, pb + rb)) / 2
    mcc = d(tp * tn - fp * fn, math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn)))
    return dict(balanced=round(50 * (ra + rb), 1), P_A=round(100 * pa, 1), R_A=round(100 * ra, 1), P_B=round(100 * pb, 1), R_B=round(100 * rb, 1), macro_F1=round(100 * f1, 1), MCC=round(mcc, 3))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--run", default=str(ROOT / "results" / "wu_graph_qwen35"), help="a folder in work/ (gen, llm, zero) or results/ (arguments, scores, zero_shot)")
    ap.add_argument("--name", default="Qwen 3.5 4B"); ap.add_argument("--out"); ap.add_argument("--data", choices=("icsi", "scotus"), default="icsi"); a = ap.parse_args(); run = Path(a.run)
    gen, llm, zero = ("arguments", "scores", "zero_shot") if (run / "scores").exists() else ("gen", "llm", "zero")
    rules = (ROOT / "work" / "rules.txt").read_text()
    D = [json.loads(l) for l in open(ROOT / "data" / ("icsi_rebuilt_snippets.jsonl" if a.data == "icsi" else "scotus_ot2026/snippets_masked.jsonl"), encoding="utf-8") if l.strip()]; total = len(D)
    done = lambda st, i: (run / st / f"{i}.json").exists()
    D = [d for d in D if done(llm, d["id"]) and done(zero, d["id"])]
    ids = [d["id"] for d in D]; gold = np.array([d["professor"] == "A" for d in D]); n = len(ids)
    print(f"{a.name}: {n} of {total} snippets complete in gen, zero and llm stages; always-A scores {100 * gold.mean():.1f}% on them\n")
    S = {i: json.load(open(run / llm / f"{i}.json"))["aspects"] for i in ids}
    Z = {i: json.load(open(run / zero / f"{i}.json")) for i in ids}
    HZ, HS = {}, {}
    if a.data == "icsi":
        for k in range(3): HZ.update(json.load(open(CLAUDE / "zero_haiku" / f"zero_{k}.json")))
        HS = {i: json.load(open(CLAUDE / "scores" / f"{i}.json"))["aspects"] for i in ids}
    for i in HS:   # Haiku relation scores are stored as 1-5 integers; the local run already stores them divided by 5
        for x in ASPECTS:
            for key in ("similar", "contra_A", "contra_B"): HS[i][x][key] = [v / 5 for v in HS[i][x][key]]
    out, ok = {}, {}
    if a.data == "scotus":
        def more(d, f): x = {s: sum(f(t["text"]) for t in d["turns_same_span"] if t["speaker"] == s) for s in "AB"}; return x["A"] >= x["B"]
        rules_of_thumb = {"More question marks": np.array([more(d, lambda t: t.count("?")) for d in D]), "More words": np.array([more(d, lambda t: len(t.split())) for d in D])}
    def rec(name, pred, ref=None):
        good = pred == gold; ok[name] = good; w, l, p = mcnemar(good, gold)
        e = dict(correct=int(good.sum()), n=n, acc=round(100 * good.mean(), 1), two_class=two_class(pred, gold), vs_always_A=dict(wins=w, losses=l, p=round(p, 4)))
        if ref is not None:
            w2, l2, p2 = mcnemar(good, ok[ref]); e["vs_" + ref] = dict(wins=w2, losses=l2, p=round(p2, 4))
        out[name] = e
        extra = f"   vs {ref}: +{e['vs_' + ref]['wins']}/-{e['vs_' + ref]['losses']} p={e['vs_' + ref]['p']:.2g}" if ref else ""
        print(f"  {name:58s} {e['correct']:3d}/{n} = {e['acc']:5.1f}%{extra}")
    print("Qwen writes and scores its own arguments (Wu's prompts, yes/no token probabilities):")
    rec(f"{a.name} zero-shot", np.array([Z[i]["p_A"] >= 0.5 for i in ids]))
    zs = f"{a.name} zero-shot"
    for mode, nm in (("reasons", "reasons only"), ("rr", "reasons + rebuttals"), ("all", "all relations")):
        rec(f"Wu graph, {nm} ({a.name})", np.array([xor(*graph(S[i], mode), rules) == "A" for i in ids]), zs)
    s = np.array([sum(math.exp(x["validity"] + x["grounding"]) * (1 if x["side"] == "A" else -1) for x in graph(S[i], "reasons")[0]) for i in ids])
    rec(f"Sum of reason scores, no graph ({a.name})", s >= 0, zs)
    for rel in ("proposed", "preference"):
        res = {i: decide(strengths(S[i]), rel) for i in ids}
        rec(f"Grounded extension, {rel} ({a.name})", np.array([res[i][0] == "A" for i in ids]), zs)
        out[f"Grounded extension, {rel} ({a.name})"].update(decided_by_in_count=sum(r[1] == "IN count" for r in res.values()), reasons_in=sum(r[2] for r in res.values()), reasons_total=24 * n)
    full = f"Wu graph, all relations ({a.name})"; diff = ok[full].astype(float) - ok[zs]
    boot = np.random.default_rng(2026).choice(diff, (20000, n)).mean(1) * 100
    out[full]["minus_direct_points"] = dict(mean=round(100 * float(diff.mean()), 1), bootstrap_95=[round(float(x), 1) for x in np.percentile(boot, [2.5, 97.5])])
    if a.data == "scotus":   # snippets from one case share an advocate and a topic, so also resample whole cases
        cases = sorted({d["meeting"] for d in D}); by = [diff[[d["meeting"] == c for d in D]] for c in cases]; rng = np.random.default_rng(2026)
        cb = [100 * np.concatenate([by[j] for j in rng.integers(0, len(by), len(by))]).mean() for _ in range(20000)]
        out[full]["minus_direct_points"]["case_bootstrap_95"] = [round(float(x), 1) for x in np.percentile(cb, [2.5, 97.5])]
        for nm, pred in rules_of_thumb.items(): rec(nm, pred, zs)
    print("  full graph minus direct, points:", out[full]["minus_direct_points"])

    G = {i: json.load(open(run / gen / f"{i}.json"))["aspects"] for i in ids}; flagged, hit = {i: set() for i in ids}, 0
    for i in ids:
        for ai, x in enumerate(ASPECTS):
            for si, sd in enumerate("AB"):
                for j, r in enumerate(G[i][x]["reasons"][sd]):
                    if OBJECTION.search(r): v = 2 + 24 * ai + 3 * si + j; flagged[i] |= {v, v + 6}; hit += 1
    out["objection_check"] = dict(flagged_reasons=hit, reasons=24 * n, snippets=sum(bool(v) for v in flagged.values()))
    print(f"\nObjection check: {hit} of {24 * n} reasons flagged, in {out['objection_check']['snippets']} snippets; with those given almost no weight:")
    for mode, nm in (("reasons", "reasons only"), ("rr", "reasons + rebuttals"), ("all", "all relations")):
        pred = []
        for i in ids:
            ar, rl = graph(S[i], mode)
            for x in ar:
                if x["variable"] in flagged[i]: x["validity"] = x["grounding"] = L(0)
            pred.append(xor(ar, rl, rules) == "A")
        rec(f"Wu graph, {nm}, objections down-weighted ({a.name})", np.array(pred), zs)

    if a.data == "icsi":
      print("\nClaude Haiku on the same snippets, for comparison (committed results):")
      rec("Haiku zero-shot", np.array([HZ[i]["answer"] == "A" for i in ids]))
      for mode, nm in (("reasons", "reasons only"), ("rr", "reasons + rebuttals"), ("all", "all relations")):
          rec(f"Wu graph, {nm} (Haiku)", np.array([xor(*graph(HS[i], mode), rules) == "A" for i in ids]), "Haiku zero-shot")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True); json.dump(out, open(a.out, "w"), indent=1); print("\nwrote", a.out)


if __name__ == "__main__":
    main()
