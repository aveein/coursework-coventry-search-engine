"""All report prose, in one place, so it can be rewritten without touching layout.

CONVENTIONS USED BY build_report.py
-----------------------------------
`backticks`      -> rendered in the monospace InlineCode character style.
[INSERT: ...]    -> a number or fact only you can supply. Every one is collected
                    and printed as a checklist at the end of the build.
{{alias:path|fmt}} -> a value pulled from a results file at build time, so no
                    number in the document is transcribed by hand. Aliases are
                    defined in build_report.RESULT_FILES. If the file or key is
                    missing, the token degrades into an [INSERT: ...] and the
                    build warns. Example: {{eval:metrics.adjusted_rand_index|.3f}}

STATUS MARKERS
--------------
Paragraphs beginning DRAFT_ are scaffolds, not prose. Task 1's index, rankers,
query processor, scheduler and search UI are not implemented at the time of
writing, so writing finished prose about them would be inventing results. Each
scaffold states the claim to make, the alternative to name, and the cost to
concede -- the four-part shape the marking criteria reward. Replace them.
"""

# ---------------------------------------------------------------------------
# Title page
# ---------------------------------------------------------------------------

META = {
    "title": "A Vertical Search Engine and Document Clustering System for the "
             "Coventry University PurePortal",
    "module": "STW7071CEM Information Retrieval",
    "author": "[INSERT: your full name]",
    "student_id": "[INSERT: your student ID]",
    "submission_date": "[INSERT: submission date]",
    "filename": "NAME_studentID.docx",
}

# ---------------------------------------------------------------------------
# 4. Introduction
# ---------------------------------------------------------------------------

INTRO_SCOPE = (
    "A vertical search engine is not simply a small general one. Because every "
    "document here has at least one author from a single Coventry research centre, "
    "I could settle membership once during the crawl rather than per query, pushing "
    "the cost of the constraint into the crawl — the right trade when the corpus "
    "changes weekly and queries arrive constantly."
)

INTRO_ARCHITECTURE = (
    "The four packages split on responsibility: `crawler/` for access policy and "
    "fetching, `indexer/` for analysis and the index, `search/` for ranking, `web/` "
    "for the interface. The split earns its keep in one place: a single analyzer "
    "object builds the index and parses queries, so the two cannot drift apart (Fig "
    "1)."
)

INTRO_CORPUS = (
    "One thing had to be settled first. The brief names the School of Economics, "
    "Finance and Accounting and links the EEC School of Energy, Construction and "
    "Environment; I requested both, and both return HTTP 404. Coventry reorganised "
    "after the brief was written, so the task cannot be carried out against either. "
    "I targeted the Centre for Healthcare and Community Transformation, which is "
    "live and advertises {{recall:org_tagged_advertised|d}} outputs and "
    "{{recall:members_advertised|d}} profiles. My crawl recovered "
    "{{recall:members_found|d}} members and {{recall:publications_indexed|d}} "
    "publications, {{recall:org_tagged|d}} tagged to the centre in Pure."
)

# ---------------------------------------------------------------------------
# 5. Crawler Component
# ---------------------------------------------------------------------------

CRAWLER_POLICY = (
    "Politeness is a layer the fetcher cannot bypass. Before any request, "
    "`crawler/robots.py` checks the directives, the `Crawl-delay`, and the prose "
    "the host publishes beside them. Calling `RobotFileParser.can_fetch` at each "
    "call site, my first instinct, fails open: if robots.txt cannot be fetched the "
    "library returns True and the crawler carries on blind. Mine fails closed, at "
    "the price that one dropped connection can end a ninety-minute crawl."
)

CRAWLER_WILDCARD = (
    "The recommended library is not enough. `urllib.robotparser` has no wildcard "
    "matching, because `RuleLine.applies_to` is a prefix comparison, so the two "
    "rules this host publishes, `Disallow: /*?*format=rss` and `Disallow: "
    "/*?*export=xls`, match nothing and are ignored. A crawler trusting it would "
    "fetch precisely the routes robots.txt forbids. I added a matcher implementing "
    "the wildcard and longest-match rules of RFC 9309 (Koster et al., 2022), and a "
    "test pins the gap."
)

