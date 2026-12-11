#!/usr/bin/env python3
"""Every number in the arXiv v1 note (report/v1/note.tex), recomputed from the committed model outputs.

  python3 scripts/v1_numbers.py            # writes report/v1/numbers.tex and results/v1_numbers.json
  python3 scripts/v1_numbers.py --check    # recomputes and fails if either committed file would change

The note contains no hand-typed result: it reads report/v1/numbers.tex, which this script writes as LaTeX macros
and table rows. Needs numpy and PuLP, and the work/ files written by build_dataset.py and convert_released_cache.py
(steps 1 to 5 of reproduce.py). Run analyze.py first: the data-audit counts and the released-text rows are read
from results/report_numbers.json, which analyze.py --check verifies.

Scope: the 150 rebuilt ICSI snippets at the original span. Nothing here calls a model.
"""
import json, math, sys
from pathlib import Path
import numpy as np
from analyze import ASPECTS, L, jsonl, mcnemar
from factor_graph import xor
from grounded_extension import decide, strengths_haiku, strengths_jev

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
RUNS = {"terra": RES / "wu_graph_terra", "glm": RES / "glm_run", "haiku": RES / "wu_graph_claude"}
NAME = {"terra": "GPT-6.1 Terra", "glm": "GLM-5.3", "haiku": "Claude Haiku", "jev": "Jev"}
MODES = (("reasons", "reasons"), ("rr", "rebuttals"), ("all", "all"))


def wilson(k, n, z=1.959964):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * (c - h), 100 * (c + h)


def graph_rows(J, H, mode):
    """The 98-variable layout of analyze.py. J: Jev scores for one snippet; H: Haiku's own scores (used when given)."""
    args, rels = [], []
    for ai, a in enumerate(ASPECTS):
        base = 2 + 24 * ai
        for si, s in enumerate("AB"):
            for j in range(3):
                v, g = H[a]["reason"][s][j] if H else (J[f"{a}|rv|{s}{j}"], J[f"{a}|rg|{s}{j}"])
                args.append(dict(variable=base + 3 * si + j, kind="reason", side=s, validity=L(v), grounding=L(g)))
                if mode != "reasons":
                    v, g = H[a]["rebuttal"][s][j] if H else (J[f"{a}|ba|{s}{j}"], J[f"{a}|bg|{s}{j}"])
                    args.append(dict(variable=base + 6 + 3 * si + j, kind="rebuttal", side=s, validity=L(v), grounding=L(g)))
        if mode == "all":
            if H: sc = [x / 5 for x in H[a]["similar"] + H[a]["contra_A"] + H[a]["contra_B"]]
            else: sc = [J[f"{a}|sim|{p}{q}"] for p in range(3) for q in range(p, 3)] + [J[f"{a}|cA|{pq}"] for pq in ("01", "02", "12")] + [J[f"{a}|cB|{pq}"] for pq in ("01", "02", "12")]
            rels += [dict(variable=base + 12 + k, score=v) for k, v in enumerate(sc)]
    return args, rels


