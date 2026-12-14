#!/usr/bin/env python3
"""Score a Wu-pipeline run made with a local model (wu_pipeline.py stages gen, zero, llm) on the rebuilt snippets.

The graph is built exactly as in analyze.py's Table 3 for the "Haiku arguments, Haiku scores" row:
reason weight P(valid) x P(grounded), rebuttal weight P(valid) x P(grounded), relation scores from the 1-5 Likert
answers divided by 5, solved with Wu's XOR factor graph. Here the model writes AND scores its own arguments, with
Wu's yes/no token-probability prompts, which is what the paper does.

  python3 scripts/score_local_wu.py --run work/qwen35_run --name "Qwen 3.5 4B" --out results/wu_graph_qwen35/results.json
Snippets that are not finished in every stage are left out, and the count is printed.
"""
import argparse, json, math
from pathlib import Path
import numpy as np
from factor_graph import xor
from analyze import mcnemar, L, ASPECTS

ROOT = Path(__file__).resolve().parent.parent
CLAUDE = ROOT / "results" / "wu_graph_claude"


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


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--run", default=str(ROOT / "work" / "qwen35_run"))
    ap.add_argument("--name", default="Qwen 3.5 4B"); ap.add_argument("--out"); a = ap.parse_args(); run = Path(a.run)
    rules = (ROOT / "work" / "rules.txt").read_text()
    D = [json.loads(l) for l in open(ROOT / "data" / "icsi_rebuilt_snippets.jsonl") if l.strip()]
    done = lambda st, i: (run / st / f"{i}.json").exists()
    D = [d for d in D if done("llm", d["id"]) and done("zero", d["id"])]
    ids = [d["id"] for d in D]; gold = np.array([d["professor"] == "A" for d in D]); n = len(ids)
    print(f"{a.name}: {n} of 150 snippets complete in gen, zero and llm stages; always-A scores {100 * gold.mean():.1f}% on them\n")
    S = {i: json.load(open(run / "llm" / f"{i}.json"))["aspects"] for i in ids}
    Z = {i: json.load(open(run / "zero" / f"{i}.json")) for i in ids}
    HZ = {}
    for k in range(3): HZ.update(json.load(open(CLAUDE / "zero_haiku" / f"zero_{k}.json")))
    HS = {i: json.load(open(CLAUDE / "scores" / f"{i}.json"))["aspects"] for i in ids}
    for i in ids:   # Haiku relation scores are stored as 1-5 integers; the local run already stores them divided by 5
        for x in ASPECTS:
            for key in ("similar", "contra_A", "contra_B"): HS[i][x][key] = [v / 5 for v in HS[i][x][key]]
    out, ok = {}, {}
    def rec(name, pred, ref=None):
        good = pred == gold; ok[name] = good; w, l, p = mcnemar(good, gold)
        e = dict(correct=int(good.sum()), n=n, acc=round(100 * good.mean(), 1), vs_always_A=dict(wins=w, losses=l, p=round(p, 4)))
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
    print("\nClaude Haiku on the same snippets, for comparison (committed results):")
    rec("Haiku zero-shot", np.array([HZ[i]["answer"] == "A" for i in ids]))
    for mode, nm in (("reasons", "reasons only"), ("rr", "reasons + rebuttals"), ("all", "all relations")):
        rec(f"Wu graph, {nm} (Haiku)", np.array([xor(*graph(HS[i], mode), rules) == "A" for i in ids]), "Haiku zero-shot")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True); json.dump(out, open(a.out, "w"), indent=1); print("\nwrote", a.out)


if __name__ == "__main__":
    main()
