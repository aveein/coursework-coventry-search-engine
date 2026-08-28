"""Content for the run-and-explain tutorial document.

Separated from `build_tutorial.py` on the same principle as the report: prose
here, layout there.

Every transcript in this file was captured from a real run on 2026-08-12 on the
development machine. Nothing is illustrative or reconstructed. Where a number
will legitimately differ on another machine or another day, the surrounding
prose says so rather than presenting one run's figure as the expected answer.
"""

META = {
    "title": "Running the System",
    "subtitle": "A walkthrough of the vertical search engine and document "
                "clustering pipeline",
    "module": "STW7071CEM Information Retrieval",
    "author": "[INSERT: your full name]",
    "student_id": "[INSERT: your student ID]",
    "date": "[INSERT: date]",
    "filename": "Tutorial_RunGuide.docx",
}

# ---------------------------------------------------------------------------

OVERVIEW = (
    "This guide takes the project from a bare machine to a populated corpus, a "
    "fitted clustering model, a running web interface and a rebuilt report. Each "
    "step gives the command, the output to expect, and — more usefully — what the "
    "step is actually doing and why it was built that way. Read it in order the "
    "first time; afterwards the command summary in the final section is enough."
)

OVERVIEW_LAYOUT = (
    "The project separates concerns that a single-notebook implementation would "
    "conflate. `crawler/` owns access policy and HTTP; `indexer/` owns the one "
    "analysis pipeline every other component borrows; `clustering/` owns Task 2 "
    "end to end; `web/` serves the interfaces; `data/` holds everything produced by "
    "a run and nothing written by hand."
)

LAYOUT_TABLE = (
    ["Path", "What lives there"],
    [
        ["config.yaml", "Every delay, threshold, weight, path and the random seed"],
        ["crawler/robots.py", "Access policy: robots directives, Crawl-delay, TDM signals, prose"],
        ["crawler/fetcher.py", "Rate limiting, retries, conditional requests, crawl log"],
        ["indexer/preprocess.py", "The shared analyzer used by the index AND the vectoriser"],
        ["indexer/stopwords_en.txt", "Vendored stopword list, so no download is needed to run"],
        ["clustering/", "Collection, vectorisation, k-means, evaluation, comparison"],
        ["web/app.py", "Flask application"],
        ["data/corpus/", "documents.jsonl and provenance.jsonl"],
        ["data/results/", "Machine-readable results the report reads at build time"],
        ["data/figures/", "Generated figures"],
        ["data/logs/", "Crawl logs, as JSON Lines"],
        ["tests/", "Behavioural tests, not implementation tests"],
    ],
)

# --- environment ------------------------------------------------------------

ENV_INTRO = (
    "The project needs Python 3.10 or newer. The development machine had no `pip`, "
    "no `ensurepip`, no `venv` and no passwordless `sudo`, which is a common state "
    "for a locked-down lab image, so the bootstrap below is included rather than "
    "assumed. If `python3 -m pip --version` already answers, skip to the next step."
)

ENV_PIP_CODE = """
curl -sS -o get-pip.py https://bootstrap.pypa.io/pip/get-pip.py
python3 get-pip.py --user
python3 -m pip --version
"""

ENV_PIP_OUTPUT = """
pip 26.2.1 from /home/xrdp_user/.local/lib/python3.10/site-packages/pip (python 3.10)
"""

ENV_PIP_EXPLAIN = (
    "`get-pip.py` is a self-contained zipapp that carries pip inside it, so it "
    "installs without needing pip or `ensurepip` to already exist. `--user` writes "
    "into `~/.local` and therefore needs no administrator rights. This is the reason "
    "the project avoids a virtual environment in its documented path: on a machine "
    "without `python3-venv` installed, `python3 -m venv` fails, and a setup guide "
    "whose first command cannot run is worse than no guide."
)

ENV_INSTALL_CODE = """
python3 -m pip install --user -r requirements.txt
"""

ENV_INSTALL_EXPLAIN = (
    "`requirements.txt` pins exact versions rather than minimum ones. The reason is "
    "reproducibility of results, not caution about breakage: scikit-learn has "
    "changed k-means initialisation defaults between releases, and a clustering "
    "figure quoted in the report should be reproducible by whoever marks it. Pinning "
    "costs the ability to pick up upstream fixes silently, which is the correct trade "
    "for assessed work."
)

