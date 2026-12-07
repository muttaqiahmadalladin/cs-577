#!/usr/bin/env python3
"""Method families: direct answers (no arguments); the XOR factor graph of Wu et al. (their method, "Wu graph");
and our own aggregators over the same arguments (preference-based grounded extension, QBAF, typed-statement graph).

Where do the argument graphs and the direct answers disagree on the 150 rebuilt ICSI snippets, and
is there a kind of snippet one family gets right and the other does not?

Post hoc and exploratory: every number comes from predictions already stored in results/ (no model
calls), the groups are small, and many features are compared without correction. It can suggest
hypotheses for the discussion; it is not a method and not a test of one.

Needs work/rules.txt (written by scripts/convert_released_cache.py), numpy and PuLP.
Usage: python3 scripts/exploratory/disagreement_analysis.py
"""
import itertools, json, math, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from analyze import ASPECTS, L, jsonl, mcnemar, typed_arguments   # noqa: E402
from factor_graph import xor                                    # noqa: E402
from grounded_extension import decide as grounded_decide, strengths_jev   # noqa: E402
from qbaf import claim_strength, dfquad                         # noqa: E402
from score_run import graph_rows                                # noqa: E402

WRITERS = {"Terra": "wu_graph_terra", "GLM": "glm_run", "Haiku": "wu_graph_claude"}


def load():
    D = jsonl(ROOT / "data" / "icsi_rebuilt_snippets.jsonl"); ids = [d["id"] for d in D]
    gold = {d["id"]: d["professor"] for d in D}
    rules = (ROOT / "work" / "rules.txt").read_text()
    A4 = {d["id"]: d["answers"] for d in jsonl(ROOT / "results" / "jev_arm4.jsonl") if d["cond"] == "fixed"}
    P = {}   # method -> {id: 'A'/'B'}
    P["direct: Jev"] = {i: "A" if A4[i]["professor_A"] >= A4[i]["professor_B"] else "B" for i in ids}
    P["direct: Terra"] = {z["id"]: z["prediction"] for z in jsonl(ROOT / "results" / "wu_graph_terra" / "zero_shot.jsonl")}
    P["direct: GLM"] = {z["id"]: "A" if z["p_A"] >= 0.5 else "B" for z in jsonl(ROOT / "results" / "glm_run" / "zero_shot.jsonl")}
    for who in ("sonnet", "haiku"):
        d = {}
        for f in sorted((ROOT / "results" / "wu_graph_claude" / f"zero_{who}").glob("*.json")):
            d.update({i: z["answer"] for i, z in json.load(open(f)).items()})   # same field as analyze.py
        P[f"direct: {who.capitalize()}"] = d
    J = {w: {d["id"]: d["answers"] for d in jsonl(ROOT / "results" / f / "jev_scores.jsonl")} for w, f in WRITERS.items()}
    for w in WRITERS:
        P[f"Wu graph: {w}"] = {i: xor(*graph_rows(J[w][i], "all"), rules) for i in ids}
        P[f"ours, QBAF: {w}"] = {i: "A" if claim_strength(J[w][i], dfquad, False, 0.5) >= 0.5 else "B" for i in ids}
        P[f"ours, grounded: {w}"] = {i: grounded_decide(strengths_jev(J[w][i]), "preference")[0] for i in ids}
    P["ours, typed-statement graph"] = {i: xor(typed_arguments(A4[i]), [], rules) for i in ids}
    # The same Haiku arguments scored by Haiku itself instead of Jev (layout as in analyze.py), to separate writer from scorer.
    H = {i: json.load(open(ROOT / "results" / "wu_graph_claude" / "scores" / f"{i}.json"))["aspects"] for i in ids}
    def haiku_rows(i):
        args, rels = [], []
        for ai, a in enumerate(ASPECTS):
            base = 2 + 24 * ai
            for si, sd in enumerate("AB"):
                for j in range(3):
                    for kind, off in (("reason", 0), ("rebuttal", 6)):
                        v, g = H[i][a][kind][sd][j]
                        args.append(dict(variable=base + off + 3 * si + j, kind=kind, side=sd, validity=L(v), grounding=L(g)))
            rels += [dict(variable=base + 12 + k, score=x / 5) for k, x in enumerate(H[i][a]["similar"] + H[i][a]["contra_A"] + H[i][a]["contra_B"])]
        return args, rels
    P["Haiku args, Haiku scores (graph)"] = {i: xor(*haiku_rows(i), rules) for i in ids}
    return D, ids, gold, A4, J, P