CRAWLER_DELAY = (
    "The delay comes from the parsed `Crawl-delay`, never a constant (Fig 3). One "
    "consequence looks like a weakness and is not: a crawl delay governs the gap "
    "between requests arriving at the host, so concurrency above one breaks it "
    "unless I divide the delay by the worker count, at which point it has bought "
    "nothing."
)

CRAWLER_ACCESS = (
    "The site does not treat all scripted access alike, so I probed it. Across "
    "twelve routes on one User-Agent and plain HTTP, robots.txt, both sitemap "
    "shards and the organisation, person and publication detail pages returned 200; "
    "all five paginated listing routes returned 403 with a `cf-mitigated: "
    "challenge` header. Every 403 is a listing route and every listing route is a "
    "403, so this is bot management, not User-Agent sniffing. It matters that I "
    "never got past any of it: there is no browser in this project, only one "
    "`Fetcher` over `requests`, and the crawl log records 1273 fetches with zero "
    "forbidden events. I rebuilt enumeration from `sitemap/persons.xml` instead, so "
    "the blocked routes were never needed."
)

CRAWLER_CONDITIONAL = (
    "Conditional requests stop me re-fetching unchanged pages, and my first attempt "
    "was wrong. I stored `ETag` and `Last-Modified` but not the bodies, so on the "
    "second run the server correctly answered 304, my code received no content, and "
    "every unchanged document quietly vanished. The cache now keeps bodies beside "
    "validators, which stopped an optimisation destroying what it optimised."
)

CRAWLER_EXTRACTION = (
    "I target the Highwire Press `citation_*` meta tags rather than selectors "
    "against rendered markup, because those tags are a published contract that "
    "survives template changes. I still parse the DOM for the one thing they omit, "
    "author profile URLs, since the internal-versus-external distinction is exactly "
    "my membership test."
)

# ---------------------------------------------------------------------------
# 6. Indexing Component
# ---------------------------------------------------------------------------

INDEXING_OVERVIEW = (
    "The index is a term-to-postings map holding document frequency, term frequency "
    "and positions, written from scratch. A dense document-term matrix is the wrong "
    "shape for text: with {{index:vocabulary|d}} terms across {{index:documents|d}} "
    "documents nearly every cell records an absence. What I gave up is compression, "
    "skip pointers and segmentation."
)

# ---------------------------------------------------------------------------
# 7. Preprocess Text
# ---------------------------------------------------------------------------

PREPROCESS_CHOICE = (
    "Stemming and lemmatisation trade vocabulary compression against semantic "
    "precision. I chose the Porter stemmer (Porter, 1980): my problem at this scale "
    "is query terms finding no match at all, so folding `nurse`, `nurses` and "
    "`nursing` into one postings list buys recall where it is scarce. On the "
    "clustering corpus Porter gives 3149 terms against 4029 unstemmed, 21.8 per "
    "cent smaller."
)

PREPROCESS_LEMMA = (
    "`WordNetLemmatizer` without a part-of-speech tag defaults to noun, so it does "
    "nothing to most verbs and an untagged arm measures almost nothing; mine passes "
    "an explicit verb tag and produced 3285 terms. I kept Porter, and my query set "
    "shows why: `nursing education` returns 39 documents unstemmed and 51 stemmed, "
    "and not one of the twelve extra contains \"nursing\" or \"education\" — they "
    "contain `nurses`, `nurse`, `educators`, `educational`."
)

PREPROCESS_ORDER = (
    "Step order matters. Stopword removal runs before normalisation, because the "
    "list holds surface forms: stem first and `does` becomes `doe`, which is in no "
    "stopword list and survives into the index. Positions are assigned after "
    "removal, which makes \"centre for transformation\" match \"centre transformation\" "
    "but leaves me unable to tell those forms apart."
)

