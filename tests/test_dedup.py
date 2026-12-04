import pytest

from s15.data.dedup import assert_clean, contamination
from s15.normalize import jaccard, text_for_dedup, word_ngrams

EVALS = [("e1", "I need a cheap hotel in the north with free parking please"), ("e2", "Book a taxi to the station")]


def test_exact_match_after_normalisation_is_removed() -> None:
    found = contamination([("t1", "book a TAXI to the station!!")], EVALS)
    assert [(r.train_id, r.reason, r.eval_id) for r in found] == [("t1", "exact", "e2")]


def test_near_duplicate_is_removed() -> None:
    text = "I need a cheap hotel in the north with free parking please thanks"
    found = contamination([("t1", text)], EVALS)
    assert found and found[0].reason == "near_duplicate" and found[0].eval_id == "e1"
    assert found[0].similarity >= 0.8


def test_different_text_is_kept() -> None:
    assert contamination([("t1", "Where can I see a play tonight in the centre")], EVALS) == []


def test_threshold_is_inclusive_and_configurable() -> None:
    a = "one two three four five six"
    b = "one two three four five seven"
    sim = jaccard(word_ngrams(a), word_ngrams(b))
    assert contamination([("t", b)], [("e", a)], threshold=sim)
    assert not contamination([("t", b)], [("e", a)], threshold=sim + 0.01)


def test_assert_clean_raises_on_contamination() -> None:
    assert_clean(["something unrelated entirely here"], [t for _, t in EVALS])
    with pytest.raises(ValueError, match="contamination"):
        assert_clean([EVALS[0][1]], [t for _, t in EVALS])


def test_short_texts_and_empty() -> None:
    assert word_ngrams("hi") == frozenset({("hi",)})
    assert word_ngrams("") == frozenset()
    assert jaccard(frozenset(), frozenset()) == 1.0
    assert text_for_dedup("  A,  b. ") == "a b"
