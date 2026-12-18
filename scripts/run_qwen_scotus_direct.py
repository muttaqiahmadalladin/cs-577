#!/usr/bin/env python3
"""Qwen 3.5 4B asked directly ("which speaker has more power?") on the Supreme Court excerpts, under several conditions.

Same prompt and scoring as the zero stage of wu_pipeline.py (Wu et al.'s zero-shot prompt, first-token probability of A vs B).
Conditions, all on the 333 excerpts:
  masked        the released masked excerpt (repeats the zero stage of the graph run, as a check)
  masked_pm15   masked, with up to 15 transcript turns on each side (focal speakers only)
  masked_pm60   masked, with up to 60 turns on each side
  strict        masked, with every form of address removed (run_scotus_direct.py's strict condition)
  raw           unmasked text, with names and titles
  swap          masked, with the letters A and B swapped; the answer is mapped back before scoring

Needs an OpenAI-compatible server with qwen3.5:4b (see run_qwen_scotus_direct.sh). Resumable: stored answers are reused.
  python scripts/run_qwen_scotus_direct.py                 # all conditions, then the score table
  python scripts/run_qwen_scotus_direct.py --score-only
"""
import argparse, json, math, os, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wu_pipeline as W
from run_scotus_direct import load, strict_text, wilson
from perturb_and_metrics import perturb_snippet

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "qwen_scotus_direct"
CONDS = ["masked", "masked_pm15", "masked_pm60", "strict", "raw", "swap"]
SWAP = {"A": "B", "B": "A"}


def rows_for(cond):
    """(id, turns, gold, swapped) for every excerpt in this condition."""
    if cond == "raw": base, window = load("raw"), "turns_same_span"
    else: base, window = load("masked"), {"masked_pm15": "turns_pm15", "masked_pm60": "turns_pm60"}.get(cond, "turns_same_span")
    out = []
    for r in base:
        swapped = cond == "swap"
        if swapped: r = perturb_snippet(r, "letter_swap")
        turns = r[window]
        if cond == "strict": turns = [dict(t, text=strict_text(t["text"])) for t in turns]
        out.append((r["id"], turns, r["professor"], swapped))
    return out


def run(cond):
    OUT.mkdir(parents=True, exist_ok=True); path = OUT / f"{cond}.jsonl"
    seen = {json.loads(l)["id"] for l in path.read_text().splitlines() if l.strip()} if path.exists() else set()
    todo = [x for x in rows_for(cond) if x[0] not in seen]
    print(f"[{cond}] {len(seen)} done, {len(todo)} to do", flush=True); t0 = time.time()
    for k, (i, turns, gold, swapped) in enumerate(todo, 1):
        rec = W.zero_snippet({"id": i, "state": {"turns": turns}})
        p_a = rec["p_A"] if not swapped else 1 - rec["p_A"]   # back to the original letters
        with path.open("a") as f:
            f.write(json.dumps({"id": i, "cond": cond, "answer": rec["answer"], "p_A_original_letters": p_a}) + "\n")
        if k % 25 == 0 or k == len(todo): print(f"[{cond}] {k}/{len(todo)}  {(time.time() - t0) / k:.1f} s each", flush=True)


def score():
    gold = {r["id"]: r["professor"] for r in load("masked")}
    res, preds = {}, {}
    for cond in CONDS:
        path = OUT / f"{cond}.jsonl"
        if not path.exists(): continue
        P = {d["id"]: ("A" if d["p_A_original_letters"] >= 0.5 else "B") for d in map(json.loads, path.read_text().splitlines()) if d}
        preds[cond] = P; ids = [i for i in gold if i in P]; k = sum(P[i] == gold[i] for i in ids)
        lo, hi = wilson(k, len(ids))
        ra = [P[i] == "A" for i in ids if gold[i] == "A"]; rb = [P[i] == "B" for i in ids if gold[i] == "B"]
        res[cond] = dict(n=len(ids), correct=k, acc=round(100 * k / len(ids), 1), ci95=[round(100 * lo, 1), round(100 * hi, 1)],
                         recall_A=round(100 * sum(ra) / len(ra), 1), recall_B=round(100 * sum(rb) / len(rb), 1),
                         predicts_A=round(100 * sum(P[i] == "A" for i in ids) / len(ids), 1))
    base = preds.get("masked")
    if base:
        for cond, P in preds.items():
            ids = [i for i in P if i in base]
            res[cond]["answers_changed_vs_masked"] = round(100 * sum(P[i] != base[i] for i in ids) / len(ids), 1)
    graph_zero = ROOT / "results" / "wu_graph_qwen35_scotus" / "zero_shot"
    if base and graph_zero.exists():   # the repeat of the zero stage should give the same answers
        Z = {i: ("A" if json.loads((graph_zero / f"{i}.json").read_text())["p_A"] >= 0.5 else "B") for i in base}
        res["masked"]["same_as_graph_run_zero_stage"] = sum(Z[i] == base[i] for i in base)
    (OUT / "summary.json").write_text(json.dumps(res, indent=1))
    print("\nQwen 3.5 4B asked directly, Supreme Court excerpts (Justice is A in 166 of 333)")
    for c, m in res.items():
        print(f"  {c:12s} {m['correct']:3d}/{m['n']} = {m['acc']:5.1f}% [{m['ci95'][0]}, {m['ci95'][1]}]  R(A) {m['recall_A']}  R(B) {m['recall_B']}  "
              f"says A {m['predicts_A']}%  changed vs masked {m.get('answers_changed_vs_masked', '-')}%")
    print("wrote", OUT / "summary.json")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--conds", default=",".join(CONDS)); ap.add_argument("--score-only", action="store_true"); a = ap.parse_args()
    if not a.score_only:
        for c in a.conds.split(","): run(c)
    score()