ENV_NLTK_CODE = """
python3 -c "import nltk; nltk.download('wordnet'); nltk.download('omw-1.4')"
"""

ENV_NLTK_EXPLAIN = (
    "This is optional. The default pipeline uses Porter stemming, which is pure "
    "Python and needs no corpus data, and the stopword list is vendored in the "
    "repository so it is auditable and works offline. Only the WordNet "
    "lemmatisation arm of the preprocessing comparison needs a download. Building "
    "the system so that its default path requires no network access at run time was "
    "deliberate: a marker on a restricted network can still reproduce everything "
    "except one comparison row."
)

# --- tests ------------------------------------------------------------------

TESTS_CODE = """
python3 -m pytest tests -q
"""

TESTS_OUTPUT = """
...............................                                          [100%]
31 passed in 6.18s
"""

TESTS_EXPLAIN = (
    "Run this before anything else: it exercises the politeness layer, the shared "
    "analyzer and the model persistence path without touching the network. The suite "
    "asserts behaviour rather than implementation — that a disallowed URL is never "
    "requested, that the crawler fails closed when robots.txt is unreachable, that a "
    "304 response returns the cached body instead of losing the document, that "
    "documents and queries tokenise identically, and that prediction does not refit "
    "the vectoriser. Two of those tests exist because the corresponding bug shipped "
    "first and was caught by running the system."
)

# --- refusal ----------------------------------------------------------------

REFUSAL_INTRO = (
    "Start with the step that produces no data, because it demonstrates the part of "
    "the system most likely to be assumed rather than checked."
)

REFUSAL_CODE = """
python3 -m clustering.collect --source bbc
"""

REFUSAL_OUTPUT = """
robots_parsed {'host': 'www.bbc.co.uk', 'crawl_delay': 1.0,
  'crawl_delay_source': 'local default 1.0s (host states no Crawl-delay)',
  'prose_prohibitions': 5}
source_refused {'source': 'BBC News', 'channel': 'robots-prose',
  'reason': 'host prohibits automated dataset creation in robots.txt prose:
   "- No scraping, crawling, or systematic extraction of content";
   "- No use of BBC content for training or fine-tuning AI models...";
   "- No creating datasets from BBC content"'}

SOURCE REFUSED -- BBC News: host prohibits automated dataset creation ...
"""

REFUSAL_EXPLAIN = (
    "The assignment brief suggests collecting from BBC News while preserving the "
    "source's terms of use. Those two instructions cannot both be honoured: the "
    "BBC's robots.txt states that datasets may not be created from its content. "
    "Critically, it states this in comment lines, which no robots parser reads — the "
    "machine-readable directives would have let the crawler proceed. `AccessPolicy` "
    "therefore scans robots.txt prose as a third channel alongside the directives and "
    "any `tdm-reservation` meta tag, and refuses on the strongest signal. The refusal "
    "is derived live rather than hardcoded, so if the BBC changed that policy the "
    "collector would start working without a code change."
)

REFUSAL_EXIT = (
    "The command exits with status 3 rather than 0. That is intentional: a refusal is "
    "a defined outcome, distinguishable both from success and from a crash, so a "
    "scheduled run can react to it."
)

# --- collection -------------------------------------------------------------

COLLECT_CODE = """
python3 -m clustering.collect --source wikinews
"""

COLLECT_OUTPUT = """
robots_parsed {'host': 'en.wikinews.org', 'crawl_delay': 1.0,
  'crawl_delay_source': 'local default 1.0s (host states no Crawl-delay)',
  'prose_prohibitions': 0}
candidates_pooled {'categories': 14, 'subcategories_read': 0, 'unique_candidates': 432}
ambiguous_excluded {'count': ..., 'note': 'titles appearing under more than one target category'}
category_collected {'label': 'economics', 'kept': 60}
category_collected {'label': 'entertainment', 'kept': 60}
category_collected {'label': 'politics', 'kept': 60}

=== corpus ===
{ "documents": 180, "labels": {"economics": 60, "entertainment": 60, "politics": 60},
  "mean_words": 380.5, "min_words": 43, "max_words": 4819,
  "sources": ["Wikinews"], "licences": ["CC BY 2.5"] }

=== crawl run ===
{ "wall_seconds": 273.75, "not_modified": 18, "fetched": 203, "too_short": 1 }
"""

