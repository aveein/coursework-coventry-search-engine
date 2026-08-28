# STW7071CEM — Vertical Search Engine and Document Clustering

Coursework implementation. Task 1 is a vertical search engine over the Coventry
University PurePortal; Task 2 is a document clustering system. Both share one
text-analysis pipeline and one politeness layer.

## Layout

```
config.yaml          every threshold, delay, weight and path
crawler/             robots/TDM policy, polite fetching, conditional requests
indexer/             the shared analysis pipeline (+ vendored stopword list)
clustering/          Task 2: collection, vectorisation, k-means, evaluation
web/                 Flask application
data/                corpus, provenance, models, figures, results, logs
tests/               pytest suite asserting IR behaviour
docs/                report skeleton and evidence checklist
```

## Setup

This project needs a Python 3.10+ interpreter with pip available. If `pip` is
missing (as on a bare Ubuntu image without `python3-venv`):

```bash
curl -sS -o get-pip.py https://bootstrap.pypa.io/pip/get-pip.py
python3 get-pip.py --user
```

Then:

```bash
python3 -m pip install --user -r requirements.txt
```

The stopword list is vendored in `indexer/stopwords_en.txt`, so no NLTK download
is required for the default (Porter) pipeline. The WordNet lemmatisation
comparison arm does need corpus data:

```bash
python3 -c "import nltk; nltk.download('wordnet'); nltk.download('omw-1.4')"
```

Run every command from the repository root.

## Task 2 — document clustering

### 1. Collect the corpus

```bash
python3 -m clustering.collect --source wikinews
```

Reads English Wikinews (CC BY 2.5) over `/wiki/` paths only, which is what that
host's robots.txt permits. Writes `data/corpus/documents.jsonl` and
`data/corpus/provenance.jsonl` — the latter carries the URL, title, licence and
retrieval timestamp needed to cite every document.

To see the politeness layer refuse a source on the basis of its stated terms:

```bash
python3 -m clustering.collect --source bbc
```

Hand-collected documents (CSV or JSONL with `text` and `label` columns):

```bash
python3 -m clustering.collect --source manual --file data/corpus/manual.csv
```

### 2. Choose k

```bash
python3 -m clustering.select_k
```

Writes `data/figures/k_selection.png` (elbow and silhouette) and
`data/results/k_selection.json`.

### 3. Fit, evaluate and persist

```bash
python3 -m clustering.evaluate            # k defaults to the number of categories
python3 -m clustering.evaluate --k 7      # or any k the sweep suggests
```

Writes `data/models/cluster_model.joblib` (vectoriser and k-means together),
`data/results/evaluation.json`, `data/results/contingency.md` and
`data/figures/contingency.png`.

### 4. Controlled comparison

```bash
python3 -m clustering.compare --comparison weighting     # TF-IDF vs raw counts
python3 -m clustering.compare --comparison stemming      # Porter vs none vs WordNet
python3 -m clustering.compare --comparison lsa           # full space vs SVD subspace
python3 -m clustering.compare --comparison algorithm     # k-means vs agglomerative
python3 -m clustering.compare --comparison all
```

Each writes a markdown table to `data/results/comparison_<name>.md`. Report one
as the headline comparison and justify the choice.

### 5. Assign a new document through the web UI

```bash
python3 -m web.app
```

Then open <http://127.0.0.1:5000/cluster>, paste a sentence, and the fitted model
assigns it to a cluster — reporting the cosine similarity to *every* centroid, so
a marginal assignment is visible rather than hidden behind a single label.

## Tests

```bash
python3 -m pytest tests -q
```

The suite asserts behaviour rather than implementation: that documents and
queries are tokenised identically, that stopwords are removed before stemming,
that a disallowed URL is never requested, that the crawler fails closed when
robots.txt is unavailable, that a 304 returns the cached body instead of losing
the document, and that the prediction path does not refit the vectoriser.

## Reproducibility

`config.yaml` fixes `random_state: 42`. k-means is initialisation-sensitive and
cluster identifiers are arbitrary, so results are only comparable across runs
with the seed held fixed. Every result file records the seed, the corpus size and
the representation it was produced under.

## Sources and licensing

The Task 2 corpus is drawn from English Wikinews under CC BY 2.5. Attribution for
each document is machine-generated from `data/corpus/provenance.jsonl`. The BBC
was considered and rejected: its robots.txt prohibits creating datasets from its
content, and `clustering/sources.py` enforces that refusal at runtime.

## Task 1 — vertical search engine

### 1. Crawl the centre's publications

```bash
python3 -m crawler.crawl                  # full run: ~90 min at the mandated 5s crawl-delay
python3 -m crawler.crawl --limit 40       # smoke run over the first N profiles
python3 -m crawler.crawl --members-only   # stop after building the member set
python3 -m crawler.crawl --from-checkpoint  # reuse data/corpus/members.json
```

The organisation's own `publications/` and `persons/` listing pages return HTTP 403
with a `cf-mitigated: challenge` header — bot management, not a User-Agent problem,
since detail pages on the same host are served to the same client. Enumeration is
therefore rebuilt from `sitemap/persons.xml`, which robots.txt advertises: every
profile is fetched and kept if it links to the target organisation. The member set is
checkpointed to `data/corpus/members.json` as it is built, so an interrupted run does
not start again.

A publication qualifies only if at least one author has a profile in that member set.
Membership is tested on profile URLs, never on author-name strings.

### 2. Build (or incrementally update) the index

```bash
python3 -m indexer.build_index            # incremental: add, update, tombstone
python3 -m indexer.build_index --rebuild
```

Positional postings per field (`title`, `abstract`, `authors`, `keywords`), persisted
as inspectable JSON. Change is detected by fingerprinting the indexed fields, so a
recrawl returning identical content is a no-op.

### 3. Search

```bash
python3 -m web.app                        # http://127.0.0.1:5000
python3 -m tools.query_demo --mode rank   # terminal equivalent
python3 -m tools.query_demo --mode phrase # positional phrase matching
```

Both rankers are switchable at query time — TF-IDF with cosine similarity, and BM25F
with per-field length normalisation applied *before* saturation.

### 4. Compare the rankers

```bash
python3 -m search.evaluate --pool         # writes data/eval/judgements.json
python3 -m web.app                        # then judge at /judge
python3 -m search.evaluate                # P@5, MAP, nDCG@10 for both rankers
python3 -m tools.capture_figures --only eval
```

Judgements are not generated automatically. A relevance judgement is an editorial act,
and producing one mechanically would make the comparison circular. The `/judge` page
makes doing it by hand tolerable: one pooled document at a time with its abstract,
`0`/`1`/`2` on the keyboard, saved after every decision.

Items are shuffled within each query under a fixed seed, so the display order does not
leak which ranker retrieved a document or at what rank. Judging in pool order would
show you the systems' opinions before forming your own, which is the bias pooling
exists to avoid.

### 5. Schedule the weekly recrawl

```bash
python3 -m crawler.scheduler --now        # run the pipeline once
python3 -m crawler.scheduler              # start the weekly schedule
```

### 6. Regenerate every report figure

```bash
python3 -m tools.capture_figures          # everything currently possible
python3 -m tools.capture_figures --list
```

Figures are produced by running the real commands and rendering their real output, or
by screenshotting the live interface with headless Chrome. A figure whose
prerequisites are missing is skipped with a stated reason rather than invented.