def kappa(a, b):
    po = np.mean(a == b); pe = np.mean(a) * np.mean(b) + (1 - np.mean(a)) * (1 - np.mean(b))
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def features(d, A4):
    g = d["professor"]; o = "B" if g == "A" else "A"; T = d["turns_same_span"]
    w = {s: sum(len(t["text"].split()) for t in T if t["speaker"] == s) for s in "AB"}
    q = {s: sum(t["text"].count("?") for t in T if t["speaker"] == s) for s in "AB"}
    back = sum(len(t["text"].split()) <= 3 for t in T if t["speaker"] == g) / max(1, sum(t["speaker"] == g for t in T))
    a = A4[d["id"]]; pg, po = a[f"professor_{g}"], a[f"professor_{o}"]
    return {
        "professor is speaker A": float(g == "A"),
        "professor's share of words": w[g] / max(1, w["A"] + w["B"]),
        "total words": float(w["A"] + w["B"]),
        "professor asks more questions": float(q[g] > q[o]),
        "share of professor turns that are 3 words or fewer": back,
        "Jev direct margin toward the professor": pg - po,
        "Jev direct is unsure (|margin| < 0.2)": float(abs(pg - po) < 0.2),
        "meeting series Bmr": float(d["meeting"].startswith("Bmr")),
        "meeting series Bro": float(d["meeting"].startswith("Bro")),
        "meeting series Bed": float(d["meeting"].startswith("Bed")),
    }


def perm_p(x, y, rng, n=5000):
    if len(x) < 3 or len(y) < 3: return float("nan")
    obs = abs(np.mean(x) - np.mean(y)); z = np.concatenate([x, y]); k = len(x); hit = 0
    for _ in range(n):
        rng.shuffle(z); hit += abs(np.mean(z[:k]) - np.mean(z[k:])) >= obs - 1e-12
    return (hit + 1) / (n + 1)