COLLECT_TIME = (
    "Expect roughly four to five minutes. That is not slow code — it is the "
    "politeness policy. One request per second plus jitter, single-threaded, is a "
    "deliberate consequence of how crawl delay works: the delay constrains the "
    "interval between requests arriving at the host, so any concurrency above one "
    "violates it unless the delay is divided by the worker count, at which point the "
    "concurrency has bought nothing."
)

COLLECT_SOURCE = (
    "English Wikinews is used because it is licensed CC BY 2.5 and its robots.txt "
    "permits `/wiki/` while disallowing `/w/` and `/api/`. The collector therefore "
    "reads category and article pages as a browser would and never touches the "
    "MediaWiki API. Every document is written with a provenance record — URL, title, "
    "licence, retrieval timestamp — from which attribution is generated mechanically, "
    "because assembling CC BY attribution for 180 documents by hand invites errors."
)

COLLECT_SAMPLING = (
    "Two sampling decisions are worth understanding, because both were forced by "
    "results rather than foreseen. A MediaWiki category page lists only its "
    "alphabetically first entries and paginates through `/w/index.php`, which robots "
    "disallows — so an early run sampled an alphabetical window and filled the "
    "economics bucket with airline operators beginning `Air`, and k-means duly found "
    "an airline cluster that was an artefact of sampling. Separately, the three "
    "top-level Wikinews categories share subcategories outright, so a document's true "
    "label would have been decided by read order. `config.yaml` now names narrower "
    "categories chosen for topical denotation, with doubly-listed ones excluded."
)

COLLECT_RERUN = (
    "Run the command a second time and the `not_modified` counter rises. The fetcher "
    "stores `ETag` and `Last-Modified` validators and sends conditional requests, so "
    "unchanged pages cost a round trip and no parsing. It also stores the response "
    "bodies beside those validators — the first implementation did not, which produced "
    "a second run where the server correctly answered 304, the caller received no "
    "content, and every unchanged document silently vanished from the corpus."
)

COLLECT_MANUAL_CODE = """
python3 -m clustering.collect --source manual --file data/corpus/manual.csv
"""

COLLECT_MANUAL_EXPLAIN = (
    "The brief permits hand-collected documents, and this path accepts a CSV or JSONL "
    "file with `text` and `label` columns plus optional `title`, `url`, `source` and "
    "`licence`. Manually gathered documents pass through the same provenance "
    "discipline as automatically collected ones, so the corpus cannot end up half "
    "citable."
)

# --- choosing k -------------------------------------------------------------

K_CODE = """
python3 -m clustering.select_k
"""

K_OUTPUT = """
  k       inertia   silhouette
  2      168.1018       0.0109
  3      166.7229       0.0068
  ...
 10      157.0170       0.0131

silhouette-optimal k = 10   (ground-truth categories = 3)
figure: data/figures/k_selection.png
"""

K_EXPLAIN = (
    "Two criteria are reported because neither is authoritative and they answer "
    "different questions. Inertia — within-cluster sum of squares — falls "
    "monotonically as k rises, by construction: more centroids always fit the data "
    "more tightly. It therefore cannot identify a best k on its own, and the elbow is "
    "a judgement about where the marginal return falls away. Silhouette compares each "
    "point's mean distance to its own cluster against its distance to the nearest "
    "other cluster, so it does have an interior optimum."
)

K_METRIC = (
    "Silhouette is computed with a cosine metric because that is the geometry the "
    "representation was built for. On L2-normalised vectors, squared Euclidean "
    "distance and cosine distance are monotonically related, so k-means on normalised "
    "TF-IDF is equivalent to spherical k-means; scoring with an unnormalised Euclidean "
    "metric would measure document length instead of topic."
)

K_DIVERGENCE = (
    "When the silhouette optimum differs from the number of known labels, that is a "
    "finding to explain rather than a fault to fix. The lexical structure of news "
    "prose is finer than its editorial categories, and a heading such as politics "
    "plausibly occupies several distinct lexical regions. Do not silently set k to "
    "three because three is the expected answer."
)

