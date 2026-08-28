# STW7071CEM — Report Skeleton and Evidence Checklist

Working document. Not prose. Fill the "my answer" spaces in your own words; delete this file before submission.

**Constraints:** 2000 words, individual, `.docx`/`.pdf`, filename `NAME_studentID`.

**Referencing:** CU Harvard assumed — **CONFIRM against Campus 4.0 module guidance before writing.** Some Coventry modules specify APA 7th. This is a free deduction in a column that explicitly says "correctly referenced".

**Confirm with module leader — both change the budgets below:**
- Is the reference list excluded from the 2000 words? (Usually yes.)
- Do figure captions and table contents count? (Varies. If they count, drop every budget by ~8%.)

---

## Word budget tracker

| § | Section | Budget | Drafted | Final |
|---|---------|-------:|--------:|------:|
| 1 | Introduction and scope | 150 | | |
| 2 | Crawler design, politeness and ethics | 300 | | |
| 3 | Index construction and data structures | 250 | | |
| 4 | Pre-processing decisions | 200 | | |
| 5 | Ranking models: TF-IDF vs BM25 | 300 | | |
| 6 | Clustering: method, k selection, evaluation | 350 | | |
| 7 | Results and critical discussion | 250 | | |
| 8 | Limitations and future work | 150 | | |
| | **Total** | **1950** | | |
| 9 | References | excluded (confirm) | | |

**Exhibit budget: 5–6 maximum.** A 2000-word report cannot support more, and each one you include must be referred to in the body by number and interpreted. Recommended set:

1. Figure 1 — architecture / data-flow diagram (§2 or §3)
2. Table 1 — transport and politeness log summary (§2)
3. Table 2 — TF-IDF vs BM25 on the judged query set (§5)
4. Figure 2 — elbow + silhouette across k, one figure, two panels (§6)
5. Table 3 — cluster × true-label contingency table with ARI/NMI/homogeneity/completeness (§6)
6. Figure 3 — search UI screenshot with a real query (§7)

Anything else goes in an appendix, if appendices are permitted. Confirm that too.

---

## Write it in this order, not in reading order

1. §5 and §6 first — they depend on numbers you must generate, and they are where the marks concentrate.
2. §2 next — the politeness/ethics material is the strongest differentiator and needs room to breathe.
3. §3, §4 — mechanical, write fast.
4. §7 — only writable once 5 and 6 exist.
5. §1 and §8 last. An introduction written first always describes a report you didn't end up writing.

---

## Evidence checklist — what the code must emit

**None of this exists yet.** Task 1 is unbuilt; Task 2 is paused at the corpus-source decision. Treat this as the specification the code will be built against, then paste the real values back.

- [ ] Crawl log, one full run: pages fetched, 304-not-modified, skipped-by-robots, new/updated/tombstoned, wall time
- [ ] Log line showing `Crawl-delay` **read from robots.txt at runtime**, not hardcoded
- [ ] Transport table: which routes returned 200 to plain HTTP, which returned 403 `cf-mitigated: challenge`
- [ ] PurePortal `tdm-reservation` meta value
- [ ] BBC collector refusal log line (the policy gate declining the source)
- [ ] Corpus count vs the site's advertised 75 outputs / 117 profiles
- [ ] Vocabulary size, total postings, on-disk index size, index build time
- [ ] One worked postings example: real term, real df, real positions
- [ ] Vocabulary size × 3 conditions: stemmed / unstemmed / lemmatised
- [ ] Passing test asserting identical tokens via the doc path and the query path
- [ ] Judged query set: 10 queries, graded judgements, committed to `data/`
- [ ] P@5, MAP, nDCG@10 for TF-IDF and BM25
- [ ] One query where the two rankings differ, side by side
- [ ] Field weights used, and the values
- [ ] Elbow + silhouette across the k range
- [ ] Contingency table, clusters × true labels
- [ ] ARI, NMI, homogeneity, completeness
- [ ] Top-10 terms per cluster centroid
- [ ] The one controlled comparison, as a table, with a conclusion
- [ ] `random_state` value
- [ ] Search UI screenshot: real query, result count, query time in ms
- [ ] One retrieval failure you can trace to a stage

