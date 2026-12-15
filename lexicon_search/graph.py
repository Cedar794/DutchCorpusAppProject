from __future__ import annotations

from lexicon_search.models import RelatedResult


RELATION_PRIORITY = {
    "same_synset": 1.0,
    "synonym": 1.0,
    "antonym": 0.9,
    "family": 0.8,
    "word_family": 0.8,
    "family_head": 0.8,
    "family_member": 0.8,
    "collocation": 0.7,
    "related": 0.6,
}


def rank_related_results(
    related: list[RelatedResult],
    *,
    primary_lemma_ids: list[int],
    limit: int,
) -> list[RelatedResult]:
    primary = set(primary_lemma_ids)
    order = {lid: index for index, lid in enumerate(primary_lemma_ids)}
    def key(item):
        return (-_sort_score(item), order.get(item.source_result_lemma_id, len(order)),
                item.lemma, (item.matched_sense or {}).get("sense_id", 0))

    best: dict[int, RelatedResult] = {}
    for item in related:
        if item.lemma_id in primary:
            continue
        existing = best.get(item.lemma_id)
        if existing is None or key(item) < key(existing):
            best[item.lemma_id] = item
    return sorted(best.values(), key=key)[:limit]


def _sort_score(item: RelatedResult) -> float:
    relation_weight = RELATION_PRIORITY.get(item.relation_type, 0.5)
    return relation_weight + item.score * 0.2