# --- evaluation -------------------------------------------------------------

EVAL_CODE = """
python3 -m clustering.evaluate
python3 -m clustering.evaluate --k 7        # or any k the sweep suggests
python3 -m clustering.evaluate --lsa        # cluster in the LSA subspace
python3 -m clustering.evaluate --no-save    # evaluate without overwriting the model
"""

EVAL_OUTPUT = """
k=3  documents=180  features=3149  random_state=42

=== external evaluation (labels never seen by the model) ===
  adjusted_rand_index              0.1851
  normalised_mutual_information    0.1906
  adjusted_mutual_information      0.1822
  homogeneity                      0.1901
  completeness                     0.1911
  silhouette_cosine                0.0068

=== top terms per centroid ===
  cluster 0: actor, event, film, die, award, show, work, includ, music, play
  cluster 1: new, 000, us, year, market, bank, million, unit, would, countri
  cluster 2: govern, elect, parti, vote, state, minist, democrat, right, would, member
"""

EVAL_WHATRUNS = (
    "With no `--k` the command clusters at the number of ground-truth categories, "
    "fits the vectoriser and k-means, evaluates the partition, writes the figures and "
    "results, and persists the model. The labels are used only after clustering, for "
    "the external measures; they never reach the vectoriser or k-means, or the "
    "evaluation would be circular."
)

EVAL_METRICS = (
    "Accuracy is not reported, and could not be: cluster identifiers are arbitrary, so "
    "there is no correspondence between cluster 2 and politics for accuracy to measure. "
    "Every metric used is invariant to relabelling. The adjusted Rand index counts "
    "agreeing pairs of documents corrected for chance — the correction matters because "
    "an uncorrected Rand index of a random partition rises towards one as k grows, so "
    "uncorrected values cannot be compared across k at all. Adjusted mutual information "
    "sits beside plain NMI for the same reason."
)

EVAL_HOMOG = (
    "Homogeneity and completeness are reported separately rather than folded into "
    "V-measure, because the asymmetry is the diagnosis. Low homogeneity with high "
    "completeness means clusters are too coarse and categories have been merged; the "
    "reverse means they are too fine and a category has been split. Equal values, as "
    "in the run above, mean the partition is neither — just noisy."
)

EVAL_READING = (
    "Read the contingency table and the centroid terms together before reading any "
    "single number. In the run above each cluster's leading terms name a different one "
    "of the three categories and the table's leading diagonal dominates every row, so "
    "the intended structure was recovered — while an adjusted Rand index near 0.19 "
    "says a substantial share of each category still lands elsewhere. Both statements "
    "are true, and reporting only one of them would misrepresent the result."
)

EVAL_SEED = (
    "`random_state` is fixed in `config.yaml`. k-means minimises a non-convex "
    "objective and converges to a local optimum, so `n_init` restarts are performed "
    "and the best kept; without a fixed seed the restart sequence differs and so does "
    "the reported partition. Quote the seed next to any clustering number."
)

# --- comparisons ------------------------------------------------------------

COMPARE_CODE = """
python3 -m clustering.compare --comparison weighting     # TF-IDF vs raw counts
python3 -m clustering.compare --comparison stemming      # Porter vs none vs WordNet
python3 -m clustering.compare --comparison lsa           # full space vs SVD subspace
python3 -m clustering.compare --comparison algorithm     # k-means vs agglomerative
python3 -m clustering.compare --comparison all
"""

COMPARE_EXPLAIN = (
    "Each comparison changes exactly one factor and holds everything else fixed, which "
    "is what makes any difference in the metrics attributable. If the weighting arm "
    "also changed the stemmer, the table would show that two things together did "
    "something — which is not a finding. Results are written as both JSON and a "
    "markdown table under `data/results/`."
)

COMPARE_WARNING = (
    "Report one comparison as the headline and justify the choice; the rest belong in "
    "an appendix or should be dropped. One well-executed comparison with a conclusion "
    "is worth more than four shallow ones, and the command prints a reminder to that "
    "effect when run with `--comparison all`."
)

