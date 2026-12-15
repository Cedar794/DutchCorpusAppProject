from __future__ import annotations

from typing import Protocol

from lexicon_search.meaning_match import GlossMatch, gloss_key, is_description, match_gloss, phrase_key
from lexicon_search.models import SemanticCandidate
from lexicon_search.scoring import semantic_score
from lexicon_search.query_rewrite import PROMPT_VERSION, RewriteResult
from lexicon_search.entry_details import public_text


class QueryEmbedder(Protocol):
    async def embed_text(self, text: str) -> list[float]:
        raise NotImplementedError


class SemanticRepository(Protocol):
    async def match_senses(
        self,
        embedding: list[float],
        candidate_count: int,
        index_version: str,
        *, gloss_hashes: tuple[str, ...] = (),
    ) -> list[SemanticCandidate]:
        raise NotImplementedError


def candidate_count_for_limit(limit: int) -> int:
    return min(max(limit * 5, 50), 250)


async def supported_candidates(candidates, query: str, phrases, learner: bool, selector=None):
    """Decide which senses are supported before frequency and level break ties.

    A limit is an upper bound, not an instruction to fill every slot. In
    particular, an exact translation must not be padded with unrelated nearest
    neighbours, nor can the common sense of a homonym replace the exact one.
    """
    if not learner:
        return [(item, GlossMatch()) for item in candidates], ()
    matches = [
        (item, GlossMatch(0.55, True) if item.sense_id in phrases else match_gloss(query, item))
        for item in candidates
    ]
    complete = [pair for pair in matches if pair[1].complete]
    if complete:
        return complete, ()
    if selector:
        # Reconsider plausible near misses before the local cutoff. A short
        # definition may be closer to one clue than to the actual answer.
        shortlist = sorted((p for p in matches if p[0].vector_similarity + p[1].boost >= 0.30),
                           key=lambda p: p[0].vector_similarity + p[1].boost, reverse=True)
        if shortlist:
            selected = await selector(query, [item for item, _ in shortlist])
            if selected is not None:
                return [p for p in shortlist if p[0].sense_id in selected], selected
    # On descriptive searches compare like with like. A frequent lemma may
    # receive a large ranking bonus even when its actual meaning is unrelated.
    best = max((item.vector_similarity + m.boost for item, m in matches), default=0.0)
    floor = max(0.30, best - 0.05)
    return [(item, m) for item, m in matches if item.vector_similarity + m.boost + 1e-9 >= floor], ()


class SemanticSearchEngine:
    def __init__(self, embedder: QueryEmbedder, repository: SemanticRepository, index_version: str, *, rewriter=None) -> None:
        self.embedder = embedder
        self.repository = repository
        self.index_version = index_version
        self.rewriter = rewriter

    async def search(self, query: str, limit: int) -> dict:
        learner = bool(getattr(self.repository, "edition", None))
        if learner and not any(ch.isalnum() for ch in query):
            return {"results": [], "candidate_count": 0,
                    "query_rewrite": {"query": query, "status": "disabled",
                                      "model": None, "prompt_version": None}}
        rewrite = await self.rewriter.rewrite(query) if self.rewriter else RewriteResult(query,'disabled')
        embedding = await self.embedder.embed_text(rewrite.query)
        # Consult the original, unrewritten text so an exact translation cannot
        # disappear during rewriting. Exact matches skip model selection.
        index = getattr(self.repository, "gloss_index", {})
        phrases = getattr(self.repository, "phrase_index", {}).get(phrase_key(query), {})
        hashes = tuple(dict.fromkeys([p.text_hash for p in phrases.values()]
                                     + list(index.get(gloss_key(query), ()))))[:50]
        candidates = await self.repository.match_senses(
            embedding=embedding,
            **({"gloss_hashes": hashes} if hashes else {}),
            candidate_count=candidate_count_for_limit(limit),
            index_version=self.index_version,
        )
        by_lemma: dict[int, tuple[SemanticCandidate, float, dict[str, float]]] = {}
        selector = (getattr(self.rewriter, "select_senses", None)
                    if rewrite.status in {"rewritten", "unchanged"} else None)
        pairs, selected = await supported_candidates(candidates, query, phrases, learner, selector)
        description = learner and (is_description(query) or bool(selected))
        ceiling = max((item.vector_similarity + evidence.boost for item, evidence in pairs), default=0)
        for candidate, evidence in pairs:
            breakdown = semantic_score(
                vector_similarity=candidate.vector_similarity,
                frequency=candidate.frequency,
                level=candidate.level,
                description=description or evidence.complete,
            )
            phrase = phrases.get(candidate.sense_id)
            boost = evidence.boost
            score = breakdown.score + boost
            if selected:
                # Preserve the validated order while keeping the raw cosine
                # in semantic_score and accounting for every scoring term.
                rank = selected.index(candidate.sense_id)
                selection = ceiling + 0.02 * (len(selected) - rank) - score
                score += selection
            existing = by_lemma.get(candidate.lemma_id)
            if existing is None or score > existing[1]:
                reasons = dict(breakdown.reasons)
                if boost:
                    reasons["phrase_match" if phrase else "gloss_match"] = boost
                if selected:
                    reasons["sense_selection"] = selection
                by_lemma[candidate.lemma_id] = (candidate, score, reasons)

        ordered = sorted(by_lemma.values(), key=lambda item: (-item[1], item[0].lemma))[:limit]
        return {
            "results": [
                {
                    "lemma_id": candidate.lemma_id,
                    "entry_url": f"/entries/{candidate.lemma_id}",
                    "lemma": candidate.lemma,
                    "level": candidate.level,
                    "score": round(score, 6),
                    **({"matched_phrase": phrases[candidate.sense_id].public()}
                       if candidate.sense_id in phrases else {}),
                    "matched_sense": {
                        "sense_id": candidate.sense_id,
                        **({"display_lemma": candidate.reading} if candidate.reading else {}),
                        "definition_nl": public_text(candidate.definition_nl),
                        "translation_zh": public_text(candidate.translation_zh),
                        "translation_en": public_text(candidate.translation_en),
                        "semantic_score": round(candidate.vector_similarity, 6),
                    },
                    "matched_reason": {key: round(value, 6) for key, value in reasons.items()},
                }
                for candidate, score, reasons in ordered
            ],
            "candidate_count": len(candidates),
            "query_rewrite": {"query":rewrite.query, "status":rewrite.status,
                              "model":self.rewriter.model if self.rewriter else None,
                              "prompt_version":PROMPT_VERSION if self.rewriter else None},
        }
