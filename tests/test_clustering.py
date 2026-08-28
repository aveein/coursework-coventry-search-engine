"""Tests for corpus handling, model persistence and the prediction path."""

from __future__ import annotations

import yaml

from clustering.corpus import Corpus, Document, Provenance
from clustering.model import fit_model, name_clusters
from clustering.sources import WikinewsCollector
from clustering.vectorise import VectoriserSpec
from indexer.preprocess import analyzer_from_config

CONFIG = yaml.safe_load(open("config.yaml", encoding="utf-8"))

# Three deliberately separable topics, large enough for min_df=2 to leave signal.
TOY_DOCUMENTS = [
    ("economics", "inflation interest rates central bank economy growth"),
    ("economics", "the central bank raised interest rates as inflation rose"),
    ("economics", "economic growth slowed as the bank held interest rates"),
    ("entertainment", "the film festival awarded the best actor prize"),
    ("entertainment", "an actor won an award at the film festival gala"),
    ("entertainment", "the festival screened the film to an audience of actors"),
    ("politics", "the minister told parliament the election would be held"),
    ("politics", "parliament debated the election bill the minister proposed"),
    ("politics", "the election campaign began as parliament rose for recess"),
]


def toy_corpus() -> Corpus:
    corpus = Corpus()
    for index, (label, text) in enumerate(TOY_DOCUMENTS):
        doc_id = f"toy:{index}"
        corpus.add(
            Document(doc_id=doc_id, text=text, label=label, title=f"doc {index}"),
            Provenance(
                doc_id=doc_id, url=f"https://example.org/{index}", title=f"doc {index}",
                category=label, label=label, source="toy", licence="CC BY 2.5",
                licence_url="", accessed_utc=Provenance.now(), character_count=len(text),
            ),
        )
    return corpus


def fitted(corpus: Corpus, k: int = 3):
    analyzer = analyzer_from_config(CONFIG)
    spec = VectoriserSpec(name="tfidf", min_df=1, max_df=1.0)
    return fit_model(
        texts=corpus.texts, analyzer=analyzer, spec=spec, k=k,
        random_state=CONFIG["project"]["random_state"], top_terms=5,
    )


# -- corpus and provenance ---------------------------------------------------


def test_every_document_carries_a_provenance_record():
    """Licence terms require attribution; a document with no provenance cannot be cited."""
    corpus = toy_corpus()
    assert len(corpus.provenance) == len(corpus.documents)
    assert {p.doc_id for p in corpus.provenance} == {d.doc_id for d in corpus.documents}
    assert all(p.url and p.licence and p.accessed_utc for p in corpus.provenance)


def test_corpus_round_trips_through_disk(tmp_path):
    original = toy_corpus()
    original.save(tmp_path)
    restored = Corpus.load(tmp_path)
    assert restored.texts == original.texts
    assert restored.labels == original.labels
    assert len(restored.provenance) == len(original.provenance)


def test_titles_in_more_than_one_target_category_are_excluded():
    """A document with two true labels makes external evaluation meaningless."""
    members = {
        "economics": ["Console_launch_breaks_records", "Bank_raises_rates"],
        "entertainment": ["Console_launch_breaks_records", "Festival_opens"],
        "politics": ["Election_called"],
    }
    ambiguous = WikinewsCollector._ambiguous_titles(members)
    assert ambiguous == {"Console_launch_breaks_records"}


# -- model -------------------------------------------------------------------


def test_cluster_names_are_derived_from_centroids_not_from_labels():
    """Naming clusters from ground truth would smuggle supervision into an
    unsupervised method and make the evaluation circular."""
    terms = {0: ["inflation", "bank", "rate"], 1: ["film", "festival", "actor"]}
    names = name_clusters(terms, n_terms=2)
    assert names[0] == "inflation / bank"
    assert names[1] == "film / festival"


def test_model_round_trips_and_predicts_identically(tmp_path):
    corpus = toy_corpus()
    model = fitted(corpus)
    text = "the central bank raised interest rates again"
    before = model.predict(text)

    model.save(tmp_path)
    from clustering.model import ClusterModel

    reloaded = ClusterModel.load(tmp_path)
    after = reloaded.predict(text)

    assert before.cluster_id == after.cluster_id
    assert before.top_terms == after.top_terms


def test_prediction_does_not_refit_the_vectoriser(tmp_path):
    """Refitting on a single user document would compute IDF over a corpus of one."""
    model = fitted(toy_corpus())
    vocabulary_before = dict(model.vectoriser.vocabulary_)
    model.predict("an entirely unseen sentence about quantum entanglement research")
    assert model.vectoriser.vocabulary_ == vocabulary_before


def test_out_of_vocabulary_document_is_flagged_rather_than_confidently_assigned():
    """An all-zero vector makes the nearest centroid arbitrary; say so."""
    model = fitted(toy_corpus())
    prediction = model.predict("zzzz qqqq xxxx")
    assert prediction.unrecognised is True
    assert prediction.recognised_terms == []


def test_similarities_are_reported_for_every_cluster():
    """A hard assignment hides how marginal it was."""
    model = fitted(toy_corpus())
    prediction = model.predict("parliament debated the election")
    assert set(prediction.similarities) == set(range(model.kmeans.n_clusters))
    assert prediction.cluster_id == max(prediction.similarities, key=prediction.similarities.get)


def test_fixed_random_state_makes_the_partition_reproducible():
    corpus = toy_corpus()
    first = fitted(corpus).kmeans.labels_.tolist()
    second = fitted(corpus).kmeans.labels_.tolist()
    assert first == second


def test_toy_corpus_recovers_its_known_categories():
    """A sanity check on the whole pipeline: on separable data the partition
    should agree with the labels. If this fails, the failure is in the pipeline,
    not in the difficulty of the real corpus."""
    from sklearn.metrics import adjusted_rand_score

    corpus = toy_corpus()
    model = fitted(corpus)
    assert adjusted_rand_score(corpus.labels, model.kmeans.labels_) == 1.0