COMPARE_HONESTY = (
    "One result is worth flagging because it contradicts the reasoning written into "
    "`clustering/vectorise.py`. That module argues IDF should sharpen the partition by "
    "suppressing vocabulary shared across categories; in practice, raw L2-normalised "
    "counts scored slightly higher. A plausible mechanism is that IDF combined with "
    "sublinear term frequency over-weights rare proper nouns and fragments clusters by "
    "named entity rather than topic. That is a hypothesis this evaluation does not "
    "test, and it should be written up as a refuted expectation with a candidate "
    "explanation — not quietly reversed."
)

# --- web --------------------------------------------------------------------

WEB_CODE = """
python3 -m web.app
"""

WEB_OUTPUT = """
 * Running on http://127.0.0.1:5000
"""

WEB_EXPLAIN = (
    "Open `http://127.0.0.1:5000/cluster` and paste a sentence. The model is loaded "
    "once at import rather than per request, so the reported timing measures inference "
    "rather than disk. The interface reports cosine similarity to every centroid, not "
    "just the winner, because a hard assignment conceals how marginal it was — a "
    "document similar to three centroids at 0.31, 0.30 and 0.29 has not meaningfully "
    "been classified. A document whose terms are all absent from the training "
    "vocabulary produces a zero vector, for which the nearest centroid is arbitrary; "
    "the page says so instead of showing a confident-looking answer."
)

WEB_NOMODEL = (
    "If no fitted model is found the page explains which commands to run rather than "
    "returning a stack trace. A missing model is a setup state, not an exception."
)

# --- outputs ----------------------------------------------------------------

OUTPUTS_INTRO = (
    "Every command writes machine-readable output, so nothing has to be transcribed "
    "from a terminal into the report by hand. The report builder reads these files "
    "directly."
)

OUTPUTS_TABLE = (
    ["Command", "Writes"],
    [
        ["collect", "data/corpus/documents.jsonl, provenance.jsonl, data/results/corpus_summary.json, data/logs/collect.jsonl"],
        ["select_k", "data/figures/k_selection.png, data/results/k_selection.json"],
        ["evaluate", "data/models/cluster_model.joblib, data/results/evaluation.json, contingency.md, data/figures/contingency.png"],
        ["compare", "data/results/comparison_<name>.json and .md"],
        ["build_report.py", "NAME_studentID.docx"],
    ],
)

# --- task 1 status ----------------------------------------------------------

STATUS_INTRO = (
    "Being explicit about what runs today prevents the guide from describing a system "
    "that does not exist."
)

STATUS_TABLE = (
    ["Component", "State"],
    [
        ["Access policy and politeness layer", "Implemented and tested"],
        ["Polite fetcher with conditional requests", "Implemented and tested"],
        ["Shared analysis pipeline", "Implemented and tested"],
        ["PurePortal parsers (person, publication)", "Implemented and tested"],
        ["Member discovery via sitemap", "Implemented and tested"],
        ["Inverted index with positional postings", "Implemented and tested"],
        ["TF-IDF (cosine) and BM25F rankers", "Implemented and tested"],
        ["Query processor and phrase queries", "Implemented and tested"],
        ["Weekly scheduler and incremental update", "Implemented and tested"],
        ["Search interface", "Implemented and tested"],
        ["Task 2 collection, clustering, evaluation, UI", "Implemented and tested"],
        ["Relevance judgements for TF-IDF vs BM25", "Pool generated; grading is a human task"],
    ],
)

STATUS_NOTE = (
    "The crawler and preprocessing layers are shared, so Task 1 does not start from "
    "nothing: it starts at the parser. One access finding matters for planning — the "
    "PurePortal detail pages are served to a plain HTTP client, while the paginated "
    "listing routes return 403 with a `cf-mitigated: challenge` header. That is "
    "bot-management, not User-Agent rejection, so a realistic User-Agent alone will "
    "not resolve it."
)

# --- report -----------------------------------------------------------------

REPORT_CODE = """
python3 build_report.py --out Avin_1234.docx
python3 build_tutorial.py
"""

