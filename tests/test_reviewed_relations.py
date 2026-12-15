"""Regression tests for the learner's sense links, search cards and route targets."""
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from lexicon_search.dictionary import DictionaryIndex
from lexicon_search.graph import rank_related_results
from lexicon_search.meaning_match import PhraseGloss, build_phrase_index, phrase_key
from lexicon_search.models import FormSummary, LemmaSummary, RelatedResult
from lexicon_search.repositories import SearchRepository
from lexicon_search.service import SearchService
from scripts.compile_learner_edition import reviewed_relations


class RelationImportTests(unittest.TestCase):
    left = "sense_relations|7|11|12|same_synset|0.910|11|13|related|改连同词头下的正确义项"
    right = "sense_relations|8|12|11|same_synset|0.910|13|11|related|反向"
    family = "lemma_relations|7|2|1|family_member|0.950|13|11|family_member|指定两端义项"

    def compile(self, *lines):
        with TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "relations.tsv").write_text("\n".join(lines))
            return reviewed_relations(folder, "v1", {11: {"lid":1}, 12: {"lid":2}},
                                      {(1,11), (2,13), (3,14)})

    def test_ambiguity_is_resolved_within_the_same_word_or_withheld(self):
        hidden = "sense_relations|9|22|33|same_synset|0.500||||错误的关联"
        rows = self.compile(self.left, self.right, hidden, self.family)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0][7:10], (11,13,"related"))
        self.assertEqual(rows[2][7:10], (None,None,None))
        self.assertEqual(rows[3][7:10], (13,11,"family_member"))

    def test_asymmetric_hidden_misdirected_or_malformed_changes_are_rejected(self):
        for lines in [
            [self.left], [self.left, self.right, self.right],
            [self.left, self.right.replace("related", "same_synset")],
            [self.family.replace("13|11", "12|11")],
            [self.family.replace("13|11", "14|11")],
            [self.family.replace("13|11", "11|13")],
            [self.family.replace("family_member", "same_synset")],
            [self.family.replace("0.950", "NaN")],
            [self.family.replace("指定两端义项", "")],
            [self.family.replace("13|11|family_member", "13||")],
        ]:
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                self.compile(*lines)


def make_service(repo, engine=None, index=None):
    return SearchService(index, engine, repo, log_queries=False, embedding_model="m", index_version="v")


