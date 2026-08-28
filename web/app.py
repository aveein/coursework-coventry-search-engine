"""Flask application: the search interface and the clustering interface.

The brief makes a web interface a grading condition, but the substantive reason
for one is that a ranked list is a claim about relative relevance and has to be
inspectable. Every result therefore carries its score, its matched terms
highlighted in context, and live links to both the publication and each Coventry
author's profile, so a reader can check the ranking rather than trust it.

The index and the clustering model are loaded once at import. Loading per request
would make the reported query time a measurement of disk rather than of
retrieval, which is the number the report needs.
"""

from __future__ import annotations

import time
from pathlib import Path

import yaml
from flask import Flask, redirect, render_template, request, url_for

from clustering.model import ClusterModel
from indexer.preprocess import analyzer_from_config
from search.judgements import GRADES, JudgementSet

BASE_DIR = Path(__file__).resolve().parent.parent


def load_config(path: Path | None = None) -> dict:
    return yaml.safe_load((path or BASE_DIR / "config.yaml").read_text(encoding="utf-8"))


def _load_search(config: dict):
    """Load the query processor, or None with the reason it could not load."""
    from indexer.inverted_index import InvertedIndex
    from search.processor import QueryProcessor

    index_path = BASE_DIR / config["paths"]["models"] / "index.json"
    if not index_path.exists():
        return None, f"no index at {index_path.relative_to(BASE_DIR)}"
    try:
        analyzer = analyzer_from_config(config)
        index = InvertedIndex.load(index_path, analyzer)
        return QueryProcessor(index, config), None
    except ValueError as error:
        return None, str(error)


def create_app(config: dict | None = None) -> Flask:
    config = config or load_config()
    app = Flask(__name__)
    app.config["IR_CONFIG"] = config

    processor, search_error = _load_search(config)
    app.config["PROCESSOR"] = processor
    app.config["SEARCH_ERROR"] = search_error

    try:
        app.config["CLUSTER_MODEL"] = ClusterModel.load(BASE_DIR / config["paths"]["models"])
    except (FileNotFoundError, OSError):
        app.config["CLUSTER_MODEL"] = None

    @app.route("/")
    def index():
        processor = app.config["PROCESSOR"]
        query = (request.args.get("q") or "").strip()
        ranker = request.args.get("ranker") or (
            config["search"]["default_ranker"] if processor else "bm25"
        )
        response = None
        highlighted: dict[str, str] = {}

        if processor is not None and query:
            response = processor.search(query, ranker=ranker)
            for result in response.results:
                highlighted[result.doc_id] = processor.highlight(result.snippet, response.parsed)

        return render_template(
            "search.html",
            query=query,
            ranker=ranker,
            response=response,
            highlighted=highlighted,
            search_error=app.config["SEARCH_ERROR"],
            corpus_size=processor.index.document_count if processor else 0,
            organisation=config["site"]["organisation_name"],
        )

    @app.route("/cluster", methods=["GET", "POST"])
    def cluster():
        model: ClusterModel | None = app.config["CLUSTER_MODEL"]
        text = (request.form.get("document") or "").strip()
        prediction = None
        elapsed_ms = None

        if request.method == "POST" and text and model is not None:
            started = time.perf_counter()
            prediction = model.predict(text)
            elapsed_ms = (time.perf_counter() - started) * 1000

        return render_template(
            "cluster.html",
            model=model,
            model_summary=model.describe() if model else None,
            text=text,
            prediction=prediction,
            elapsed_ms=elapsed_ms,
        )

    # ---- relevance judging -------------------------------------------------
    #
    # Grading 120 pooled documents by hand-editing JSON is why an evaluation
    # does not get done. This exists to make the judgements happen, not to make
    # them automatically: every grade below is still a human decision.

    judgements_path = BASE_DIR / "data/eval/judgements.json"

    def _enrich(doc_id: str) -> dict:
        """Pull the abstract and authors so judging is not done on titles alone."""
        processor = app.config["PROCESSOR"]
        if processor is None:
            return {}
        record = processor.index.documents.get(doc_id, {})
        return {
            "abstract": record.get("abstract", ""),
            "authors": ", ".join(a.get("name", "") for a in record.get("authors", [])),
        }

    @app.route("/judge")
    @app.route("/judge/<int:position>")
    def judge(position: int | None = None):
        if not judgements_path.exists():
            return render_template("judge.html", judgements=None,
                                   error="no pool yet — run `python3 -m search.evaluate --pool`")
        pool = JudgementSet(judgements_path)
        if position is None:
            nxt = pool.next_ungraded()
            position = nxt if nxt is not None else 0
        return render_template(
            "judge.html",
            judgements=pool,
            item=pool.item(position, enrich=_enrich),
            grades=GRADES,
            total=len(pool),
            graded=pool.graded,
            progress=pool.per_query_progress(),
            error=None,
        )

    @app.route("/judge/<int:position>/grade/<int:grade>", methods=["POST"])
    def judge_grade(position: int, grade: int):
        pool = JudgementSet(judgements_path)
        pool.set_grade(position, grade)
        nxt = pool.next_ungraded(after=position)
        # When everything is judged, land on the summary rather than looping.
        return redirect(url_for("judge", position=nxt) if nxt is not None
                        else url_for("judge", position=position))

    return app


app = create_app()


if __name__ == "__main__":
    settings = load_config()["web"]
    app.run(host=settings["host"], port=settings["port"], debug=settings["debug"])