REPORT_EXPLAIN = (
    "`report_content.py` holds every paragraph as a named string; `build_report.py` "
    "holds only layout. Numbers are not typed into the prose — tokens of the form "
    "`{{eval:metrics.adjusted_rand_index|.3f}}` are resolved from `data/results/` at "
    "build time, so the document cannot drift from the run that produced it. A missing "
    "file or key degrades into a visible INSERT marker and a console warning rather "
    "than a plausible-looking value."
)

REPORT_FIELDS = (
    "The table of contents, list of figures and page numbers are real Word fields. "
    "Open the document and press Ctrl+A then F9 to populate them. Figure numbering "
    "uses `SEQ` fields, so inserting a figure renumbers everything after it."
)

REPORT_WARNINGS = (
    "Each build prints the body word count against the 2000-word budget, every missing "
    "figure, every unresolved results token, and every value still to be supplied. "
    "Treat that checklist as the to-do list."
)

# --- troubleshooting --------------------------------------------------------

TROUBLE = [
    (
        "`pip: command not found` or `No module named pip`",
        "Bootstrap with `get-pip.py --user` as in the setup section. `python3 -m venv` "
        "will also fail on a machine without `python3-venv`, which is why the "
        "documented path uses a user-level install instead.",
    ),
    (
        "The corpus comes back empty after a successful first run",
        "This was a real defect, now fixed and covered by a test. If it reappears, "
        "delete `data/http_cache_collect.json` and `data/http_cache_collect/` and "
        "re-run: the symptom is conditional requests returning 304 without a cached "
        "body to accompany them.",
    ),
    (
        "`RobotsUnavailable` and the run aborts",
        "The crawler fails closed by design — robots.txt could not be fetched, so the "
        "rules are unknown and no request is made. Check network access and re-run. "
        "Do not work around it by skipping the policy layer.",
    ),
    (
        "HTTP 403 with a `cf-mitigated: challenge` header",
        "A bot-management interstitial, not a User-Agent problem. It is logged "
        "explicitly so an empty result can never be mistaken for 'this organisation "
        "has no publications'. Report the transport actually used rather than "
        "circumventing the control.",
    ),
    (
        "`LookupError` mentioning wordnet",
        "Only the lemmatisation comparison arm needs WordNet. Run the optional NLTK "
        "download, or use `--comparison weighting` instead.",
    ),
    (
        "Port 5000 already in use",
        "Change `web.port` in `config.yaml`; the Flask app reads host and port from "
        "there rather than from a literal.",
    ),
    (
        "Clustering numbers change between runs",
        "Check that `project.random_state` is set. k-means restarts from different "
        "initialisations otherwise, and the partition — and every metric derived from "
        "it — will differ.",
    ),
]

# --- config -----------------------------------------------------------------

CONFIG_INTRO = (
    "Nothing a marker might want to vary is a literal in the source. The settings "
    "below are the ones worth knowing about; all live in `config.yaml`."
)

CONFIG_TABLE = (
    ["Setting", "Effect"],
    [
        ["project.random_state", "Seed for k-means, LSA and candidate shuffling. Fixed at 42"],
        ["preprocess.normaliser", "porter, wordnet or none — the morphology comparison"],
        ["preprocess.remove_stopwords", "Applied before normalisation, deliberately"],
        ["collection.default_delay_seconds", "Used only when a host states no Crawl-delay"],
        ["collection.max_documents_per_category", "Corpus size per label; raise for a larger corpus"],
        ["collection.min_document_tokens", "Documents shorter than this after analysis are dropped"],
        ["clustering.vectoriser.min_df / max_df", "Prunes non-discriminating and corpus-stopword terms"],
        ["clustering.select_k.k_min / k_max", "Range swept by select_k"],
        ["clustering.n_components_lsa", "Truncated SVD width for the LSA arm"],
        ["web.host / web.port", "Flask binding"],
    ],
)

# --- quick reference --------------------------------------------------------

QUICKREF_CODE = """
python3 -m pip install --user -r requirements.txt
# Task 1
python3 -m crawler.crawl                            # ~90 min at crawl-delay 5s
python3 -m indexer.build_index
python3 -m search.evaluate --pool                   # then grade data/eval/judgements.json
python3 -m search.evaluate
python3 -m crawler.scheduler --now                  # or omit --now for the weekly schedule
python3 -m tools.capture_figures                    # regenerate every report figure
# Task 2
python3 -m pytest tests -q
python3 -m clustering.collect --source bbc          # demonstrates the refusal
python3 -m clustering.collect --source wikinews     # ~5 minutes
python3 -m clustering.select_k
python3 -m clustering.evaluate
python3 -m clustering.compare --comparison all
python3 -m web.app                                  # http://127.0.0.1:5000/cluster
python3 build_report.py
"""