---

# §1 Introduction and scope — 150 words

**Claim to land:** you have correctly identified what a *vertical* search engine is, and why "at least one co-author from this centre" is a filtering problem at index time rather than a ranking problem at query time.

**Evidence:** final corpus count against the advertised 75 outputs / 117 profiles.

**Answer in your own words:**
- What distinguishes a vertical search engine from a general one beyond corpus size — and which of those distinctions actually apply to your system?
- Why enforce centre membership during crawling rather than as a query filter, and what does that cost when the membership set goes stale?

**Sources:** Manning, Raghavan & Schütze, *Introduction to Information Retrieval* (2008) ch. 1.
**Search terms:** vertical search engine definition; focused crawling Chakrabarti 1999; domain-specific search engine architecture.

---

# §2 Crawler design, politeness and ethics — 300 words

Carries disproportionate marks: it holds your honest account of the Cloudflare situation and the TDM-signal contrast.

**Claim to land:** politeness is a design constraint that propagates through the architecture, not a `time.sleep()` bolted on — and you found and honoured machine-readable access signals that most implementations ignore.

**Evidence:** parsed `Crawl-delay` log line; transport table; full crawl-log run summary; BBC refusal line; PurePortal `tdm-reservation` value.

**Answer in your own words:**
- Crawl-delay 5 forces concurrency to 1. Limitation of the implementation, or consequence of the policy? What would have to change about the *policy* to parallelise legitimately?
- You solved a bot-management challenge by rendering pages in a real browser. Where is the line between rendering a page as a browser does and evading a control the publisher deployed deliberately — and which side are you on? Argue it, don't assert it.
- Wikimedia allows `/wiki/` and disallows `/api/`; the BBC permits crawling structurally but forbids dataset creation in prose. What does that reveal about the limits of `robots.txt` as a consent mechanism?

**The BBC contradiction, for reference.** `https://www.bbc.co.uk/robots.txt` states verbatim: "No scraping, crawling, or systematic extraction of content"; "No creating datasets from BBC content"; "No text and data mining (TDM) under Article 4 of the EU Directive on Copyright in the Digital Single Market"; "The BBC reserves all rights in its content and expressly opts out of any statutory exceptions in any jurisdiction for text and data mining". The brief says collect from sites "such as BBC news websites, **but make sure you preserve their copyrights and terms of use**". The two halves contradict. RSS does not rescue it — the prohibition is on dataset creation, not on a transport. Coventry PurePortal, by contrast, serves `<meta name="tdm-reservation" content="0">`: an explicit non-reservation. Two publishers, two machine-readable signals, opposite answers, one crawler honouring both.

**Sources:** Koster's Robots Exclusion Protocol and RFC 9309; Thelwall & Stuart (2006) on web crawling ethics; Sun, Councill & Giles on large-scale robots.txt compliance; Manning et al. ch. 20.
**Search terms:** politeness policy web crawler; robots exclusion protocol RFC 9309; TDM reservation Article 4 DSM Directive; crawler ethics research data.

---

# §3 Index construction and data structures — 250 words

The rubric's Code column names exactly two things: a working crawler and construction of the inverted index. This is the report's half of the second one.

**Claim to land:** you chose a specific postings representation with a stated space/time trade-off, and positional postings are what make phrase queries possible rather than an optional extra.

**Evidence:** vocabulary size; total postings; on-disk index size; build time; one worked example — real term, real df, real positions.

**Answer in your own words:**
- What do positions cost in index size on *your* corpus, and what would you lose by dropping them?
- Why a dictionary of postings lists rather than a signature file, suffix array, or database table? Name what you gave up.
- At ~75 documents, at what size would this representation stop being reasonable, and what would you change first — compression, skip pointers, or on-disk segments?

**Sources:** Manning et al. ch. 1–2, 5; Zobel & Moffat (2006) "Inverted files for text search engines" (canonical survey, best single citation for the trade-off); Büttcher, Clarke & Cormack, *Information Retrieval: Implementing and Evaluating Search Engines*.
**Search terms:** inverted index postings list compression; variable byte encoding gamma coding postings; skip pointers inverted index.

