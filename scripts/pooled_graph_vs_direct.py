#!/usr/bin/env python3
"""Pool every Wu-graph run on the rebuilt snippets: full graph (all relations) minus asking the argument writer directly.

Five runs: Terra, GLM-5.3 and Haiku arguments scored by Jev, and Haiku and Qwen 3.5 4B scoring their own arguments. The runs share
the same 150 snippets, so each bootstrap draw resamples whole snippets (or whole meetings) and keeps the five runs together.
The same table compares each graph with the direct Jev question. Writes results/pooled_graph_vs_direct.json.

  python3 scripts/pooled_graph_vs_direct.py
"""
import json
import numpy as np
from analyze import ROOT, RES, jsonl, mcnemar
from factor_graph import xor
from score_local_wu import graph
from score_run import graph_rows

D = jsonl(ROOT / "data" / "icsi_rebuilt_snippets.jsonl"); ids = [d["id"] for d in D]; gold = np.array([d["professor"] == "A" for d in D])
rules = (ROOT / "work" / "rules.txt").read_text(); rng = np.random.default_rng(2026); N = 20000


def one_per_file(folder): return {i: json.load(open(folder / f"{i}.json", encoding="utf-8")) for i in ids}


def main():
    jev = lambda run: {d["id"]: d["answers"] for d in jsonl(RES / run / "jev_scores.jsonl")}
    solve = lambda rows: np.array([xor(*rows(i), rules) == "A" for i in ids]) == gold
    own = {"haiku": one_per_file(RES / "wu_graph_claude" / "scores"), "qwen": one_per_file(RES / "wu_graph_qwen35" / "scores")}
    for i in ids:
        for x in own["haiku"][i]["aspects"].values():
            for k in ("similar", "contra_A", "contra_B"): x[k] = [v / 5 for v in x[k]]   # stored as 1-5; the Qwen run is already divided
    J = {k: jev(r) for k, r in (("terra", "wu_graph_terra"), ("glm", "glm_run"), ("haiku", "wu_graph_claude"))}
    terra = {d["id"]: d["prediction"] for d in jsonl(RES / "wu_graph_terra" / "zero_shot.jsonl")}
    glm = {d["id"]: d["p_A"] for d in jsonl(RES / "glm_run" / "zero_shot.jsonl")}; qwen = one_per_file(RES / "wu_graph_qwen35" / "zero_shot"); haiku = {}
    for k in range(3): haiku.update(json.load(open(RES / "wu_graph_claude" / "zero_haiku" / f"zero_{k}.json")))
    direct = {"terra": np.array([terra[i] == "A" for i in ids]) == gold, "glm": np.array([glm[i] >= 0.5 for i in ids]) == gold,
              "haiku": np.array([haiku[i]["answer"] == "A" for i in ids]) == gold, "qwen": np.array([qwen[i]["p_A"] >= 0.5 for i in ids]) == gold}
    a4 = {d["id"]: d["answers"] for d in jsonl(RES / "jev_arm4.jsonl") if d["cond"] == "fixed"}
    jev_direct = np.array([a4[i]["professor_A"] >= a4[i]["professor_B"] for i in ids]) == gold
    runs = [("Terra arguments, Jev scores", "terra", solve(lambda i: graph_rows(J["terra"][i], "all"))), ("GLM-5.3 arguments, Jev scores", "glm", solve(lambda i: graph_rows(J["glm"][i], "all"))),
            ("Haiku arguments, Jev scores", "haiku", solve(lambda i: graph_rows(J["haiku"][i], "all"))), ("Haiku arguments, Haiku scores", "haiku", solve(lambda i: graph(own["haiku"][i]["aspects"], "all"))),
            ("Qwen arguments, Qwen scores", "qwen", solve(lambda i: graph(own["qwen"][i]["aspects"], "all")))]
    meet = np.array([d["meeting"] for d in D]); ms = sorted(set(meet)); groups = [np.where(meet == m)[0] for m in ms]
    by_snippet = rng.integers(0, len(ids), (N, len(ids)))
    by_meeting = [np.concatenate([groups[k] for k in rng.integers(0, len(ms), len(ms))]) for _ in range(N)]

    def interval(d):
        q = lambda b: [round(100 * float(x), 1) for x in np.percentile(b, [2.5, 97.5])]
        return dict(points=round(100 * float(d.mean()), 1), snippet_bootstrap_95=q(d[by_snippet].mean(1)), meeting_bootstrap_95=q([d[s].mean() for s in by_meeting]))
    out = {"runs": {}, "meetings": len(ms)}
    for name, w, g in runs:
        e = dict(graph=int(g.sum()), direct=int(direct[w].sum())); e["vs_direct"] = interval(g.astype(float) - direct[w]); e["wins"], e["losses"], p = mcnemar(g, direct[w]); e["mcnemar_p"] = round(p, 3)
        out["runs"][name] = e; print(f"{name:32s} graph {e['graph']}  direct {e['direct']}  {e['vs_direct']}  +{e['wins']}/-{e['losses']} p={e['mcnemar_p']}")
    out["pooled_vs_writer"] = interval(np.mean([g.astype(float) - direct[w] for _, w, g in runs], axis=0)); print("pooled, graph minus the writer asked directly:", out["pooled_vs_writer"])
    out["pooled_vs_jev"] = interval(np.mean([g.astype(float) - jev_direct for _, w, g in runs[:3]], axis=0)); print("pooled, three Jev-scored graphs minus Jev direct:", out["pooled_vs_jev"])
    json.dump(out, open(RES / "pooled_graph_vs_direct.json", "w"), indent=1)


if __name__ == "__main__":
    main()