def main():
    D, ids, gold, A4, J, P = load(); n = len(ids); rng = np.random.default_rng(2026)
    G = np.array([gold[i] == "A" for i in ids])
    predA = {m: np.array([P[m][i] == "A" for i in ids]) for m in P}
    ok = {m: predA[m] == G for m in P}
    out = {"n": n, "note": "post hoc, exploratory, stored predictions only"}

    print(f"{n} rebuilt ICSI snippets, original span. Professor is A in {int(G.sum())}.\n\n1. Accuracy and lean")
    out["methods"] = {}
    for m in P:
        rA, rB = ok[m][G].mean(), ok[m][~G].mean()
        out["methods"][m] = dict(correct=int(ok[m].sum()), accuracy=round(100 * ok[m].mean(), 1), predicts_A=round(100 * predA[m].mean(), 1), recall_when_A=round(100 * rA, 1), recall_when_B=round(100 * rB, 1))
        print(f"  {m:24s} {int(ok[m].sum()):3d}/{n} = {100 * ok[m].mean():4.1f}%   says A {100 * predA[m].mean():4.1f}%   right when professor is A {100 * rA:4.1f}% / is B {100 * rB:4.1f}%")

    print("\n2. Each Wu graph against two direct answers (both right / only graph right / only direct right / both wrong, exact McNemar p)")
    out["contingency"] = {}
    for w in WRITERS:
        for ref in ("direct: Jev", f"direct: {w}"):
            g, d = ok[f"Wu graph: {w}"], ok[ref]
            cell = dict(both_right=int((g & d).sum()), only_graph=int((g & ~d).sum()), only_direct=int((~g & d).sum()), both_wrong=int((~g & ~d).sum()))
            cell["mcnemar_p"] = round(float(mcnemar(g, d)[2]), 3); cell["answers_differ"] = cell["only_graph"] + cell["only_direct"]
            out["contingency"][f"Wu graph: {w} vs {ref}"] = cell
            print(f"  Wu graph ({w:5s}) vs {ref:14s}  {cell['both_right']:3d} / {cell['only_graph']:2d} / {cell['only_direct']:2d} / {cell['both_wrong']:2d}   p={cell['mcnemar_p']}")

    fam = {"direct": [m for m in P if m.startswith("direct")], "Wu graph": [m for m in P if m.startswith("Wu graph")],
           "ours": [m for m in P if m.startswith("ours")], "all argument methods": [m for m in P if not m.startswith("direct")]}
    llm = [m for m in fam["direct"] if m != "direct: Jev"]
    print("\n3. How much do methods agree? (mean pairwise agreement on the answer, Cohen's kappa)")
    out["agreement"] = {}
    def pairs(a, b): return [(x, y) for x in a for y in b if x < y] if a is b else [(x, y) for x in a for y in b]
    for name, (a, b) in {"direct vs direct": (fam["direct"], fam["direct"]), "Wu graph vs Wu graph": (fam["Wu graph"], fam["Wu graph"]),
                         "Wu graph vs direct": (fam["Wu graph"], fam["direct"]),
                         "Wu graph vs Jev direct": (fam["Wu graph"], ["direct: Jev"]),
                         "Wu graph vs the LLM direct answers": (fam["Wu graph"], [m for m in fam["direct"] if m != "direct: Jev"])}.items():
        pr = pairs(a, b); ag = np.mean([np.mean(predA[x] == predA[y]) for x, y in pr]); kp = np.mean([kappa(predA[x], predA[y]) for x, y in pr])
        out["agreement"][name] = dict(agreement=round(100 * ag, 1), kappa=round(float(kp), 3), pairs=len(pr))
        print(f"  {name:36s} {100 * ag:4.1f}%   kappa {kp:.2f}   ({len(pr)} pairs)")

    print("\n4. Is there a set of snippets only one family gets right?")
    dvote = np.sum([ok[m] for m in fam["direct"]], 0); gvote = np.sum([ok[m] for m in fam["Wu graph"]], 0)
    nd, ng = len(fam["direct"]), len(fam["Wu graph"])
    S = {
        "every method right": (dvote == nd) & (gvote == ng),
        "every method wrong": (dvote == 0) & (gvote == 0),
        "graphs right (2+ of 3), directs wrong (majority)": (gvote >= 2) & (dvote <= nd // 2),
        "directs right (majority), graphs wrong (2+ of 3)": (gvote <= 1) & (dvote > nd // 2),
        "all 3 graphs right, all 5 directs wrong": (gvote == ng) & (dvote == 0),
        "all 5 directs right, all 3 graphs wrong": (gvote == 0) & (dvote == nd),
        "some direct right": dvote > 0, "some Wu graph right": gvote > 0, "some method of any kind right": (dvote > 0) | (np.sum([ok[m] for m in fam["all argument methods"]], 0) > 0),
    }
    out["subsets"] = {k: dict(count=int(v.sum()), ids=[ids[j] for j in np.where(v)[0]] if v.sum() <= 40 else None) for k, v in S.items()}
    for k, v in S.items(): print(f"  {k:50s} {int(v.sum()):3d}")

    print("\n5. What distinguishes the two disagreement groups? (means; permutation p, uncorrected, 10 features)")
    F = [features(d, A4) for d in D]; keys = list(F[0])
    X = {k: np.array([f[k] for f in F]) for k in keys}
    ga, gb = S["graphs right (2+ of 3), directs wrong (majority)"], S["directs right (majority), graphs wrong (2+ of 3)"]
    out["patterns"] = {"group_sizes": dict(graphs_right=int(ga.sum()), directs_right=int(gb.sum()), all=n), "features": {}}
    print(f"  {'feature':52s} {'graphs right':>12s} {'directs right':>13s} {'all 150':>8s}   p")
    for k in keys:
        a, b = X[k][ga], X[k][gb]; p = perm_p(a.copy(), b.copy(), rng)
        out["patterns"]["features"][k] = dict(graphs_right=round(float(a.mean()), 3) if len(a) else None, directs_right=round(float(b.mean()), 3) if len(b) else None, all=round(float(X[k].mean()), 3), perm_p=None if math.isnan(p) else round(float(p), 3))
        print(f"  {k:52s} {a.mean() if len(a) else float('nan'):12.3f} {b.mean() if len(b) else float('nan'):13.3f} {X[k].mean():8.3f}   {p:.3f}")

    print("\n6. The same split, separately for snippets where the professor is A and is B (the Jev scores lean toward A)")
    out["by_position"] = {}
    for lab, mask in (("professor is A", G), ("professor is B", ~G)):
        row = {m: round(100 * ok[m][mask].mean(), 1) for m in ("direct: Jev", "direct: GLM", "direct: Sonnet", "Wu graph: Terra", "Wu graph: GLM", "Wu graph: Haiku")}
        row.update(graphs_right_directs_wrong=int((ga & mask).sum()), directs_right_graphs_wrong=int((gb & mask).sum()), n=int(mask.sum()))
        out["by_position"][lab] = row
        print(f"  {lab} (n={int(mask.sum())}): graphs right/directs wrong {row['graphs_right_directs_wrong']}, directs right/graphs wrong {row['directs_right_graphs_wrong']};  " + ", ".join(f"{m.split(': ')[1]} {'graph' if m.startswith('Wu') else 'direct'} {v}" for m, v in row.items() if ": " in m))

    print("\n7. One aspect at a time: predict from the reasons of a single aspect (sum of validity x grounding, Jev scores)")
    out["aspects"] = {}
    for w in WRITERS:
        row = {}
        for a in ASPECTS + ["all four"]:
            asp = ASPECTS if a == "all four" else [a]
            s = np.array([sum(J[w][i][f"{x}|rv|A{j}"] * J[w][i][f"{x}|rg|A{j}"] - J[w][i][f"{x}|rv|B{j}"] * J[w][i][f"{x}|rg|B{j}"] for x in asp for j in range(3)) for i in ids])
            row[a] = round(100 * float(((s >= 0) == G).mean()), 1)
        out["aspects"][w] = row
        print(f"  {w:6s} " + "   ".join(f"{a} {v}" for a, v in row.items()))

    print("\n8. Writer or scorer? Agreement of the Haiku-argument graph with other answers, by who scored the arguments")
    out["writer_vs_scorer"] = {}
    hj, hh = predA["Wu graph: Haiku"], predA["Haiku args, Haiku scores (graph)"]
    for name, v in {"Haiku args, Jev scores  vs Terra args, Jev scores": (hj, predA["Wu graph: Terra"]), "Haiku args, Jev scores  vs GLM args, Jev scores": (hj, predA["Wu graph: GLM"]),
                    "Haiku args, Jev scores  vs Haiku args, Haiku scores": (hj, hh), "Haiku args, Jev scores  vs Jev direct": (hj, predA["direct: Jev"]),
                    "Haiku args, Jev scores  vs Haiku direct": (hj, predA["direct: Haiku"]), "Haiku args, Haiku scores vs Haiku direct": (hh, predA["direct: Haiku"]),
                    "Haiku args, Haiku scores vs Jev direct": (hh, predA["direct: Jev"])}.items():
        out["writer_vs_scorer"][name] = dict(agreement=round(100 * float(np.mean(v[0] == v[1])), 1), kappa=round(float(kappa(v[0], v[1])), 3))
        print(f"  {name:54s} {100 * np.mean(v[0] == v[1]):4.1f}%   kappa {kappa(v[0], v[1]):.2f}")

    print("\n9. Quiet professors (under 40% of the words), by position: is the graphs' edge a kind of snippet or the lean toward A?")
    quiet = X["professor's share of words"] < 0.4; out["quiet_professor"] = {}
    for lab, mask in (("quiet professor is A", quiet & G), ("quiet professor is B", quiet & ~G), ("talkative professor is A", ~quiet & G), ("talkative professor is B", ~quiet & ~G)):
        row = dict(n=int(mask.sum()), jev_direct=round(100 * ok["direct: Jev"][mask].mean(), 1), llm_direct_mean=round(100 * float(np.mean([ok[m][mask].mean() for m in llm])), 1),
                   wu_graph_mean=round(100 * float(np.mean([ok[m][mask].mean() for m in fam["Wu graph"]])), 1), haiku_scored_graph=round(100 * ok["Haiku args, Haiku scores (graph)"][mask].mean(), 1),
                   ours_grounded_mean=round(100 * float(np.mean([ok[m][mask].mean() for m in P if m.startswith("ours, grounded")])), 1),
                   ours_qbaf_mean=round(100 * float(np.mean([ok[m][mask].mean() for m in P if m.startswith("ours, QBAF")])), 1))
        out["quiet_professor"][lab] = row
        print(f"  {lab:26s} n={row['n']:3d}   Jev direct {row['jev_direct']:5.1f}   LLM direct (mean of 4) {row['llm_direct_mean']:5.1f}   Wu graphs, Jev-scored (mean of 3) {row['wu_graph_mean']:5.1f}   Haiku-scored graph {row['haiku_scored_graph']:5.1f}")

    out["by_word_share"] = {}
    for lab, mask in (("quiet", quiet), ("talkative", ~quiet)):
        out["by_word_share"][lab] = dict(n=int(mask.sum()), **{m: round(100 * float(ok[m][mask].mean()), 1) for m in P})

    print("\n10. More context: do quiet professors stay quiet, and does accuracy on them recover? (quiet = under 40% of the words at the original span)")
    def share(d, key):
        g = d["professor"]; w = {s: sum(len(t["text"].split()) for t in d[key] if t["speaker"] == s) for s in "AB"}
        return w[g] / max(1, w["A"] + w["B"])
    A4c = {c: {d["id"]: d["answers"] for d in jsonl(ROOT / "results" / "jev_arm4.jsonl") if d["cond"] == c} for c in ("fixed", "ctx15", "ctx60")}
    out["context"] = {}
    for c, key, zf, lab in (("fixed", "turns_same_span", "zero_shot", "original span"), ("ctx15", "turns_pm15", "zero_shot_ctx15", "15 extra segments per side"), ("ctx60", "turns_pm60", "zero_shot_ctx60", "60 extra segments per side")):
        sh = np.array([share(d, key) for d in D])
        jok = np.array([(A4c[c][i]["professor_A"] >= A4c[c][i]["professor_B"]) == (gold[i] == "A") for i in ids])
        Z = {z["id"]: z for z in jsonl(ROOT / "results" / "glm_run" / f"{zf}.jsonl")}
        gk = np.array([("A" if Z[i]["p_A"] >= 0.5 else "B") == gold[i] for i in ids])
        still = quiet & (sh < 0.4); became = quiet & (sh >= 0.4)
        pc = lambda v, m: round(100 * float(v[m].mean()), 1) if m.sum() else None
        row = dict(mean_share_quiet=round(float(sh[quiet].mean()), 3), mean_share_talkative=round(float(sh[~quiet].mean()), 3), still_quiet=int(still.sum()), now_talkative=int(became.sum()),
                   jev=dict(quiet=pc(jok, quiet), talkative=pc(jok, ~quiet), still_quiet=pc(jok, still), now_talkative=pc(jok, became)),
                   glm=dict(quiet=pc(gk, quiet), talkative=pc(gk, ~quiet), still_quiet=pc(gk, still), now_talkative=pc(gk, became)))
        out["context"][lab] = row
        print(f"  {lab:28s} professor's share in the 41 quiet snippets {row['mean_share_quiet']:.2f} (still under 40%: {row['still_quiet']})   "
              f"Jev quiet {row['jev']['quiet']} / talkative {row['jev']['talkative']}   GLM quiet {row['glm']['quiet']} / talkative {row['glm']['talkative']}   "
              f"still quiet: Jev {row['jev']['still_quiet']} GLM {row['glm']['still_quiet']}; no longer quiet: Jev {row['jev']['now_talkative']} GLM {row['glm']['now_talkative']}")

    dest = ROOT / "results" / "disagreement_analysis.json"
    json.dump(out, open(dest, "w"), indent=1); print("\nwrote", dest)


if __name__ == "__main__":
    main()