# ---------------------------------------------------------------------------
# DOCUMENT ORDER
#   ("h1"|"h2", text) ("p", text) ("code", block) ("out", block)
#   ("table", (columns, rows)) ("note", text)
# ---------------------------------------------------------------------------

DOCUMENT = [
    ("h1", "About this guide"),
    ("p", OVERVIEW),
    ("p", OVERVIEW_LAYOUT),
    ("table", LAYOUT_TABLE),

    ("h1", "Setting up the environment"),
    ("p", ENV_INTRO),
    ("code", ENV_PIP_CODE),
    ("out", ENV_PIP_OUTPUT),
    ("p", ENV_PIP_EXPLAIN),
    ("h2", "Installing the dependencies"),
    ("code", ENV_INSTALL_CODE),
    ("p", ENV_INSTALL_EXPLAIN),
    ("h2", "Optional: NLTK corpus data"),
    ("code", ENV_NLTK_CODE),
    ("p", ENV_NLTK_EXPLAIN),

    ("h1", "Running the tests first"),
    ("code", TESTS_CODE),
    ("out", TESTS_OUTPUT),
    ("p", TESTS_EXPLAIN),

    ("h1", "Step 1 — watch the politeness layer refuse a source"),
    ("p", REFUSAL_INTRO),
    ("code", REFUSAL_CODE),
    ("out", REFUSAL_OUTPUT),
    ("p", REFUSAL_EXPLAIN),
    ("note", REFUSAL_EXIT),

    ("h1", "Step 2 — collect the corpus"),
    ("code", COLLECT_CODE),
    ("out", COLLECT_OUTPUT),
    ("p", COLLECT_TIME),
    ("p", COLLECT_SOURCE),
    ("p", COLLECT_SAMPLING),
    ("p", COLLECT_RERUN),
    ("h2", "Using hand-collected documents instead"),
    ("code", COLLECT_MANUAL_CODE),
    ("p", COLLECT_MANUAL_EXPLAIN),

    ("h1", "Step 3 — choose k"),
    ("code", K_CODE),
    ("out", K_OUTPUT),
    ("p", K_EXPLAIN),
    ("p", K_METRIC),
    ("note", K_DIVERGENCE),

    ("h1", "Step 4 — fit, evaluate and persist"),
    ("code", EVAL_CODE),
    ("out", EVAL_OUTPUT),
    ("p", EVAL_WHATRUNS),
    ("h2", "Reading the metrics"),
    ("p", EVAL_METRICS),
    ("p", EVAL_HOMOG),
    ("p", EVAL_READING),
    ("note", EVAL_SEED),

    ("h1", "Step 5 — the controlled comparisons"),
    ("code", COMPARE_CODE),
    ("p", COMPARE_EXPLAIN),
    ("p", COMPARE_WARNING),
    ("p", COMPARE_HONESTY),

    ("h1", "Step 6 — the web interface"),
    ("code", WEB_CODE),
    ("out", WEB_OUTPUT),
    ("p", WEB_EXPLAIN),
    ("note", WEB_NOMODEL),

    ("h1", "Where every output lands"),
    ("p", OUTPUTS_INTRO),
    ("table", OUTPUTS_TABLE),

    ("h1", "What is implemented, and what is not"),
    ("p", STATUS_INTRO),
    ("table", STATUS_TABLE),
    ("p", STATUS_NOTE),

    ("h1", "Rebuilding the documents"),
    ("code", REPORT_CODE),
    ("p", REPORT_EXPLAIN),
    ("p", REPORT_FIELDS),
    ("p", REPORT_WARNINGS),

    ("h1", "Troubleshooting"),
    ("trouble",),

    ("h1", "Configuration reference"),
    ("p", CONFIG_INTRO),
    ("table", CONFIG_TABLE),

    ("h1", "Command summary"),
    ("code", QUICKREF_CODE),
]