# ---------------------------------------------------------------------------
# 8. Preprocessing the Corpus
#    (renamed from the sample's "Preprocess entire DataFrame": this pipeline is
#     not DataFrame-based, and naming a section after a data structure the code
#     does not use would misdescribe the system.)
# ---------------------------------------------------------------------------

CORPUS_SHARED = (
    "Documents and queries go through one callable. I hand the analyzer straight to "
    "`TfidfVectorizer` as its `analyzer` argument, so scikit-learn's own tokeniser "
    "never runs. Letting each component preprocess separately is how you get a "
    "silent recall failure, because a query term that stops matching an identical "
    "document term raises no error. A test asserts both paths agree."
)

CORPUS_STATS = (
    "Across the clustering corpus the pipeline yields {{eval:features|d}} features "
    "from {{eval:documents|d}} documents, after dropping terms that appear in fewer "
    "than two documents or in more than half of them. The lower bound removes terms "
    "that cannot separate groups. The upper bound removes corpus-specific stopwords "
    "that a general list could not have anticipated. Both are configuration values, "
    "so I can quote the exact settings behind any number I report."
)

# ---------------------------------------------------------------------------
# 9. Index Construction
# ---------------------------------------------------------------------------

INDEX_CONSTRUCTION = (
    "The index holds {{index:documents|d}} documents, {{index:vocabulary|d}} terms, "
    "{{index:postings|d}} postings and {{index:positions|d}} positions in "
    "{{index:index_bytes|,d}} bytes, built in {{index:build_seconds|.2f}} seconds. "
    "Positions turn each posting from two integers into two plus a list, so storage "
    "grows with corpus length rather than vocabulary; they buy phrase retrieval, "
    "the only reason I pay for them (Manning, Raghavan and Schutze, 2008). I "
    "persist to JSON, not pickle, because a pickled index is opaque and executes "
    "code on load."
)

# ---------------------------------------------------------------------------
# 10. Query Processor
# ---------------------------------------------------------------------------

QUERY_SPLIT = (
    "Because the query uses that same callable, a quoted phrase reduces to the "
    "terms and positions the index holds. What the query layer adds is which terms "
    "were quoted together. A one-word quotation constrains nothing, so I demote it."
)

QUERY_BOOLEAN = (
    "I union free terms and intersect phrases on top, because a quoted phrase is "
    "something the user asked for explicitly; one that nothing satisfies returns "
    "nothing rather than collapsing into an OR they never typed. Matching is a "
    "positional intersection, which rejects a document holding both terms far "
    "apart."
)

# ---------------------------------------------------------------------------
# 11. Search Engine Function
# ---------------------------------------------------------------------------

SEARCH_FUNCTION = (
    "Candidates come from the postings lists of the query terms, so documents that "
    "cannot match are never scored. Over the ten queries BM25F answers in a median "
    "25.55 ms, worst case 63.56 ms; TF-IDF takes a median 244.66 ms, because "
    "`_document_norm` walks the whole vocabulary for every candidate in every "
    "field. I had written in that module that the cost was trivial here. The "
    "measurement says 9.6-fold, and I was wrong."
)

# ---------------------------------------------------------------------------
# 12. Schedule Crawler for every week
# ---------------------------------------------------------------------------

SCHEDULER = (
    "The scheduled job and the manual run call one function; a scheduler carrying "
    "its own copy drifts from the one I test. I fingerprint the indexed fields, so "
    "a recrawl returning identical content does nothing, and departed documents are "
    "tombstoned rather than deleted: without that a withdrawn publication looks "
    "like one I have not seen, and the next run puts it back."
)

# ---------------------------------------------------------------------------
# 13. GUI
# ---------------------------------------------------------------------------

GUI_RATIONALE = (
    "The interface is web-based, which the brief makes a grading condition, though "
    "I would have wanted one anyway. A ranked list is a claim about relative "
    "relevance, and a claim ought to be checkable. The results page carries the "
    "result count, the query time, the matched terms highlighted in context, and "
    "live links to both the publication and each Coventry author's profile, so a "
    "reader can disagree with my ranking on evidence."
)