---

# §4 Pre-processing decisions — 200 words

**Claim to land:** documents and queries pass through one shared function *by construction*, and stemming vs lemmatisation was decided on evidence from your corpus, not by convention.

**Evidence:** vocabulary size under three conditions; the passing doc-path/query-path equality test; one example token sequence through the pipeline.

**Answer in your own words:**
- What specifically breaks if the query and document pipelines diverge by one step? Give the failure, not the principle.
- Porter compresses vocabulary aggressively and destroys morphological precision. On ~75 documents, which matters more — and why does corpus size change the answer?
- `WordNetLemmatizer.lemmatize()` without a POS tag defaults to noun and silently no-ops on most verbs. Did you tag? If not, what did your "lemmatisation" condition actually measure?

**Sources:** Porter (1980) "An algorithm for suffix stripping" — cite the primary source, not a blog about it; Manning et al. ch. 2 §2.2.
**Search terms:** Porter stemmer evaluation retrieval effectiveness; stemming effect on retrieval Harman 1991; lemmatisation vs stemming information retrieval.

---

# §5 Ranking models and the TF-IDF vs BM25 comparison — 300 words

**Claim to land:** TF-IDF/cosine and BM25 differ in a specific, statable way — term-frequency saturation and document-length normalisation — and you can predict *from theory* whether that difference will show up on a corpus of short titles and abstracts, then check whether it did.

**Evidence:** judged query set in `data/`; P@5 / MAP / nDCG@10 for both rankers as one table; one query where the rankings differ, side by side; the field weights and their values.

**Answer in your own words:**
- `k1` controls saturation, `b` controls length normalisation. Your documents are short and similar in length. What does that predict about the size of the gap, and did the numbers agree?
- At 75 documents, IDF swings enormously between df=1 and df=2. How much of any difference could be noise, and what would make the comparison statistically meaningful?
- You weighted title above authors. Justify the specific ratio, not the direction. What happens at 10:1? At 1.1:1?
- If you implemented BM25F: why can't you get the same effect by multiplying term frequencies by a field weight *before* the saturation function?

**Sources:** Salton & Buckley (1988) "Term-weighting approaches in automatic text retrieval"; Robertson & Zaragoza (2009) *The Probabilistic Relevance Framework: BM25 and Beyond* (definitive, and contains BM25F); Spärck Jones (1972) for IDF's origin; Robertson (2004) "Understanding inverse document frequency"; Järvelin & Kekäläinen (2002) for nDCG; Manning et al. ch. 6–8.
**Search terms:** BM25 parameter tuning k1 b; BM25F field weighted retrieval; nDCG discounted cumulative gain.

---

# §6 Clustering: method, k selection and evaluation — 350 words

Largest budget: a whole learning outcome, and it holds the controlled comparison.

**Claim to land:** k was chosen empirically and the choice was interrogated against the three known labels rather than assumed to match them.

**Evidence:** elbow + silhouette figure; contingency table; ARI / NMI / homogeneity / completeness; top-10 terms per centroid; the controlled comparison table with a conclusion; the `random_state` value.

**Answer in your own words:**
- If silhouette peaks at a k other than 3, what is the data telling you? Consider that Economics and Politics news share vocabulary heavily, and that one true category may occupy two lexical regions.
- Homogeneity and completeness can diverge sharply. Which of yours is lower, and what does that asymmetry say about *which* categories bleed into each other?
- Cluster IDs are arbitrary. What does that mean for "assign a new document" — what exactly do you show the user, and how did you derive a human-readable cluster name without leaking ground-truth labels into an unsupervised method?
- Why ARI over raw Rand index, and why does NMI need adjustment for chance?
- K-means on TF-IDF uses Euclidean distance on a representation whose natural metric is cosine. Is that a problem? What does L2-normalising do to the objection?

