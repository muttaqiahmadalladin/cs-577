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
        ok[f"{w}_{s}_sum"] = np.array([sum(math.exp(a["validity"] + a["grounding"]) * (1 if a["side"] == "A" else -1)
                                           for a in graph_rows(JEV[w][i], HAIKU[i] if s == "haiku" else None, "reasons")[0]) >= 0 for i in ids]) == gold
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

    # ================= analyses added for the full paper (all from stored outputs) =================
    P = {k: v == gold for k, v in ok.items()}          # True where the method answers A (ok = (answer == gold))
    meet = np.array([d["meeting"] for d in D])
    def pct(x): return f"{100 * float(x):.0f}"
    def pct1(x): return f"{100 * float(x):.1f}"

    # ---- (a) released against rebuilt text on the snippets whose letters and labels are unchanged
    import re
    R = {r["id"]: r for r in jsonl(ROOT / "work" / "snippets.jsonl")}; A1 = {d["id"]: d["answers"] for d in jsonl(RES / "jev_arm1.jsonl")}
    relgold = np.array([d["released_label"] == "A" for d in D]); kept = np.array([d["letters_from_released"] for d in D])
    assert bool((relgold == gold)[kept].all())          # on kept-letter snippets the released and rebuilt labels are identical
    rel_jev = np.array([A1[i]["professor_A"] >= A1[i]["professor_B"] for i in ids]) == relgold
    def words_released(i):
        t = re.split(r"(?m)^\s*([AB]):", R[i]["transcript"]); w = {"A": 0, "B": 0}
        for j in range(1, len(t) - 1, 2): w[t[j]] += len(t[j + 1].split())
        return w["A"] - w["B"]
    rel_words = (np.array([words_released(i) for i in ids]) >= 0) == relgold
    assert int(rel_jev.sum()) == N["CorRelJevSame"] and int(rel_words.sum()) == N["CorRelWordsSame"]
    num("KeptN", int(kept.sum())); num("KeptAlwaysA", int(gold[kept].sum())); num("KeptAlwaysAPct", round(100 * float(gold[kept].mean()), 1), "{:.1f}")
    for tag, rel, reb in (("Jev", rel_jev, ok["jev"]), ("Words", rel_words, ok["words"])):
        num(f"Kept{tag}Rel", int(rel[kept].sum())); num(f"Kept{tag}Reb", int(reb[kept].sum()))
        num(f"Kept{tag}RelPct", round(100 * float(rel[kept].mean()), 1), "{:.1f}"); num(f"Kept{tag}RebPct", round(100 * float(reb[kept].mean()), 1), "{:.1f}")
        w, l, pv = mcnemar(reb[kept], rel[kept]); M[f"Kept{tag}W"], M[f"Kept{tag}L"], M[f"Kept{tag}P"] = str(w), str(l), pfmt(pv); N[f"Kept{tag}Paired"] = dict(wins=w, losses=l, mcnemar_p=round(pv, 5))
    w, l, pv = mcnemar(ok["words"], rel_words); M["WordsRebuiltVsRelW"], M["WordsRebuiltVsRelL"], M["WordsRebuiltVsRelP"] = str(w), str(l), pfmt(pv)
    num("AccRelJevSame", round(100 * float(rel_jev.mean()), 1), "{:.1f}"); num("AccRelWordsSame", round(100 * float(rel_words.mean()), 1), "{:.1f}")
    num("RelAlwaysASame", int(relgold.sum())); num("RelAlwaysASamePct", round(100 * float(relgold.mean()), 1), "{:.1f}")

    # ---- (b) exploratory: split by whether the professor says more words than the other speaker
    more = ok["words"]; num("SplitMoreN", int(more.sum())); num("SplitFewerN", int((~more).sum()))
    split_rows = [("always_a", "Always A"), None, ("fouromini", "GPT-4o-mini"), ("llama", "Llama-3.3-70B"), ("gemma", "Gemma-4-26B"), ("haiku", "Claude Haiku"), ("terra", "GPT-6.1 Terra"), ("sonnet", "Claude Sonnet"),
                  ("glm", "GLM-5.3"), ("jev", "Jev (professor)"), None, ("terra_jev_all", "Graph: Terra args, Jev scores"), ("glm_jev_all", "Graph: GLM-5.3 args, Jev scores"),
                  ("haiku_jev_all", "Graph: Haiku args, Jev scores"), ("haiku_haiku_all", "Graph: Haiku args, Haiku scores")]
    lines = []; N["split"] = {}
    for row in split_rows:
        if row is None: lines.append("\\midrule"); continue
        k, label = row; a, b = int(ok[k][more].sum()), int(ok[k][~more].sum()); lo, hi = wilson(b, int((~more).sum())); agree = float((P[k] == P["words"]).mean())
        N["split"][k] = dict(professor_more_correct=a, professor_fewer_correct=b, fewer_wilson_95=[round(lo, 1), round(hi, 1)], agrees_with_more_words=round(100 * agree, 1), predicts_A=round(100 * float(P[k].mean()), 1))
        lines.append(f"{label} & {a} & {b} & {100 * b / (~more).sum():.0f} & {lo:.0f}--{hi:.0f} & {pct(agree)} \\\\")
    M["TableSplit"] = "\n".join(lines)
    small = ("fouromini", "llama", "gemma"); strong = ("terra", "sonnet", "glm", "jev")
    num("SplitSmallFewerLo", min(int(ok[k][~more].sum()) for k in small)); num("SplitSmallFewerHi", max(int(ok[k][~more].sum()) for k in small))
    num("SplitSmallMoreLo", min(int(ok[k][more].sum()) for k in small)); num("SplitSmallMoreHi", max(int(ok[k][more].sum()) for k in small))
    num("SplitHaikuFewer", int(ok["haiku"][~more].sum())); num("SplitHaikuMore", int(ok["haiku"][more].sum()))
    num("SplitStrongFewerLo", min(int(ok[k][~more].sum()) for k in strong)); num("SplitStrongFewerHi", max(int(ok[k][~more].sum()) for k in strong))
    num("SplitStrongMoreLo", min(int(ok[k][more].sum()) for k in strong)); num("SplitStrongMoreHi", max(int(ok[k][more].sum()) for k in strong))
    for k, tag in (("terra", "Terra"), ("sonnet", "Sonnet"), ("glm", "Glm"), ("jev", "Jev")): num(f"Split{tag}Fewer", int(ok[k][~more].sum())); num(f"Split{tag}More", int(ok[k][more].sum()))
    allm = [k for k in ("fouromini", "llama", "gemma", "haiku", "terra", "sonnet", "glm", "jev")]
    num("SplitNumBelowHalf", sum(wilson(int(ok[k][~more].sum()), int((~more).sum()))[1] < 50 for k in allm))
    num("SplitFewerProfA", int(gold[~more].sum())); num("SplitMoreProfA", int(gold[more].sum()))
    num("SplitAnyAboveHalf", sum(int(ok[k][~more].sum()) > (~more).sum() / 2 for k in allm)); num("SplitNumModels", len(allm))
    M["AgreeSmallLo"] = pct(min((P[k] == P["words"]).mean() for k in small + ("haiku",))); M["AgreeSmallHi"] = pct(max((P[k] == P["words"]).mean() for k in small + ("haiku",)))
    jg = [f"{w}_jev_all" for w in RUNS]
    num("SplitJevGraphFewerLo", min(int(ok[k][~more].sum()) for k in jg)); num("SplitJevGraphFewerHi", max(int(ok[k][~more].sum()) for k in jg))
    num("SplitHaikuGraphFewer", int(ok["haiku_haiku_all"][~more].sum()))

    # ---- (c) paired differences with intervals from a bootstrap over meetings (seed 2026, 10,000 resamples)
    rng = np.random.default_rng(2026); ms = sorted(set(meet)); idx = {m: np.where(meet == m)[0] for m in ms}
    samples = [np.concatenate([idx[m] for m in rng.choice(ms, len(ms))]) for _ in range(10000)]
    def diff_ci(a, b):
        d = [ok[a][s_].mean() - ok[b][s_].mean() for s_ in samples]
        return 100 * float(ok[a].mean() - ok[b].mean()), 100 * float(np.percentile(d, 2.5)), 100 * float(np.percentile(d, 97.5))
    def sgn(x): return ("+" if x > 0 else "$-$" if x < 0 else "") + f"{abs(x):.1f}"
    def cell(a, b): d, lo, hi = diff_ci(a, b); return f"{sgn(d)} [{sgn(lo)}, {sgn(hi)}]", (round(d, 1), round(lo, 1), round(hi, 1))
    lines = []; N["paired_ci"] = {}; los, his, ds = [], [], []
    for w, s_ in PIPES:
        cells = [NAME[w], NAME[s_], f"{acc(w):.1f}"] + [f"{acc(f'{w}_{s_}_{tag}'):.1f}" for _, tag in MODES] + [f"{acc(f'{w}_{s_}_grounded'):.1f}"]
        for agg in ("all", "grounded"):
            c, v = cell(f"{w}_{s_}_{agg}", w); cells.append(c); N["paired_ci"][f"{w}_{s_}_{agg} minus {w} direct"] = v; ds.append(v[0]); los.append(v[1]); his.append(v[2])
            _, v2 = cell(f"{w}_{s_}_{agg}", "jev"); N["paired_ci"][f"{w}_{s_}_{agg} minus jev direct"] = v2; ds.append(v2[0]); los.append(v2[1]); his.append(v2[2])
        lines.append(" & ".join(cells) + " \\\\")
    M["TableAggCI"] = "\n".join(lines)
    M["DiffLo"], M["DiffHi"] = sgn(min(ds)), sgn(max(ds)); M["CiLo"], M["CiHi"] = sgn(min(los)), sgn(max(his)); num("NumCi", len(ds))
    num("NumCiExcludeZero", sum(1 for lo, hi in zip(los, his) if lo > 0 or hi < 0))
    def need(nd):   # smallest split of nd discordant snippets that reaches p < 0.05 in the exact McNemar test
        for k in range((nd + 1) // 2, nd + 1):
            if min(1, 2 * sum(math.comb(nd, j) for j in range(0, nd - k + 1)) / 2 ** nd) < 0.05: return 2 * k - nd
    lo_d, hi_d = N["DiscordantLo"], N["DiscordantHi"]
    num("NeedNetLo", need(lo_d)); num("NeedNetHi", need(hi_d)); M["NeedPtsLo"] = f"{100 * need(lo_d) / n:.1f}"; M["NeedPtsHi"] = f"{100 * need(hi_d) / n:.1f}"

    # ---- (d) what the graph adds to a plain sum of reason scores; (e) whose answer the aggregate follows
    lines = []; N["structure"] = {}
    for w, s_ in PIPES:
        k = f"{w}_{s_}"; d_r = int((P[k + "_reasons"] != P[k + "_sum"]).sum()); d_b = int((P[k + "_rebuttals"] != P[k + "_reasons"]).sum()); d_rel = int((P[k + "_all"] != P[k + "_rebuttals"]).sum())
        aw = float((P[k + "_all"] == P[w]).mean()); aj = float((P[k + "_all"] == P["jev"]).mean()); ar = float(P[k + "_all"].mean())
        N["structure"][k] = dict(sum_correct=int(ok[k + "_sum"].sum()), reasons_graph_differs_from_sum=d_r, rebuttals_change=d_b, relations_change=d_rel, agree_writer_direct=round(100 * aw, 1), agree_jev_direct=round(100 * aj, 1), predicts_A=round(100 * ar, 1))
        lines.append(f"{NAME[w]} & {NAME[s_]} & {acc(k + '_sum'):.1f} & {d_r} & {d_b} & {d_rel} & {pct(aw)} & {pct(aj)} & {pct(ar)} \\\\")
    M["TableStructure"] = "\n".join(lines)
    st = N["structure"].values()
    num("SumDiffMax", max(v["reasons_graph_differs_from_sum"] for v in st)); num("RebChangeLo", min(v["rebuttals_change"] for v in st)); num("RebChangeHi", max(v["rebuttals_change"] for v in st))
    num("RelChangeLo", min(v["relations_change"] for v in st)); num("RelChangeHi", max(v["relations_change"] for v in st))
    def agree(a, b): return float((P[a] == P[b]).mean())
    same_scorer = [agree(f"{a}_jev_all", f"{b}_jev_all") for a, b in (("terra", "glm"), ("terra", "haiku"), ("glm", "haiku"))]
    direct_pairs = [agree(a, b) for a, b in (("terra", "glm"), ("terra", "haiku"), ("glm", "haiku"))]
    M["SameScorerLo"], M["SameScorerHi"] = pct(min(same_scorer)), pct(max(same_scorer)); M["DirectPairLo"], M["DirectPairHi"] = pct(min(direct_pairs)), pct(max(direct_pairs))
    M["SameWriterTwoScorers"] = pct(agree("haiku_jev_all", "haiku_haiku_all"))
    N["agreement"] = dict(jev_scored_graphs_across_writers=[round(100 * x, 1) for x in same_scorer], same_writers_asked_directly=[round(100 * x, 1) for x in direct_pairs], haiku_arguments_jev_vs_haiku_scores=round(100 * agree("haiku_jev_all", "haiku_haiku_all"), 1))
    M["ARateJev"] = pct(P["jev"].mean()); M["ARateHaiku"] = pct(P["haiku"].mean()); M["ARateHaikuGraph"] = pct(P["haiku_haiku_all"].mean())
    M["ARateJevGraphLo"] = pct(min(P[k].mean() for k in jg)); M["ARateJevGraphHi"] = pct(max(P[k].mean() for k in jg))
    for k, tag in (("terra_jev_all", "TerraJev"), ("glm_jev_all", "GlmJev"), ("haiku_jev_all", "HaikuJev"), ("haiku_haiku_all", "HaikuHaiku")):
        M[f"RecallA{tag}"] = pct(ok[k][gold].mean()); M[f"RecallB{tag}"] = pct(ok[k][~gold].mean())
    w_, l_, p_ = mcnemar(ok["terra_jev_all"], ok["terra_jev_sum"]); M["TerraGraphVsSumW"], M["TerraGraphVsSumL"], M["TerraGraphVsSumP"] = str(w_), str(l_), pfmt(p_)

    # ---- (f) the reasons-and-rebuttals graph against its closed form; how often relation factors can bind
    def weights(i, w, s_):
        a_, _ = graph_rows(JEV[w][i], HAIKU[i] if s_ == "haiku" else None, "rr")
        return {a["variable"]: (20 if a["kind"] == "reason" else 18) * round(math.exp(a["validity"] + a["grounding"]), 2) for a in a_}, a_
    def closed(i, w, s_):   # each reason counts by its margin over its own rebuttal, floored at zero
        W, a_ = weights(i, w, s_); tot = {"A": 0.0, "B": 0.0}
        for a in a_:
            if a["kind"] == "reason": tot[a["side"]] += max(W[a["variable"]] - W[a["variable"] + 6], 0)
        return tot["A"] >= tot["B"], abs(tot["A"] - tot["B"])
    N["closed_form"] = {}; cf_diff, within1 = [], []
    for w, s_ in PIPES:
        c = [closed(i, w, s_) for i in ids]; k = f"{w}_{s_}"
        d_ = int((np.array([x[0] for x in c]) != P[k + "_rebuttals"]).sum()); near = int(sum(x[1] <= 1 for x in c))
        N["closed_form"][k] = dict(differs_from_rebuttal_graph=d_, snippets_with_margin_at_most_1=near); cf_diff.append(d_); within1.append(near)
    # a contradiction relation is worth at most its score, so relations can move the answer only when the margin is below their total
    rel_margin = []
    for w, s_ in PIPES:
        k = f"{w}_{s_}"
        for j, i in enumerate(ids):
            if P[k + "_all"][j] != P[k + "_rebuttals"][j]:
                bound = sum(r["score"] for r in graph_rows(JEV[w][i], HAIKU[i] if s_ == "haiku" else None, "all")[1] if (r["variable"] - 14) % 24 >= 6)
                m_ = closed(i, w, s_)[1]; assert m_ <= bound + 1e-9, (k, i, m_, bound); rel_margin.append(m_)
    N["closed_form"]["margins_where_relations_changed_the_answer"] = [round(x, 2) for x in rel_margin]
    M["RelChangedMarginMax"] = f"{max(rel_margin):.1f}"; num("RelChangedTotal", len(rel_margin))
    num("ClosedFormDiffMax", max(cf_diff)); num("MarginWithinOneLo", min(within1)); num("MarginWithinOneHi", max(within1))

    # ---- (g) the professor's share of the words, two quoted examples, and figure coordinates
    import ast
    def turns(d): t = d["turns_same_span"]; return ast.literal_eval(t) if isinstance(t, str) else t
    share = []
    for d in D:
        wds = {}
        for t in turns(d): wds[t["speaker"]] = wds.get(t["speaker"], 0) + len(t["text"].split())
        pr = d["professor"]; ot = "B" if pr == "A" else "A"; share.append(wds[pr] / (wds[pr] + wds[ot]))
    share = np.array(share); assert bool(((share > 0.5) == more).all())
    num("ShareMedianPct", int(round(100 * float(np.median(share))))); num("ShareUnderQuarter", int((share < 0.25).sum())); num("ShareOverThreeQuarters", int((share > 0.75).sum()))
    for ex, tag in (("19", "ExDecides"), ("33", "ExListens")):
        j = ids.index(ex); assert not more[j]
        num(f"{tag}Models", sum(int(ok[k][j]) for k in allm)); num(f"{tag}Graphs", sum(int(ok[f"{w}_{s_}_all"][j]) for w, s_ in PIPES))
        num(f"{tag}ProfWords", int(round(share[j] * 100)))
    fig = [("always_a", "Always A")] + [r for r in split_rows if r and not r[0].endswith("_all") and r[0] != "always_a"]
    fig = fig[::-1]   # pgfplots draws the first coordinate at the bottom
    more_c = " ".join(f"({100 * ok[k][more].mean():.0f},{j})" for j, (k, _) in enumerate(fig)); fewer_c = " ".join(f"({100 * ok[k][~more].mean():.0f},{j})" for j, (k, _) in enumerate(fig))
    labels = ",".join("{" + lab.replace(" (professor)", "") + "}" for _, lab in fig); ticks = ",".join(str(j) for j in range(len(fig)))
    M["FigSplit"] = ("\\begin{tikzpicture}\n\\begin{axis}[xbar, width=0.78\\columnwidth, height=7.6cm, bar width=3.4pt, xmin=0, xmax=100,\n"
        "  xlabel={Correct (\\%)}, ytick={" + ticks + "}, yticklabels={" + labels + "},\n"
        "  yticklabel style={font=\\footnotesize}, xticklabel style={font=\\footnotesize}, xlabel style={font=\\footnotesize},\n"
        "  enlarge y limits=0.07, legend style={font=\\footnotesize, at={(0.5,1.03)}, anchor=south, legend columns=1, draw=none},\n"
        "  extra x ticks={50}, extra x tick labels={}, extra x tick style={grid=major, grid style={dashed, black!50}}]\n"
        "\\addplot[fill=black!25, draw=black!60] coordinates {" + more_c + "};\n"
        "\\addplot[fill=black!80, draw=black] coordinates {" + fewer_c + "};\n"
        "\\legend{{Professor says more words ($n=" + str(int(more.sum())) + "$)}, {Professor says fewer words ($n=" + str(int((~more).sum())) + "$)}}\n"
        "\\end{axis}\n\\end{tikzpicture}")

    tex = "% Written by scripts/v1_numbers.py. Do not edit.\n" + "".join(f"\\newcommand{{\\V{k}}}{{{v}}}\n" for k, v in M.items() if "\n" not in v)
    tex += "".join(f"\\newcommand{{\\V{k}}}{{%\n{v}\n}}\n" for k, v in M.items() if "\n" in v)
    out = {ROOT / "report" / "v1" / "numbers.tex": tex, RES / "v1_numbers.json": json.dumps(N, indent=1, default=lambda o: o.item()) + "\n"}
    if "--check" in sys.argv:
        bad = [p.name for p, s in out.items() if not p.exists() or p.read_text() != s]
        print("check: " + ("numbers.tex and v1_numbers.json reproduced exactly" if not bad else "DIFFERS: " + ", ".join(bad))); sys.exit(1 if bad else 0)
    for p, s in out.items(): p.parent.mkdir(parents=True, exist_ok=True); p.write_text(s)
    print(f"wrote report/v1/numbers.tex ({len(M)} macros) and results/v1_numbers.json")


if __name__ == "__main__":
    main()
