# Task 2 — exact commands, and the numbers to paste back

Run every command from the repository root. Each writes machine-readable output
under `data/results/` and figures under `data/figures/`, so nothing in the report
has to be transcribed by hand from a terminal.

## Full sequence

```bash
# 0. environment (once)
python3 -m pip install --user -r requirements.txt

# 1. demonstrate the politeness gate refusing a source on its stated terms
python3 -m clustering.collect --source bbc

# 2. collect the corpus  (~5 minutes; 1s delay + jitter per request)
python3 -m clustering.collect --source wikinews

# 3. choose k empirically
python3 -m clustering.select_k

# 4. fit, evaluate, persist
python3 -m clustering.evaluate

# 5. the controlled comparisons
python3 -m clustering.compare --comparison all

# 6. the test suite
python3 -m pytest tests -q

# 7. the web UI, for the screenshot
python3 -m web.app     # then open http://127.0.0.1:5000/cluster
```

Optional variants worth running if the sweep suggests them:

```bash
python3 -m clustering.evaluate --k 7          # cluster at the silhouette optimum
python3 -m clustering.evaluate --lsa          # cluster in the LSA subspace
python3 -m clustering.select_k --lsa
```

## What each step writes

| step | figures | results |
|---|---|---|
| collect | — | `results/corpus_summary.json`, `corpus/provenance.jsonl`, `logs/collect.jsonl` |
| select_k | `figures/k_selection.png` | `results/k_selection.json` |
| evaluate | `figures/contingency.png` | `results/evaluation.json`, `results/contingency.md` |
| compare | — | `results/comparison_<name>.{json,md}` |

## Numbers you must paste back to me

Nothing in the report should come from my run — news corpora change, and your
collection will differ from mine. Paste these and I will help you interpret them,
but the values must be yours.

**From `data/results/corpus_summary.json`**
1. `documents`, and the per-label counts
2. `mean_words`, `min_words`, `max_words`
3. From the run summary: `fetched`, `not_modified`, `wall_seconds`

**From the `--source bbc` run**
4. The full `SOURCE REFUSED` line, verbatim — this is the quotation for the
   ethics section

**From `data/logs/collect.jsonl`**
5. The `robots_parsed` line, showing `crawl_delay` and `crawl_delay_source`
6. The `ambiguous_excluded` count
7. The `candidates_pooled` lines (how many unique candidates per label)

**From `data/results/k_selection.json`**
8. The full k / inertia / silhouette table
9. `k_by_silhouette`

**From `data/results/evaluation.json`**
10. `features` (vocabulary size after min_df/max_df pruning)
11. All six external metrics plus `silhouette_cosine`
12. The contingency table
13. `cluster_terms` — the top-10 terms for each cluster
14. `cluster_sizes`

**From `data/results/comparison_*.md`**
15. Whichever single comparison you choose as the headline, as the full table

**From the web UI**
16. A screenshot of one assignment, showing the similarity-to-every-centroid
    table — ideally one where the top two rows are close, so the report can
    discuss marginal assignments honestly

**From `pytest`**
17. The pass count

## Things to be careful about when you write these up

- Cluster IDs are arbitrary. Never write "cluster 0 is economics"; write "cluster
  0, whose centroid terms are X, Y, Z, contains n of the m economics documents".
- Report the seed (`random_state: 42`) next to every clustering number.
- If your silhouette-optimal k differs from 3, that is a finding to explain, not
  a problem to hide. Section 6 of the report skeleton has the questions.
- Do not report a metric to more decimal places than the corpus can support. At
  n=180, three decimals on ARI is already generous.
