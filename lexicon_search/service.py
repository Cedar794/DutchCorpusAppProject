from __future__ import annotations

import time
import logging
from typing import Any

from lexicon_search.dictionary import DictionaryIndex
from lexicon_search.graph import rank_related_results
from lexicon_search.models import SearchLogRecord
from lexicon_search.normalization import normalize_query


class SearchService:
    def __init__(
        self,
        dictionary: DictionaryIndex,
        semantic_engine: Any,
        repository: Any,
        *,
        log_queries: bool,
        embedding_model: str,
        index_version: str,
    ) -> None:
        self.dictionary = dictionary
        self.semantic_engine = semantic_engine
        self.repository = repository
        self.log_queries = log_queries
        self.embedding_model = embedding_model
        self.index_version = index_version

    async def ready(self):
        await self.repository.ping()

    async def entry(self, lemma_id: int, **pagination) -> dict | None:
        result = await self.repository.load_entry(lemma_id, **pagination)
        if result and result.get("edition"):
            result["alternatives"] = self.dictionary.alternatives(result["lemma_id"], result["lemma"])
            # A spelling can be shared by two inflections even when neither
            # headword has that spelling. Keep links on the exact form, so a
            # lookup of e.g. "zat" can also reach the Saturday abbreviation.
            for form in result["forms"]["items"]:
                spelling = form["form"]
                if spelling.casefold() == result["lemma"].casefold():
                    continue
                others = self.dictionary.alternatives(result["lemma_id"], spelling)
                if others:
                    form["alternatives"] = others
            result["phrases"] = [
                p.public() for p in getattr(self.repository, "phrases", {}).get(result["lemma_id"], {}).values()
            ]
        return result

    async def sense_examples(self, sense_id: int, **pagination) -> dict | None:
        return await self.repository.load_sense_examples(sense_id, **pagination)

    def _match(self, candidate, query):
        item = candidate.to_public_dict()
        phrase = item.get("form")
        collocation = getattr(self.repository, "phrases", {}).get(item["lemma_id"], {}).get(phrase)
        if collocation is not None:
            item.update(form=None, match_type="phrase", reading=collocation.public())
            return item
        written = query.strip()
        readings = getattr(self.repository, "readings", {})
        sid = readings.get((item["lemma_id"], written))
        # A sentence-initial capital on a lowercase calendar abbreviation is
        # harmless. Do not fold ordinary homographs such as Schotten/schotten.
        if (sid is None and phrase and phrase.endswith(".") and phrase.islower()
                and written.casefold() == phrase):
            sid = readings.get((item["lemma_id"], phrase))
            written = phrase
        if sid is not None:
            item["reading"] = {"spelling": written, "sense_id": sid}
        return item

    async def lookup(self, query: str, limit: int = 5) -> dict[str, Any]:
        start = time.perf_counter()
        candidates = self.dictionary.lookup(query, limit=limit)
        if not candidates:
            candidates = await self.repository.fuzzy_lookup(normalize_query(query), limit)
        best_match = self._match(candidates[0], query) if candidates and candidates[0].confidence >= 0.85 else None
        did_you_mean = [] if best_match is not None else [candidate.to_public_dict() for candidate in candidates]
        result = {
            "query": query,
            "mode": "lookup",
            "best_match": best_match,
            "did_you_mean": did_you_mean,
        }
        await self._log(
            query=query,
            mode="lookup",
            started_at=start,
            candidate_count=len(candidates),
            result_count=1 if best_match else len(did_you_mean),
            top_lemma_ids=[candidates[0].lemma.lemma_id] if candidates else [],
            top_sense_ids=[],
        )
        return result

    async def suggest(self, query: str, limit: int = 10) -> dict[str, Any]:
        start = time.perf_counter()
        candidates = self.dictionary.suggest(query, limit=limit)
        if len(candidates) < limit and not (candidates and " " in normalize_query(query)):
            seen = {candidate.lemma.lemma_id for candidate in candidates}
            for candidate in await self.repository.fuzzy_suggest(normalize_query(query), limit):
                if candidate.lemma.lemma_id not in seen:
                    candidates.append(candidate)
                    seen.add(candidate.lemma.lemma_id)
                if len(candidates) >= limit:
                    break
        result = {
            "query": query,
            "mode": "suggest",
            "suggestions": [self._match(candidate, query) for candidate in candidates],
        }
        await self._log(
            query=query,
            mode="suggest",
            started_at=start,
            candidate_count=len(candidates),
            result_count=len(candidates),
            top_lemma_ids=[candidate.lemma.lemma_id for candidate in candidates],
            top_sense_ids=[],
        )
        return result

    async def semantic_search(self, query: str, limit: int, include_related: bool) -> dict[str, Any]:
        start = time.perf_counter()
        semantic_result = await self.semantic_engine.search(query, limit=limit)
        results = semantic_result["results"]
        top_lemma_ids = [int(item["lemma_id"]) for item in results]
        top_sense_ids = [int(item["matched_sense"]["sense_id"]) for item in results if item.get("matched_sense")]
        related_results = []
        if include_related and results:
            # A headword's neighbours need not translate its idioms. Only the
            # strongest standalone hit can supply related words in the learner
            # edition; a secondary suggestion must never start another topic.
            sources = results
            if getattr(self.repository, "edition", None):
                sources = [] if results[0].get("matched_phrase") else results[:1]
            related = await self.repository.load_related_results(
                [item["lemma_id"] for item in sources],
                [item["matched_sense"]["sense_id"] for item in sources if item.get("matched_sense")],
            ) if sources else []
            related_results = [
                {
                    "lemma_id": item.lemma_id,
                    "lemma": item.lemma,
                    "entry_url": f"/entries/{item.lemma_id}",
                    "relation_type": item.relation_type,
                    "source_result_lemma_id": item.source_result_lemma_id,
                    "source_result_sense_id": item.source_result_sense_id,
                    **({"matched_sense": item.matched_sense, "level": item.level} if item.matched_sense else {}),
                    "source": item.source,
                    "score": round(item.score, 6),
                }
                for item in rank_related_results(related, primary_lemma_ids=top_lemma_ids, limit=limit)
            ]
        result = {
            "query": query,
            "language": "unknown",
            "results": results,
            "related_results": related_results,
        }
        if 'query_rewrite' in semantic_result:
            result['query_rewrite'] = semantic_result['query_rewrite']
        await self._log(
            query=query,
            mode="semantic",
            started_at=start,
            candidate_count=semantic_result["candidate_count"],
            result_count=len(results),
            top_lemma_ids=top_lemma_ids,
            top_sense_ids=top_sense_ids,
        )
        return result

    async def _log(
        self,
        *,
        query: str,
        mode: str,
        started_at: float,
        candidate_count: int,
        result_count: int,
        top_lemma_ids: list[int],
        top_sense_ids: list[int],
    ) -> None:
        if not self.log_queries:
            return
        latency_ms = int((time.perf_counter() - started_at) * 1000)
        record = SearchLogRecord(
            query=query,
            mode=mode,
            detected_language=None,
            latency_ms=latency_ms,
            candidate_count=candidate_count,
            result_count=result_count,
            top_lemma_ids=top_lemma_ids,
            top_sense_ids=top_sense_ids,
            cache_hit=False,
            embedding_model=self.embedding_model if mode == "semantic" else None,
            index_version=self.index_version,
        )
        try:
            await self.repository.write_query_log(record, request_metadata={})
        except Exception:
            # Telemetry must not turn a successful lookup into an outage.
            logging.getLogger(__name__).warning('Could not write search query log')
