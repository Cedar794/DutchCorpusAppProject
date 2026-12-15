"""Regressions for misleading hits in learner lookup and reverse lookup."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx

from lexicon_search.api_budget import BudgetUnavailable
from lexicon_search.meaning_match import PhraseGloss, build_phrase_index, match_gloss, phrase_options
from lexicon_search.models import RelatedResult, SemanticCandidate
from lexicon_search.query_rewrite import BailianQueryRewriter, RewriteResult, constraints_preserved
from lexicon_search.semantic import SemanticSearchEngine
from lexicon_search.service import SearchService
from lexicon_search.sense_selection import request_body, selected_senses


def sense(sid, lemma, zh, en, similarity=.6, *, lid=None, order=1, frequency=0, nl="omschrijving"):
    return SemanticCandidate(sid, lid or sid, lemma, None, nl, zh, en, similarity, frequency,
                             sense_order=order, pos="NOUN")


def engine(hits, *, phrases=(), selector=None, status="unchanged"):
    repo = SimpleNamespace(edition="qa", phrase_index=build_phrase_index(phrases),
                           match_senses=AsyncMock(return_value=hits),
                           load_related_results=AsyncMock(return_value=[]))
    provider = SimpleNamespace(model="mock", rewrite=AsyncMock(return_value=RewriteResult("text", status)),
                               select_senses=selector or AsyncMock(return_value=None))
    return SemanticSearchEngine(SimpleNamespace(embed_text=AsyncMock(return_value=[.1])),
                                repo, "learner-v1", rewriter=provider)


async def search(e, q, limit=10):
    service = SearchService(None, e, e.repository, log_queries=False, embedding_model="", index_version="")
    return await service.semantic_search(q, limit, True)


class PrecisionTests(unittest.IsolatedAsyncioTestCase):
    async def test_time_alias_keeps_the_preposition_even_on_the_same_meal_sense(self):
        before = PhraseGloss("voor het avondeten", 9, "h9", "晚饭前", "before dinner", None,
                             ("吃晚饭前",))
        after = PhraseGloss("na het avondeten", 9, "h9", "晚饭后", "after dinner", None,
                            ("吃完晚饭后",))
        client = engine([sense(9, "avondeten", "晚餐", "dinner")],
                        phrases=[before, after], status="disabled")
        for phrase in (before, after):
            for query in (phrase.spelling, phrase.en, phrase.zh, *phrase.aliases):
                hit, = (await search(client, query))["results"]
                self.assertEqual(hit["matched_phrase"], phrase.public())
                self.assertEqual(hit["matched_sense"]["sense_id"], 9)
        client.rewriter.select_senses.assert_not_awaited()

    async def test_before_and_after_share_neither_aliases_nor_entry_senses(self):
        before = PhraseGloss("voor de deadline", 8, "h8", "在截止日期之前", "before the deadline", None,
                             ("在截止日期前", "在截止时间之前", "在某个截止日期之前"))
        after = PhraseGloss("na de deadline", 9, "h9", "在截止日期之后", "after the deadline", None,
                            ("在截止日期后", "在截止时间之后", "在某个截止日期之后", "past the deadline"))
        hits = [sense(8, "voor", "之前", "before"), sense(9, "na", "之后", "after")]
        client = engine(hits, phrases=[before, after])
        for phrase in (before, after):
            for alias in phrase.aliases:
                result = await search(client, alias)
                hit, = result["results"]
                self.assertEqual(hit["matched_sense"]["sense_id"], phrase.sense_id)
                self.assertEqual(hit["matched_phrase"], {
                    "spelling": phrase.spelling, "sense_id": phrase.sense_id,
                    "translation_zh": phrase.zh, "translation_en": phrase.en})
                self.assertEqual(client.repository.match_senses.await_args.kwargs["gloss_hashes"],
                                 (phrase.text_hash,))
        client.rewriter.select_senses.assert_not_awaited()
        self.assertEqual(phrase_options("在某个截止日期之后", client.repository.phrase_index), ())
        self.assertEqual(phrase_options("并非在某个截止日期之后", client.repository.phrase_index), (after,))

    async def test_full_expression_can_win_over_a_contradictory_fragment(self):
        phrase = PhraseGloss("voor bijna niets", 18, "hash18", "几乎没花钱", "for almost nothing", None)
        hits = [sense(17, "gratis", "免费地", "free of charge", .73),
                sense(18, "voor", "以……的价格", "at a price", .18)]
        selector = AsyncMock(return_value=(phrase,))
        e = engine(hits, phrases=[phrase], selector=selector)
        result = await search(e, "价格低到几乎没花钱")
        self.assertEqual(e.repository.match_senses.await_args.kwargs["gloss_hashes"], ("hash18",))
        self.assertEqual(selector.await_args.args[1], [phrase, hits[0]])
        self.assertEqual(len(result["results"]), 1)
        hit = result["results"][0]
        self.assertEqual(hit["matched_phrase"], phrase.public())
        self.assertEqual(hit["matched_sense"]["translation_zh"], "以……的价格")
        self.assertEqual(hit["matched_sense"]["semantic_score"], .18)
        self.assertNotIn("phrase_match", hit["matched_reason"])
        self.assertIn("sense_selection", hit["matched_reason"])
        e.repository.load_related_results.assert_not_awaited()

    async def test_quoted_fragment_does_not_self_select_or_change_the_index(self):
        phrase = PhraseGloss("bijna gratis", 15, "hash", "几乎免费", "almost free", None)
        hits = [sense(15, "bijna", "几乎", "almost")]
        for response in (None, (), (15,)):
            selector = AsyncMock(return_value=response)
            e = engine(hits, phrases=[phrase], selector=selector)
            before = dict(e.repository.phrase_index)
            result = await search(e, "与几乎免费相反的意思")
            self.assertTrue(all("matched_phrase" not in r for r in result["results"]))
            literal = await search(e, "几乎免费")
            self.assertEqual(literal["results"][0]["matched_phrase"], phrase.public())
            self.assertEqual(e.repository.phrase_index, before)
            selector.assert_awaited_once()

    async def test_two_phrase_choices_can_share_an_underlying_sense(self):
        a = PhraseGloss("bijna nooit", 42, "nooit", "几乎从不", "almost never", None)
        b = PhraseGloss("nog nooit", 42, "nooit", "从来没有", "never before", None)
        hits = [sense(42, "nooit", "从不", "never")]
        e = engine(hits, phrases=[a, b], selector=AsyncMock(return_value=(b, a, 42)))
        result = await search(e, "几乎从不和从来没有之中，表示零次的是哪一个")
        self.assertEqual(len(result["results"]), 1)
        self.assertEqual(result["results"][0]["matched_phrase"], b.public())
        self.assertEqual(e.repository.match_senses.await_args.kwargs["gloss_hashes"], ("nooit",))

    def test_phrase_proposals_require_boundaries_and_are_limited(self):
        phrase = PhraseGloss("op tijd", 2, "tijd", "准时", "on time", None)
        index = build_phrase_index([phrase])
        self.assertFalse(phrase_options("op tijd", index))
        self.assertFalse(phrase_options("on timer", index))
        self.assertFalse(phrase_options("不太准时", index))
        self.assertEqual(phrase_options("arrive on time!", index), (phrase,))
        many = [PhraseGloss("at home " + str(i), i, str(i), "在家里", "at home", None)
                for i in range(10)]
        self.assertEqual(len(phrase_options("living at home", build_phrase_index(many))), 5)

    async def test_incidental_words_only_propose_expressions_to_the_original_query(self):
        for query, meaning, spelling, rejected in [
            ("我其实不太清楚", "我不太清楚", "dat weet ik niet precies", "我并非不太清楚"),
            ("在某个截止日期之前", "在截止日期之前", "voor de deadline", "在某个截止日期之后"),
            ("我实际上受够了", "我受够了", "ik ben het zat", "我几乎受够了"),
        ]:
            phrase = PhraseGloss(spelling, 11, "h11", meaning, "equivalent", None)
            selector = AsyncMock(return_value=(phrase,))
            client = engine([sense(11, "woord", "释义", "word", .25)],
                            phrases=[phrase], selector=selector)
            response = await search(client, query)
            self.assertEqual(selector.await_args.args, (query, [phrase]))
            hit, = response["results"]
            self.assertEqual(hit["matched_phrase"], phrase.public())
            self.assertNotIn("phrase_match", hit["matched_reason"])
            self.assertFalse(phrase_options(rejected, client.repository.phrase_index))
            selector.return_value = None
            self.assertFalse((await search(client, query))["results"])

    def test_rewrite_must_preserve_approximation_and_frequency(self):
        for original, changed in [("几乎免费", "免费"), ("很少发生", "发生"),
                                  ("almost free", "free"), ("bijna nooit", "nooit"),
                                  ("barely enough", "enough"), ("nauwelijks iets", "iets")]:
            self.assertFalse(constraints_preserved(original, changed))
            self.assertTrue(constraints_preserved(original, original))

    async def test_exact_term_never_padded_with_neighbours(self):
        hits = [sense(22550, "weerstand", "电阻器", "resistor", .35, lid=5472, order=3),
                sense(6405, "weerstand", "电阻", "resistance", .89, lid=5472)]
        hits.extend(sense(i, "trekker", "拔塞器；开瓶器", "opener", .77) for i in range(1, 10))
        e = engine(hits)
        for limit in (1, 5, 10):
            result = await search(e, "电阻器", limit)
            self.assertEqual([x["matched_sense"]["sense_id"] for x in result["results"]], [22550])
        e.repository.load_related_results.assert_awaited_with([5472], [22550])
        e.rewriter.select_senses.assert_not_awaited()

    async def test_multiple_equivalents_stay_but_links_have_one_origin(self):
        hits = [sense(1, "koelkast", "冰箱", "fridge", .6),
                sense(2, "ijskast", "冰箱", "refrigerator", .48),
                sense(3, "ijs", "冰", "ice", .77)]
        e = engine(hits)
        e.repository.load_related_results.return_value = [RelatedResult(4, "koelen", "related", 1, 1, "db", .8)]
        result = await search(e, "冰箱")
        self.assertEqual([x["lemma"] for x in result["results"]], ["koelkast", "ijskast"])
        e.repository.load_related_results.assert_awaited_once_with([1], [1])
        self.assertEqual(result["related_results"][0]["source_result_sense_id"], 1)

    async def test_phrases_do_not_borrow_neighbours_of_the_base_word(self):
        phrase = PhraseGloss("op tijd", 3, "hash", "按时；准时", "on time", None)
        e = engine([sense(3, "tijd", "时间", "time", .45),
                    sense(5, "laat", "迟的", "late", .65)], phrases=[phrase])
        result = await search(e, "按时")
        self.assertEqual(result["results"][0]["matched_phrase"], phrase.public())
        self.assertFalse(result["related_results"])
        e.repository.load_related_results.assert_not_awaited()
        e.rewriter.select_senses.assert_not_awaited()

    async def test_raw_query_literal_and_dutch_definition_are_matched(self):
        hit = sense(7, "knap", "（旧式农具）碎麻器", "flax brake", nl="gereedschap om vlas te breken")
        for query in ("碎麻器", "Flax brake!", "gereedschap om vlas te breken"):
            self.assertTrue(match_gloss(query, hit).complete)
        for query in ("不是碎麻器", "not a flax brake", "geen gereedschap om vlas te breken"):
            self.assertFalse(match_gloss(query, hit).complete)

    async def test_object_slot_and_negation_fallback(self):
        bathing = sense(9, "baden", "给……洗澡", "bathe someone", .47)
        bath = sense(8, "bad", "浴缸", "bathtub", .49)
        e = engine([bath, bathing], status="timeout")
        result = await search(e, "给宝宝洗澡")
        self.assertEqual([x["lemma"] for x in result["results"]], ["baden"])
        self.assertEqual(match_gloss("不给宝宝洗澡", bathing).boost, 0)
        e.rewriter.select_senses.assert_not_awaited()

    async def test_no_provider_calls_for_just_punctuation(self):
        e = engine([])
        r = await search(e, "？？？")
        self.assertFalse(r["results"])
        self.assertEqual(r["query_rewrite"]["status"], "disabled")
        e.rewriter.rewrite.assert_not_awaited()
        e.embedder.embed_text.assert_not_awaited()
        e.repository.match_senses.assert_not_awaited()

    async def test_selector_reconsiders_low_frequency_answer_and_keeps_cosine(self):
        selector = AsyncMock(return_value=(3, 2))
        e = engine([sense(1, "ziel", "瓶底凹陷", "hollow", .57, frequency=10**7),
                    sense(2, "trekker", "开瓶器", "opener", .52),
                    sense(3, "kurkentrekker", "螺旋开瓶器", "corkscrew", .48)], selector=selector)
        result = await search(e, "a tool for opening wine bottles")
        self.assertEqual([x["lemma"] for x in result["results"]], ["kurkentrekker", "trekker"])
        self.assertEqual(result["results"][0]["matched_sense"]["semantic_score"], .48)
        self.assertGreater(result["results"][0]["score"], result["results"][1]["score"])
        for hit in result["results"]:
            self.assertIn("sense_selection", hit["matched_reason"])
            self.assertAlmostEqual(hit["score"], sum(hit["matched_reason"].values()), places=5)
        selector.assert_awaited_once()

    async def test_no_match_versus_timeout_and_low_similarity(self):
        hits = [sense(1, "dier", "动物", "animal", .52), sense(2, "egel", "刺猬", "hedgehog", .62)]
        e = engine(hits, selector=AsyncMock(return_value=()))
        self.assertFalse((await search(e, "zzqxywfgr"))["results"])
        result = await search(engine(hits), "a small animal with spines")
        self.assertEqual([x["lemma"] for x in result["results"]], ["egel"])
        e = engine([sense(3, "zwart", "黑色的", "black", .26, frequency=10**8)])
        self.assertFalse((await search(e, "qzxwvpf"))["results"])
        e.rewriter.select_senses.assert_not_awaited()


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hits = [sense(i, "woord" + str(i), "荷兰语释义" * 4, "definition " * 4)
                     for i in range(101, 151)]

    def test_payload_bounds_and_index_mapping(self):
        body, size = request_body('给“宝宝”洗澡？', self.hits, "qwen3.7-flash")
        self.assertTrue(0 < size < len(self.hits))
        self.assertLessEqual(len(httpx.Request("POST", "https://example.test", json=body).content), 4096)
        data = json.loads(body["messages"][1]["content"])
        self.assertEqual(len(data["options"]), size)
        self.assertEqual(data["options"][0], [1, "woord101", "NOUN", "荷兰语释义" * 4, "definition " * 4])
        self.assertEqual(selected_senses({"matches": [2, 1]}, self.hits, size), (102, 101))
        self.assertEqual(selected_senses({"matches": []}, self.hits, size), ())
        self.assertEqual(request_body('x' * 5000, self.hits, "qwen3.7-flash")[1], 0)

    def test_phrase_selection_preserves_published_spelling_only(self):
        a = PhraseGloss("bijna nooit", 42, "hash", "几乎从不", "almost never", None)
        b = PhraseGloss("nog nooit", 42, "hash", "从来没有", "never before", None)
        candidates = [a, b, *self.hits]
        body, size = request_body("almost never vs never before", candidates, "qwen3.7-flash")
        sent = json.loads(body["messages"][1]["content"])
        self.assertEqual(sent["options"][1], [2, "nog nooit", "PHRASE", "从来没有", "never before"])
        self.assertEqual(selected_senses({"matches": [2, 3]}, candidates, size), (b, 101))
        self.assertLessEqual(len(httpx.Request("POST", "https://example.test", json=body).content), 4096)

    def test_no_generated_ids_or_explanations_accepted(self):
        for value in ([0], [101], [-1], [True], ["2"], [1, 1], [1.0], [1, 2, 3, 4, 5, 6], None, "1"):
            with self.assertRaises(ValueError):
                selected_senses({"matches": value}, self.hits, 10)
        with self.assertRaises(ValueError):
            selected_senses({"matches": [1], "definition": "invented"}, self.hits, 10)

    async def test_shared_gate_budget_fallback_and_valid_selection(self):
        calls = []
        async def handler(request):
            calls.append(request)
            if len(calls) == 1:
                raise BudgetUnavailable("insufficient")
            content = json.dumps({"matches": [2]})
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": content}}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://example.test/") as client:
            provider = BailianQueryRewriter(api_key="test", http_client=client)
            async with provider.gate, provider.gate:
                self.assertIsNone(await provider.select_senses("example", self.hits))
            self.assertIsNone(await provider.select_senses("example", self.hits))
            self.assertEqual(await provider.select_senses("example", self.hits), (102,))
            self.assertEqual(len(calls), 2)

    async def test_timeout_does_not_retry_or_disable_rewrite(self):
        import asyncio
        calls = []
        async def slow(request):
            calls.append(request)
            await asyncio.sleep(.2)
        async with httpx.AsyncClient(transport=httpx.MockTransport(slow), base_url="https://example.test/") as client:
            provider = BailianQueryRewriter(api_key="test", http_client=client, timeout_seconds=.01)
            self.assertIsNone(await provider.select_senses("example", self.hits))
            self.assertIsNone(await provider.select_senses("example", self.hits))
            self.assertEqual(len(calls), 1)
            self.assertEqual(provider.circuit_until, 0)