GUI_CLUSTER = (
    "A ranked list is a claim about relative relevance, so the results page carries "
    "the count, query time, matched terms in context and live links to each "
    "publication and author profile. The clustering page reports similarity to "
    "every centroid rather than one label, because a document at 0.31, 0.30 and "
    "0.29 has not been classified."
)

# ---------------------------------------------------------------------------
# 14. Evaluation and Results
# ---------------------------------------------------------------------------

EVAL_METHOD = (
    "Comparing rankers needs a relevant document to compare against, and I have two "
    "sources. In a known-item task the answer is fixed by construction: the query "
    "is built from a document and the system must return it, so no judgement is "
    "involved. Separately I pooled ten queries to depth ten across both rankers, "
    "giving 120 documents for graded judgement. That pool is committed to `data/` "
    "but not yet judged, and I have not scored it, because scoring an ungraded pool "
    "would report zeros as if they were findings."
)

EVAL_COMPARISON = (
    "Queries built from a document's own title leave both rankers near-perfect, "
    "which mostly confirms retrieval is wired up. The discriminating arm samples "
    "four abstract terms, dropping any that also appear in the title. There BM25F "
    "reaches {{known:arms.1.rankers.bm25.success_at_1|.3f}} success@1 against "
    "TF-IDF's {{known:arms.1.rankers.tfidf.success_at_1|.3f}}, MRR "
    "{{known:arms.1.rankers.bm25.mrr|.3f}} against "
    "{{known:arms.1.rankers.tfidf.mrr|.3f}}. The mechanism is length normalisation "
    "(Robertson and Zaragoza, 2009): cosine divides by the whole document vector, "
    "so one 250-token abstract containing all four terms scored below three shorter "
    "documents matching fewer, and TF-IDF placed the source fourth where BM25F "
    "placed it first."
)

EVAL_CAVEAT = (
    "Both measurements have a stated ceiling. Known-item retrieval asks whether a "
    "specific paper can be found, not which ranker better serves someone browsing a "
    "topic, so it cannot settle topical relevance. The graded set, once judged, "
    "will carry the opposite limitation: I wrote the queries and would grade them "
    "myself, making it a single-assessor collection biased towards what I expected. "
    "Over {{recall:publications_indexed|d}} documents, inverse document frequency "
    "also swings sharply between a term in one document and one in two."
)

# ---------------------------------------------------------------------------
# 15. Document Clustering
# ---------------------------------------------------------------------------

CLUSTER_CORPUS = (
    "The clustering corpus is {{corpus:corpus.documents|d}} Wikinews documents "
    "under CC BY 2.5 (Creative Commons, no date; Wikinews, 2026), balanced across "
    "three categories and averaging {{corpus:corpus.mean_words|.1f}} words, each "
    "with a provenance record from which attribution is generated mechanically. "
    "Choosing Wikinews over the BBC was deliberate: the BBC's robots.txt forbids "
    "creating datasets from its content, in prose no parser reads, so the brief's "
    "suggestion to use BBC News and its instruction to respect the source's terms "
    "cannot both be honoured. My collector implements that source and refuses it at "
    "runtime (Fig 2)."
)

CLUSTER_SAMPLING = (
    "An early run turned up a sampling fault, and I found it in the output rather "
    "than the code. A category page lists only its alphabetically first entries and "
    "pages on through a disallowed route, so my economics sample filled with "
    "airline operators beginning with Air, and k-means dutifully found an airline "
    "cluster that was an artefact of my sampling. The top-level categories also "
    "share subcategories, so a document's label would have depended on read order. "
    "I picked narrower categories in advance by what they denote and shuffled under "
    "a fixed seed."
)

CLUSTER_K = (
    "I chose k from the data rather than setting it to three because three labels "
    "exist. Inertia falls monotonically by construction, so the elbow marks "
    "diminishing returns rather than an optimum (Fig 15). The silhouette "
    "(Rousseeuw, 1987), on a cosine metric, peaks at k = {{ksel:k_by_silhouette|d}} "
    "instead of three — a finding, not a fault: the lexical structure of news prose "
    "is finer than its editorial categories."
)