def main():
    D = jsonl(ROOT / "data" / "icsi_rebuilt_snippets.jsonl"); ids = [d["id"] for d in D]; n = len(ids)
    gold = np.array([d["professor"] == "A" for d in D]); rules = (ROOT / "work" / "rules.txt").read_text()
    rep = json.loads((RES / "report_numbers.json").read_text()); qb = json.loads((RES / "qbaf_results.json").read_text())
    ok, N, M = {"always_a": gold.copy()}, {}, {}      # per-snippet correctness; numbers for the JSON; LaTeX macros

    def num(key, value, fmt="{}"):
        N[key] = value; M[key] = fmt.format(value)
    def acc(key): return 100 * float(ok[key].mean())
    def pfmt(p): return "1.00" if p > 0.995 else f"{p:.2f}" if p >= 0.1 else f"{p:.3f}" if p >= 0.001 else "<0.001"
    def pair(key, a, b):
        w, l, p = mcnemar(ok[a], ok[b]); N[key] = dict(first=a, second=b, wins=w, losses=l, mcnemar_p=round(p, 4))
        M[key + "W"], M[key + "L"], M[key + "P"] = str(w), str(l), pfmt(p); return w, l, p

    # ---- rules and direct answers on the rebuilt same-span text
    W, LT = [], []
    for d in D:
        w = {"A": 0, "B": 0}; k = {"A": 0, "B": 0}
        for t in d["turns_same_span"]:
            if t["speaker"] in w: w[t["speaker"]] += len(t["text"].split()); k[t["speaker"]] += 1
        W.append(w["A"] - w["B"]); LT.append(w["A"] / max(k["A"], 1) - w["B"] / max(k["B"], 1))
    ok["words"] = (np.array(W) >= 0) == gold; ok["turns"] = (np.array(LT) >= 0) == gold
    a4 = {d["id"]: d["answers"] for d in jsonl(RES / "jev_arm4.jsonl") if d["cond"] == "fixed"}
    ok["jev"] = np.array([a4[i]["professor_A"] >= a4[i]["professor_B"] for i in ids]) == gold
    ok["jev_power"] = np.array([a4[i]["more_power_A"] >= a4[i]["more_power_B"] for i in ids]) == gold
    Z = {d["id"]: d["prediction"] for d in jsonl(RUNS["terra"] / "zero_shot.jsonl")}; ok["terra"] = np.array([Z[i] == "A" for i in ids]) == gold
    Z = {d["id"]: d["p_A"] for d in jsonl(RUNS["glm"] / "zero_shot.jsonl")}; ok["glm"] = np.array([Z[i] >= 0.5 for i in ids]) == gold
    pred = {}
    for m in ("haiku", "sonnet"):
        Z = {}
        for f in sorted((RUNS["haiku"] / f"zero_{m}").glob("zero_*.json")): Z.update(json.loads(f.read_text()))
        pred[m] = np.array([Z[i]["answer"] == "A" for i in ids]); ok[m] = pred[m] == gold
    for key, folder in (("gemma", "gemma-4-26b"), ("llama", "llama-3.3-70b"), ("fouromini", "gpt-4o-mini")):
        Z = {d["id"]: d["prediction"] for d in jsonl(RES / "nous_eval" / "predictions" / folder / "icsi_clean.jsonl")}
        ok[key] = np.array([Z[i] == "A" for i in ids]) == gold

    # ---- argument aggregation: who wrote the arguments, who scored them
    JEV = {w: {d["id"]: d["answers"] for d in jsonl(RUNS[w] / "jev_scores.jsonl")} for w in RUNS}
    HAIKU = {i: json.loads((RUNS["haiku"] / "scores" / f"{i}.json").read_text())["aspects"] for i in ids}
    PIPES = (("terra", "jev"), ("glm", "jev"), ("haiku", "jev"), ("haiku", "haiku"))
    for w, s in PIPES:
        for mode, tag in MODES:
            ok[f"{w}_{s}_{tag}"] = np.array([xor(*graph_rows(JEV[w][i], HAIKU[i] if s == "haiku" else None, mode), rules) == "A" for i in ids]) == gold
        S = {i: strengths_haiku(i) if s == "haiku" else strengths_jev(JEV[w][i]) for i in ids}
        ok[f"{w}_{s}_grounded"] = np.array([decide(S[i], "preference")[0] == "A" for i in ids]) == gold

    # ---- table 2: rules and direct answers
    rows = [("always_a", "Always A", "--"), ("words", "More words", "rule"), ("turns", "Longer turns", "rule"), ("fouromini", "GPT-4o-mini", "power"),
            ("llama", "Llama-3.3-70B", "power"), ("gemma", "Gemma-4-26B", "power"), ("haiku", "Claude Haiku", "power"), ("jev_power", "Jev", "power"),
            ("jev", "Jev", "professor"), ("terra", "GPT-6.1 Terra", "power"), ("glm", "GLM-5.3", "power"), ("sonnet", "Claude Sonnet", "power")]
    lines = []
    for key, label, q in rows:
        lo, hi = wilson(int(ok[key].sum()), n); N["direct_" + key] = dict(correct=int(ok[key].sum()), n=n, accuracy=round(acc(key), 1), wilson_95=[round(lo, 1), round(hi, 1)])
        if key == "always_a": lines.append(f"{label} & {q} & {int(ok[key].sum())} & {acc(key):.1f} & {lo:.0f}--{hi:.0f} & -- \\\\")
        else:
            w, l, p = mcnemar(ok[key], gold); N["direct_" + key]["vs_always_A"] = dict(wins=w, losses=l, mcnemar_p=round(p, 4))
            lines.append(f"{label} & {q} & {int(ok[key].sum())} & {acc(key):.1f} & {lo:.0f}--{hi:.0f} & {w}/{l}, {pfmt(p)} \\\\")
    M["TableDirect"] = "\n".join(lines)
    for key, macro in (("words", "Words"), ("turns", "Turns"), ("jev", "Jev"), ("jev_power", "JevPower"), ("terra", "Terra"), ("glm", "Glm"), ("haiku", "Haiku"), ("sonnet", "Sonnet"),
                       ("gemma", "Gemma"), ("llama", "Llama"), ("fouromini", "FourOMini")):
        num("Acc" + macro, round(acc(key), 1), "{:.1f}"); num("Cor" + macro, int(ok[key].sum()))
    llm = ("fouromini", "llama", "gemma", "haiku", "terra", "glm", "sonnet")
    num("DirectLlmLo", round(min(acc(k) for k in llm), 1), "{:.1f}"); num("DirectLlmHi", round(max(acc(k) for k in llm), 1), "{:.1f}")
    num("NumDirectLlm", len(llm))
    w, l, p = mcnemar(ok["jev"], gold); M["JevVsAlwaysW"], M["JevVsAlwaysL"], M["JevVsAlwaysP"] = str(w), str(l), pfmt(p)
    lo, hi = wilson(int(ok["jev"].sum()), n); num("JevWilsonLo", round(lo), "{}"); num("JevWilsonHi", round(hi), "{}")
    num("WilsonHalfWidth", round((hi - lo) / 2), "{}")
    sig = [k for k, _, q in rows if k != "always_a" and mcnemar(ok[k], gold)[2] < 0.05]
    N["direct_significant_vs_always_A"] = sig

    # ---- table 3: aggregation against the direct answers
    lines = []; worst = (None, 1.0)
    for w, s in PIPES:
        cells = [NAME[w], NAME[s], f"{acc(w):.1f}"] + [f"{acc(f'{w}_{s}_{tag}'):.1f}" for _, tag in MODES] + [f"{acc(f'{w}_{s}_grounded'):.1f}"]
        tag = f"{w.capitalize()}{s.capitalize()}"
        gw, gl, gp = pair(f"Graph{tag}VsWriter", f"{w}_{s}_all", w); jw, jl, jp = pair(f"Graph{tag}VsJev", f"{w}_{s}_all", "jev")
        dw, dl, dp = pair(f"Grounded{tag}VsWriter", f"{w}_{s}_grounded", w); pair(f"Grounded{tag}VsJev", f"{w}_{s}_grounded", "jev")
        for _, t in MODES:
            if t != "all": pair(f"Graph{tag}{t.capitalize()}VsWriter", f"{w}_{s}_{t}", w)
        lines.append(" & ".join(cells) + f" & {gw}/{gl}, {pfmt(gp)} & {dw}/{dl}, {pfmt(dp)} \\\\")
        for key in [f"{w}_{s}_{t}" for _, t in MODES] + [f"{w}_{s}_grounded"]:
            N["agg_" + key] = dict(correct=int(ok[key].sum()), n=n, accuracy=round(acc(key), 1))
    M["TableAgg"] = "\n".join(lines)
    allg = [acc(f"{w}_{s}_all") for w, s in PIPES]; num("GraphAllLo", round(min(allg), 1), "{:.1f}"); num("GraphAllHi", round(max(allg), 1), "{:.1f}")
    anyg = [acc(f"{w}_{s}_{t}") for w, s in PIPES for _, t in MODES]; num("GraphAnyLo", round(min(anyg), 1), "{:.1f}"); num("GraphAnyHi", round(max(anyg), 1), "{:.1f}")
    gr = [acc(f"{w}_{s}_grounded") for w, s in PIPES]; num("GroundedLo", round(min(gr), 1), "{:.1f}"); num("GroundedHi", round(max(gr), 1), "{:.1f}")
    writers = [acc(w) for w in RUNS]; num("WriterLo", round(min(writers), 1), "{:.1f}"); num("WriterHi", round(max(writers), 1), "{:.1f}")
    # the smallest p among every aggregation-versus-direct comparison (against the writer and against Jev)
    cmp = {k: v for k, v in N.items() if isinstance(v, dict) and "mcnemar_p" in v and (k.startswith("Graph") or k.startswith("Grounded"))}
    kmin = min(cmp, key=lambda k: cmp[k]["mcnemar_p"]); num("NumAggComparisons", len(cmp)); M["AggMinP"] = pfmt(cmp[kmin]["mcnemar_p"]); N["agg_min_p"] = dict(comparison=kmin, **cmp[kmin])
    num("NumAggAhead", sum(v["wins"] > v["losses"] for v in cmp.values())); num("NumAggBehind", sum(v["wins"] < v["losses"] for v in cmp.values()))
    num("NumAggTied", sum(v["wins"] == v["losses"] for v in cmp.values()))
    disc = [v["wins"] + v["losses"] for v in cmp.values()]; num("DiscordantLo", min(disc)); num("DiscordantHi", max(disc))

    # ---- gradual argumentation: the 24 stored runs of qbaf.py, all compared with the direct Jev answer
    q = {k: v for k, v in qb.items() if not k.startswith("ensemble")}; assert len(q) == 24
    num("NumQbaf", len(q)); num("QbafLo", min(v["accuracy"] for v in q.values()), "{:.1f}"); num("QbafHi", max(v["accuracy"] for v in q.values()), "{:.1f}")
    M["QbafMinP"] = pfmt(min(v["vs_jev_direct"]["mcnemar_p"] for v in q.values())); N["QbafMinP"] = round(min(v["vs_jev_direct"]["mcnemar_p"] for v in q.values()), 4)
    num("NumQbafAhead", sum(v["vs_jev_direct"]["wins"] > v["vs_jev_direct"]["losses"] for v in q.values()))

    # ---- released text: read from analyze.py's verified output
    r151, r150, au = rep["released_151"], rep["released_150"], rep["data_audit"]
    for key, src in (("RelAlways", r151["Always A"]), ("RelXor", r151["XOR graph, cached GPT-3.5 scores"]), ("RelJev", r151["Jev, is X the professor"])):
        num("Cor" + key, src["correct"]); num("Acc" + key, src["accuracy"], "{:.1f}")
    num("CorRelJevSame", r150["Jev, professor"]["correct"]); num("CorRelWordsSame", r150["More words"]["correct"])
    assert rep["rebuilt_fixed"]["Jev, professor"]["correct"] == N["CorJev"] and rep["rebuilt_fixed"]["More words"]["correct"] == N["CorWords"]
    p = rep["paired"]["Jev professor: rebuilt same span vs released"]; M["JevRebuiltVsRelW"], M["JevRebuiltVsRelL"], M["JevRebuiltVsRelP"] = str(p["wins"]), str(p["losses"]), pfmt(p["mcnemar_p"])
    N["JevRebuiltVsReleased"] = p
    for key, src in (("AuditOneToOne", "one_to_one_with_one_professor"), ("AuditLabelOk", "label_names_professor_under_last_line_reading"), ("AuditHeavy", "snippets_majority_of_words_under_other_letter"),
                     ("AuditMajorityOk", "label_names_letter_with_most_professor_words"), ("AuditMeetings", "meetings"), ("AuditLocated", "located_exactly_once")):
        num(key, au[src])
    num("AuditWrongWords", au["words_under_other_letter"], "{:,}"); num("AuditWords", au["words_total"], "{:,}"); num("AuditPct", au["percent_words_under_other_letter"], "{:.1f}")
    M["AuditWrongWords"] = M["AuditWrongWords"].replace(",", "{,}"); M["AuditWords"] = M["AuditWords"].replace(",", "{,}")

    # ---- the rebuilt set
    import csv
    C = list(csv.DictReader(open(ROOT / "data" / "released_vs_rebuilt.csv")))
    num("NumReleased", len(C)); num("NumRebuilt", n); num("NumDropped", sum(r["rebuilt"] == "" for r in C))
    num("NumKept", sum(r["letters"] == "kept" for r in C)); num("NumReassigned", sum(r["letters"] == "reassigned" for r in C))
    num("NumLabelDiffers", sum(d["professor"] != d["released_label"] for d in D)); num("NumProfA", int(gold.sum())); num("PctProfA", round(100 * float(gold.mean()), 1), "{:.1f}")
    mis = sorted(100 * int(r["misplaced"]) / int(r["words"]) for r in C if r["misplaced"] != ""); assert len(mis) == au["one_to_one_with_one_professor"]
    num("NumAnyMisplaced", sum(x > 0 for x in mis)); num("MedianMisplacedPct", round(float(np.median(mis))), "{}")
    def others(field): return sum(any(t["speaker"] not in "AB" for t in d[field]) for d in D)
    num("ThirdSame", others("turns_same_span")); num("ThirdCtxFifteen", others("turns_pm15")); num("ThirdCtxSixty", others("turns_pm60"))
    for cond, tag in (("ctx15", "CtxFifteen"), ("ctx60", "CtxSixty")):
        e = rep[f"rebuilt_{cond}"]["Jev, professor"]; num("CorJev" + tag, e["correct"]); num("AccJev" + tag, e["accuracy"], "{:.1f}")
    prof = [d["speakers"][d["professor"]] for d in D]; top = max(set(prof), key=prof.count)
    num("NumProfessors", len(set(prof))); num("TopProfessorSnippets", prof.count(top))
    rest = np.array([x != top for x in prof]); num("OtherProfessorSnippets", int(rest.sum())); num("JevOtherProfessors", round(100 * float(ok["jev"][rest].mean()), 1), "{:.1f}")
    num("JevWhenA", round(100 * float(ok["jev"][gold].mean()), 1), "{:.1f}"); num("JevWhenB", round(100 * float(ok["jev"][~gold].mean()), 1), "{:.1f}")

    # ---- reference only: the four-model vote of qbaf.py
    e = qb["ensemble|majority of GLM, Terra, Sonnet, Jev (ties to Jev)"]; num("CorVote", e["correct"]); num("AccVote", e["accuracy"], "{:.1f}")
    Zg = {d["id"]: d["p_A"] for d in jsonl(RUNS["glm"] / "zero_shot.jsonl")}; Zt = {d["id"]: d["prediction"] for d in jsonl(RUNS["terra"] / "zero_shot.jsonl")}
    jp = np.array([a4[i]["professor_A"] / max(a4[i]["professor_A"] + a4[i]["professor_B"], 1e-9) >= 0.5 for i in ids])
    votes = np.array([[Zg[i] >= 0.5, Zt[i] == "A", pred["sonnet"][k], jp[k]] for k, i in enumerate(ids)]).sum(1)
    ok["vote"] = np.where(votes == 2, jp, votes > 2) == gold; assert int(ok["vote"].sum()) == e["correct"]
    pair("VoteVsSonnet", "vote", "sonnet"); pair("VoteVsJev", "vote", "jev")

    tex = "% Written by scripts/v1_numbers.py. Do not edit.\n" + "".join(f"\\newcommand{{\\V{k}}}{{{v}}}\n" for k, v in M.items() if "\n" not in v)
    tex += "".join(f"\\newcommand{{\\V{k}}}{{%\n{v}\n}}\n" for k, v in M.items() if "\n" in v)
    out = {ROOT / "report" / "v1" / "numbers.tex": tex, RES / "v1_numbers.json": json.dumps(N, indent=1) + "\n"}
    if "--check" in sys.argv:
        bad = [p.name for p, s in out.items() if not p.exists() or p.read_text() != s]
        print("check: " + ("numbers.tex and v1_numbers.json reproduced exactly" if not bad else "DIFFERS: " + ", ".join(bad))); sys.exit(1 if bad else 0)
    for p, s in out.items(): p.parent.mkdir(parents=True, exist_ok=True); p.write_text(s)
    print(f"wrote report/v1/numbers.tex ({len(M)} macros) and results/v1_numbers.json")


if __name__ == "__main__":
    main()