class RelatedCardTests(unittest.IsolatedAsyncioTestCase):
    async def test_semantic_result_contains_only_the_reviewed_target_meaning(self):
        rows = [dict(lemma_id=2, source_lemma_id=1, from_sense_id=11, to_sense_id=22,
                     source="sense_relations", relation_type="same_synset", score=.9,
                     definition_nl="met nadruk zeggen", zh="强调", en="emphasize",
                     display_lemma="onderstrepen")]
        connection = SimpleNamespace(fetch=AsyncMock(return_value=rows))

        @asynccontextmanager
        async def acquire():
            yield connection

        repo = SearchRepository(SimpleNamespace(acquire=acquire))
        repo.edition = "v1"
        repo.words = {2: LemmaSummary(2, "onderstrepen", "onderstrepen", 3, 777)}
        engine = SimpleNamespace(search=AsyncMock(return_value={"results":[
            {"lemma_id":1, "matched_sense":{"sense_id":11}},
        ], "candidate_count":1}))
        service = make_service(repo, engine)
        one = await service.semantic_search("强调", 10, True)
        self.assertEqual(len(one["related_results"]), 1)
        hit = one["related_results"][0]
        self.assertEqual((hit["source_result_sense_id"], hit["level"]), (11,3))
        self.assertEqual(hit["matched_sense"], {"sense_id":22, "definition_nl":"met nadruk zeggen",
            "translation_zh":"强调", "translation_en":"emphasize", "display_lemma":"onderstrepen"})
        sql, edition, lids, sids = connection.fetch.await_args.args
        self.assertIn("learner.relation_reviews", sql)
        self.assertIn("ts.merged_into_sense_id is null", sql)
        self.assertEqual((edition,lids,sids), ("v1",[1],[11]))
        self.assertEqual((await service.semantic_search("强调",10,False))["related_results"], [])
        connection.fetch.assert_awaited_once()

    async def test_dotted_initial_capitals_and_exact_case_homographs(self):
        fri = LemmaSummary(1, "vrij", "vrij", 1, 500)
        scot = LemmaSummary(2, "schot", "schot", 2, 500)
        repo = SimpleNamespace(readings={(1, "vrij."):17, (2, "Schotten"):42, (2, "schotten"):43})
        index = DictionaryIndex.from_rows([fri,scot], [
            FormSummary(None, "vrij.", "vrij.", fri, False, 0),
            FormSummary(None, "schotten", "schotten", scot, False, 0),
            FormSummary(None, "Schotten", "schotten", scot, False, 0),
        ])
        service = make_service(repo, index=index)
        for text,expected in [("Vrij.",17),("vrij.",17),("Schotten",42),("schotten",43)]:
            result = (await service.lookup(text))["best_match"]
            self.assertEqual(result["reading"]["sense_id"], expected)
        self.assertNotIn("reading",(await service.lookup("vrij"))["best_match"])
        self.assertNotIn("reading",(await service.lookup("SCHOTTEN"))["best_match"])

    def test_exact_base_form_and_frequency_tiebreak_for_ambiguous_forms(self):
        adj = LemmaSummary(7446, "aanstaande", "aanstaande", 3, 0)
        verb = LemmaSummary(7156, "aanstaan", "aanstaan", 2, 14033)
        weekday = LemmaSummary(1690, "zaterdag", "zaterdag", 1, 1138339)
        sit = LemmaSummary(73, "zitten", "zitten", 1, 4605030)
        index = DictionaryIndex.from_rows([adj, verb, weekday, sit], [
            FormSummary(64064, "aanstaand", "aanstaand", verb, False, 383),
            FormSummary(None, "aanstaand", "aanstaand", adj, True, 0),
            FormSummary(None, "zat", "zat", weekday, False, 0),
            FormSummary(61888, "zat", "zat", sit, False, 0),
        ])
        for method in (index.suggest, index.lookup):
            self.assertEqual(method("aanstaand")[0].lemma, adj)
            self.assertEqual(method("Aanstaand")[0].lemma, adj)
            self.assertEqual(method("zat")[0].lemma, sit)
        self.assertNotIn("is_canonical", index.lookup("aanstaand")[0].to_public_dict())

    async def test_shared_forms_have_separate_links_from_headword_alternatives(self):
        weekday = LemmaSummary(1, "zaterdag", "zaterdag", 1, 600)
        verb = LemmaSummary(2, "zitten", "zitten", 1, 8000)
        hidden = LemmaSummary(3, "unused", "unused", None, 10, recommend=False)
        index = DictionaryIndex.from_rows([weekday, verb, hidden], [
            FormSummary(None, "zat", "zat", weekday, False, 0),
            FormSummary(1, "zat", "zat", verb, False, 5000),
            FormSummary(2, "zat", "zat", hidden, False, 0),
            FormSummary(3, "zit", "zit", weekday, False, 0, recommend=False),
        ])
        repo = SimpleNamespace(load_entry=AsyncMock(return_value={
            "edition":"v1", "lemma_id":2, "lemma":"zitten",
            "forms":{"items":[{"form":"zitten"},{"form":"zat"},{"form":"zit"}]},
        }))
        service = make_service(repo, index=index)
        result = await service.entry(2)
        self.assertEqual(result["alternatives"], [])
        canonical, past, present = result["forms"]["items"]
        self.assertNotIn("alternatives", canonical)
        self.assertNotIn("alternatives", present)
        self.assertEqual([a["lemma"] for a in past["alternatives"]], ["zaterdag"])

    def test_same_target_prefers_near_synonym_then_the_better_primary_hit(self):
        def link(src, dst, relation, token):
            return RelatedResult(dst, "woord", relation, src, src+100, "sense_relations", .9,
                                 {"sense_id":token})
        candidates = [link(2,8,"related",10),link(2,9,"same_synset",11),link(2,8,"same_synset",13),
                      link(1,9,"same_synset",99),link(1,2,"same_synset",19)]
        for data in (candidates, list(reversed(candidates))):
            top = rank_related_results(data,primary_lemma_ids=[1,2],limit=10)
            self.assertEqual([(r.lemma_id,r.matched_sense["sense_id"]) for r in top],[(9,99),(8,13)])

    def test_time_numerals_do_not_change_the_interval_or_polarity(self):
        values = [PhraseGloss(s, sid, str(sid), zh, en, None)
                  for sid,s,zh,en in [(1,"over drie dagen","三天后","in three days"),
                                      (2,"binnen drie dagen","三天内","within three days"),
                                      (3,"over tien minuten","十分钟后","in ten minutes")]]
        phrases = build_phrase_index(values)
        for k,sid in (("3天后",1),("3 天内",2),("10分钟后",3),("十分钟后",3)):
            self.assertEqual(list(phrases[phrase_key(k)]), [sid])
        for k in ("13天后","103天内","03天后","1.3天后","不是3天后","3天前","3天","-3天后"):
            self.assertNotIn(phrase_key(k), phrases)