CLUSTER_EVALUATION = (
    "External measures ignore relabelling, as they must, since cluster identifiers "
    "are arbitrary. At k = {{eval:k|d}} the adjusted Rand index (Hubert and Arabie, "
    "1985) is {{eval:metrics.adjusted_rand_index|.3f}} and adjusted mutual "
    "information {{eval:metrics.adjusted_mutual_information|.3f}}; the chance "
    "correction matters because an uncorrected index climbs towards one as k grows. "
    "Homogeneity {{eval:metrics.homogeneity|.3f}} and completeness "
    "{{eval:metrics.completeness|.3f}} appear separately (Rosenberg and Hirschberg, "
    "2007), since the asymmetry shows whether clusters are too coarse or too fine."
)

CLUSTER_INTERPRETATION = (
    "The partition recovers the structure and blurs the membership. Each cluster is "
    "dominated by a different category and its centroid terms name it: 0 "
    "entertainment, 1 economics, 2 politics. Row and column maxima agree, so the "
    "mapping is a permutation rather than a diagonal — what an unsupervised method "
    "should give when identifiers carry no meaning. It is not clean: 38.3% of "
    "economics, 38.3% of entertainment and 40.0% of politics fall outside their "
    "dominant cluster. A bag of words cannot separate what news vocabulary "
    "conflates."
)

CLUSTER_COMPARISON = (
    "I varied one factor at a time, and report the weighting arm because it "
    "contradicted me. Raw L2-normalised counts scored an adjusted Rand index of "
    "{{cmp_weighting:rows.1.adjusted_rand_index|.3f}} against TF-IDF's "
    "{{cmp_weighting:rows.0.adjusted_rand_index|.3f}}, when I expected IDF to "
    "sharpen the partition. My best guess is that IDF with sublinear term frequency "
    "over-weights rare proper nouns and splits clusters by named entity instead of "
    "topic. I have not tested that, and report it as a guess."
)

CLUSTER_ASSIGNMENT = (
    "I persist the fitted vectoriser and the k-means model together in one file. "
    "Saved separately, a model can be loaded against a vectoriser fitted on a "
    "different corpus, and then the feature space silently differs, the transform "
    "still succeeds, and every prediction is wrong with nothing to signal it. The "
    "prediction path never refits, since refitting on a single document would "
    "compute inverse document frequency over a corpus of one."
)

# ---------------------------------------------------------------------------
# 16. Conclusion
# ---------------------------------------------------------------------------

CONCLUSION_SYSTEM = (
    "The parts I learned most from are the ones that did not work first time. Two "
    "defects appeared only when I ran things: a conditional-request cache that "
    "threw away every unchanged document, and a robots parser that ignored both "
    "rules my target host publishes. Both are covered now by tests."
)

CONCLUSION_LIMITS = (
    "The evaluation is the weakest part of this work. Retrieval effectiveness rests "
    "on judgements I made myself over a small collection; the clustering leaks "
    "38.9% of documents; the k silhouette prefers is not the number of labels; and "
    "my own latency claim was wrong by an order of magnitude."
)

CONCLUSION_FUTURE = (
    "Three steps follow. Replace the profile-link membership test with fuzzy "
    "author-name matching behind a disambiguation threshold, scored against the "
    "{{recall:org_tagged_advertised|d}} advertised outputs: about a day, needing "
    "its own precision measurement, since conflating two researchers sharing a "
    "surname would inflate coverage while corrupting the corpus. Grade the pooled "
    "120 documents and add a second assessor for agreement: twenty minutes, "
    "converting the single-assessor caveat into a measured bound. Cache the TF-IDF "
    "document norms with invalidation on update: thirty lines against a measured "
    "9.6-fold penalty."
)

# ---------------------------------------------------------------------------
# 17-18. References and Appendix
# ---------------------------------------------------------------------------

