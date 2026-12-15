import unittest

from lexicon_search.dictionary import DictionaryIndex
from lexicon_search.models import FormSummary, LemmaSummary


class DictionaryIndexTests(unittest.TestCase):
    def setUp(self):
        self.lopen = LemmaSummary(lemma_id=1, lemma="lopen", lemma_norm="lopen", level=1, frequency=1200)
        self.lezen = LemmaSummary(lemma_id=2, lemma="lezen", lemma_norm="lezen", level=1, frequency=900)
        self.index = DictionaryIndex.from_rows(
            lemmas=[self.lopen, self.lezen],
            forms=[
                FormSummary(
                    form_id=10,
                    form="gelopen",
                    form_norm="gelopen",
                    lemma=self.lopen,
                    is_canonical=False,
                    frequency=300,
                ),
                FormSummary(
                    form_id=11,
                    form="lopen",
                    form_norm="lopen",
                    lemma=self.lopen,
                    is_canonical=True,
                    frequency=1200,
                ),
            ],
        )

    def test_lookup_exact_form_returns_lemma(self):
        candidates = self.index.lookup("gelopen", limit=5)

        self.assertEqual(candidates[0].lemma.lemma, "lopen")
        self.assertEqual(candidates[0].match_type, "form_exact")

    def test_lookup_exact_lemma_returns_lemma(self):
        candidates = self.index.lookup("lezen", limit=5)

        self.assertEqual(candidates[0].lemma.lemma, "lezen")
        self.assertEqual(candidates[0].match_type, "lemma_exact")

    def test_suggest_prefix_returns_ranked_candidates(self):
        suggestions = self.index.suggest("lo", limit=5)

        self.assertEqual(suggestions[0].lemma.lemma, "lopen")
        self.assertEqual(suggestions[0].match_type, "lemma_prefix")
        self.assertLess(suggestions[0].confidence, .85)

    def test_partial_inflection_does_not_claim_a_full_match(self):
        prefix = self.index.suggest("gelope")[0]
        self.assertEqual(prefix.match_type, "form_prefix")
        self.assertLess(prefix.confidence, .85)
        self.assertEqual(self.index.suggest("gelopen")[0].match_type, "form_exact")
        self.assertFalse(self.index.lookup("gelope"))

    def test_unpublished_observations_are_only_hints(self):
        hidden = FormSummary(12, "leze", "leze", self.lezen, False, 9_999_999, recommend=False)
        index = DictionaryIndex.from_rows([self.lezen], [hidden])
        guess = index.lookup("leze")[0]
        self.assertEqual(guess.match_type, "form_hint")
        self.assertIsNone(guess.form_id)
        self.assertIsNone(guess.form)
        self.assertLess(guess.confidence, .85)
        verified = FormSummary(13, "Leze", "leze", self.lopen, False, 1)
        index = DictionaryIndex.from_rows([self.lezen, self.lopen], [hidden, verified])
        self.assertEqual(index.lookup("leze")[0].form_id, 13)

    def test_named_inflection_is_preferred_but_not_over_an_exact_headword(self):
        adjective = LemmaSummary(1, 'klein', 'klein', 1, 1_000_000)
        noun = LemmaSummary(2, 'kleintje', 'kleintje', None, 1)
        head = LemmaSummary(3, 'kleintjes', 'kleintjes', None, 1)
        forms = [
            FormSummary(1, 'kleintjes', 'kleintjes', adjective, False, 1_000_000),
            FormSummary(2, 'kleintjes', 'kleintjes', noun, False, 1, has_named_reading=True),
        ]
        index = DictionaryIndex.from_rows([adjective, noun], forms)
        for query in ('kleintjes', 'Kleintjes'):
            self.assertEqual(index.lookup(query)[0].lemma, noun)
            self.assertEqual(index.suggest(query)[0].lemma, noun)
        self.assertEqual([a['lemma_id'] for a in index.alternatives(2, 'kleintjes')], [1])
        index = DictionaryIndex.from_rows([adjective, noun, head], forms)
        self.assertEqual(index.lookup('kleintjes')[0].lemma, head)


if __name__ == "__main__":
    unittest.main()