**Sources:** Manning et al. ch. 16–17, especially §16.4 on evaluation — genuinely the best single treatment for this section; Hubert & Arabie (1985) for ARI; Vinh, Epps & Bailey (2010) for chance-adjusted information-theoretic measures; Rosenberg & Hirschberg (2007) for homogeneity/completeness/V-measure; Rousseeuw (1987) for silhouettes; Arthur & Vassilvitskii (2007) for k-means++; Steinbach, Karypis & Kumar (2000) comparing document clustering techniques; Deerwester et al. (1990) if you run the SVD/LSA comparison; Aggarwal & Zhai (2012) survey of text clustering.
**Search terms:** adjusted rand index chance correction; silhouette analysis choosing k; spherical k-means cosine similarity documents; curse of dimensionality k-means sparse text.

---

# §7 Results and critical discussion — 250 words

**Claim to land:** an integrated judgement about whether the system works, in which respects it fails, and what the numbers do *not* tell you.

**Evidence:** UI screenshot with a real query, result count and query time; crawl-log run summary; one retrieval failure you can explain.

**Answer in your own words:**
- Where does the system return a bad result, and is the cause the crawler, the preprocessing, or the ranker? Trace one failure to its stage.
- Your evaluation used judgements you made yourself, for queries you wrote yourself. Name the specific bias that introduces, and what a TREC-style pooled evaluation would do differently.
- Query time in milliseconds over 75 documents is meaningless as a performance claim. What would you have to measure instead for it to mean something?

**Sources:** Manning et al. ch. 8; Voorhees on TREC pooling and judgement reliability.
**Search terms:** pooling relevance judgements TREC reliability; test collection bias small corpora; inter-assessor agreement relevance.

---

# §8 Limitations and future work — 150 words

**Claim to land:** you know the boundary of what you built, stated as specific consequences rather than generic hedges.

**Cover concretely:** centre members without a Pure profile are invisible to the membership test; category-page pagination cap on the corpus; 75 documents making IDF unstable; single-assessor judgements; no query expansion, relevance feedback or learning-to-rank; in-memory index rebuilt on load rather than segmented.

**Answer in your own words:** for each limitation, the *specific* next step and roughly what it costs. "Use a larger corpus" is not a future-work item. "Extend the membership test to fuzzy author-name matching with a disambiguation threshold, measured against the 75 known outputs" is.

**Sources:** none beyond what you've cited, except for techniques you propose — cite each one's primary source (e.g. Rocchio for relevance feedback).

---

# §9 References — outside the word count (confirm)

Deliberately not supplied. Two rules:

1. **Cite at the point of the decision**, not in a decorative cluster in the introduction.
2. **Cite only what you opened.** Prefer the primary source for each mechanism — Porter for the stemmer, Robertson & Zaragoza for BM25, Hubert & Arabie for ARI — except where a textbook chapter genuinely *is* the best treatment (Manning et al. ch. 16 for clustering evaluation).

---

# The three ways this drops from the 70s into the 60s

**1. It describes instead of evaluates.** The most common failure by a distance. "I implemented an inverted index with positional postings using a Python dictionary" is a sentence about your code; it earns nothing in a column asking for critical and evaluative writing.
*Fix, mechanically:* every section ends with a sentence that takes a number you produced and says what it means or what it cost. **Test:** if a paragraph could have been written by someone who read your code but never ran it, it is description — rewrite it.

**2. Numbers appear without provenance, or without existing.** Claiming "BM25 outperformed TF-IDF" with no judged query set is fabrication, and a marker spots it because the claim has no mechanism behind it.
*Fix:* every figure caption names the script that produced it and the date; every metric carries the seed and corpus size; every table is regenerable by one command. If you cannot regenerate it, cut it. A small set of defended numbers beats a large set of asserted ones.

**3. Referencing that decorates rather than supports.** Three forms: citing Manning et al. once in the introduction then making a dozen unsupported theoretical claims; citing lecture slides, Wikipedia, GeeksforGeeks or Medium for theory that has a primary source; and citing works never read, which shows up as a citation attached to a claim the cited work doesn't make.
*Fix:* attach each citation to the specific decision it justifies, and open the source before citing it.