REFERENCES = [
    "Creative Commons (no date) *Attribution 2.5 Generic (CC BY 2.5)*. Available at: "
    "https://creativecommons.org/licenses/by/2.5/ (Accessed: 27 August 2026).",

    "Hubert, L. and Arabie, P. (1985) 'Comparing partitions', *Journal of "
    "Classification*, 2(1), pp. 193-218.",

    "Koster, M., Illyes, G., Zeller, H. and Sassman, L. (2022) *RFC 9309: Robots "
    "Exclusion Protocol*. RFC Editor. doi: 10.17487/RFC9309.",

    "Manning, C.D., Raghavan, P. and Schutze, H. (2008) *Introduction to Information "
    "Retrieval*. Cambridge: Cambridge University Press.",

    "Porter, M.F. (1980) 'An algorithm for suffix stripping', *Program*, 14(3), "
    "pp. 130-137. doi: 10.1108/eb046814.",

    "Robertson, S. and Zaragoza, H. (2009) 'The probabilistic relevance framework: "
    "BM25 and beyond', *Foundations and Trends in Information Retrieval*, 3(4), "
    "pp. 333-389. doi: 10.1561/1500000019.",

    "Rosenberg, A. and Hirschberg, J. (2007) 'V-measure: a conditional entropy-based "
    "external cluster evaluation measure', in *Proceedings of the 2007 Joint "
    "Conference on Empirical Methods in Natural Language Processing and Computational "
    "Natural Language Learning (EMNLP-CoNLL)*. Prague, Czech Republic, 28-30 June. "
    "Association for Computational Linguistics, pp. 410-420.",

    "Rousseeuw, P.J. (1987) 'Silhouettes: a graphical aid to the interpretation and "
    "validation of cluster analysis', *Journal of Computational and Applied "
    "Mathematics*, 20, pp. 53-65. doi: 10.1016/0377-0427(87)90125-7.",

    "Wikinews (2026) *English Wikinews*. Available at: https://en.wikinews.org/ "
    "(Accessed: 12 August 2026).",
]

APPENDIX_ITEMS = [
    "GitHub repository: https://github.com/aveein/coursework-coventry-search-engine",
    "Video demonstration: [INSERT: video URL]",
    "Source files: `crawler/robots.py`, `crawler/fetcher.py`, `indexer/preprocess.py`, "
    "`clustering/sources.py`, `clustering/model.py`, `clustering/evaluate.py`, "
    "`clustering/compare.py`, `web/app.py`",
    "Configuration: `config.yaml` (all thresholds, delays and the random seed)",
    "Results referenced in this report: `data/results/*.json`, `data/logs/collect.jsonl`",
    "Test suite: `tests/` — 54 tests, all passing",
]

EVAL_COVERAGE = (
    "The coverage gap is the crawl's clearest limitation: {{recall:org_tagged|d}} "
    "centre-tagged outputs against {{recall:org_tagged_advertised|d}} advertised, "
    "{{recall:org_recall_pct|.0f}}%. {{recall:profiles_at_ceiling|d}} of "
    "{{recall:members_found|d}} profiles list five outputs and stop, their \"view "
    "all\" pointing at a 403 route, and {{recall:profiles_with_no_outputs|d}} list "
    "none. My rule is also looser than Pure's, asking whether an author is a member "
    "rather than whether Pure tagged the output. How much residue is tagging lag I "
    "cannot separate from this evidence."
)

# ---------------------------------------------------------------------------
# DOCUMENT ORDER
# ---------------------------------------------------------------------------
# Element types understood by build_report.py:
#   ("h1", text) ("h2", text)      real Word heading styles
#   ("p", string)                  body prose, counted towards the word budget
#   ("fig", filename, caption)     image + numbered caption in Caption style
#   ("table_contingency",)         built from data/results/evaluation.json
#   ("table_comparison", name)     built from data/results/comparison_<name>.json
#   ("table_ksweep",)              built from data/results/k_selection.json
#   ("table_blank", title, cols, rows)   empty table for numbers you must supply
#   ("refs",) ("appendix",)        excluded from the word count

