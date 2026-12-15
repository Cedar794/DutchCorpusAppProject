"""Regressions for misleading hits in learner lookup and reverse lookup."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx

from lexicon_search.api_budget import BudgetUnavailable
from lexicon_search.meaning_match import PhraseGloss, build_phrase_index, match_gloss
from lexicon_search.models import RelatedResult, SemanticCandidate
from lexicon_search.query_rewrite import BailianQueryRewriter, RewriteResult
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