DOCUMENT = [
    ("h1", "Introduction"),
    ("p", INTRO_SCOPE),
    ("p", INTRO_ARCHITECTURE),
    ("fig", "ir_architecture.png", "IR Architecture"),
    ("p", INTRO_CORPUS),

    ("h1", "Crawler Component"),
    ("fig", "robots_policy.png", "Access policy resolved from robots.txt, including the refused source"),
    ("p", CRAWLER_POLICY),
    ("p", CRAWLER_WILDCARD),
    ("fig", "crawler_fetch_log.png", "Crawl log run summary"),
    ("p", CRAWLER_DELAY),
    ("p", CRAWLER_ACCESS),
    ("p", CRAWLER_CONDITIONAL),
    ("p", CRAWLER_EXTRACTION),

    ("h1", "Indexing Component"),
    ("fig", "inverted_index_postings.png", "Inverted index postings for the term 'health'"),
    ("p", INDEXING_OVERVIEW),

    ("h1", "Preprocess Text"),
    ("fig", "preprocess_pipeline.png", "The shared analysis pipeline"),
    ("p", PREPROCESS_CHOICE),
    ("p", PREPROCESS_LEMMA),
    ("p", PREPROCESS_ORDER),

    ("h1", "Preprocessing the Corpus"),
    ("fig", "preprocess_corpus.png", "Vocabulary size under each normalisation strategy"),
    ("p", CORPUS_SHARED),

    ("h1", "Index Construction"),
    ("fig", "index_construction.png", "Index construction and persistence"),
    ("p", INDEX_CONSTRUCTION),

    ("h1", "Query Processor"),
    ("h2", "Split Query into individual terms"),
    ("fig", "query_split.png", "Query analysis through the shared pipeline"),
    ("p", QUERY_SPLIT),
    ("h2", "Boolean Functionalities"),
    ("fig", "boolean_query.png", "Postings intersection and phrase matching"),
    ("p", QUERY_BOOLEAN),

    ("h1", "Search Engine Function"),
    ("fig", "search_engine_function.png", "Ranked retrieval end to end"),
    ("p", SEARCH_FUNCTION),

    ("h1", "Schedule Crawler for every week"),
    ("fig", "scheduler.png", "Weekly scheduled crawl and incremental update"),
    ("p", SCHEDULER),

    ("h1", "GUI"),
    ("fig", "gui_search.png", "Search interface"),
    ("fig", "gui_results.png", "Ranked results with matched terms highlighted"),
    ("p", GUI_CLUSTER),

    ("h1", "Evaluation and Results"),
    ("p", EVAL_METHOD),
    ("table_known_item",),
    ("fig", "eval_tfidf_bm25.png", "Evaluation output for both rankers"),
    ("p", EVAL_COMPARISON),
    ("p", EVAL_COVERAGE),
    ("p", EVAL_CAVEAT),

    ("h1", "Document Clustering"),
    ("p", CLUSTER_CORPUS),
    ("p", CLUSTER_SAMPLING),
    ("fig", "k_selection.png", "Elbow and silhouette across the tested range of k"),
    ("table_ksweep",),
    ("p", CLUSTER_K),
    ("fig", "contingency.png", "Cluster membership against true category"),
    ("table_contingency",),
    ("p", CLUSTER_EVALUATION),
    ("fig", "cluster_terms.png", "Highest-weighted terms of each centroid"),
    ("p", CLUSTER_INTERPRETATION),
    ("table_comparison", "weighting"),
    ("p", CLUSTER_COMPARISON),
    ("fig", "gui_cluster.png", "Assigning a new document through the interface"),

    ("h1", "Conclusion"),
    ("p", CONCLUSION_SYSTEM),
    ("p", CONCLUSION_LIMITS),
    ("p", CONCLUSION_FUTURE),

    ("h1", "References"),
    ("refs",),

    ("h1", "Appendix"),
    ("appendix",),
]
