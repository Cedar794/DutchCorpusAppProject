"""Use explicit glosses to disambiguate nearby senses after vector retrieval."""
from __future__ import annotations

import re

from lexicon_search.models import SemanticCandidate
from lexicon_search.normalization import normalize_query


_NEGATION = re.compile(r"[不没未非无]|(?<!\w)(?:not|no|never|without|except|niet|geen|zonder|nooit|behalve)(?!\w)")
_ZH = re.compile(r"[\u3400-\u9fff]{2,}")
_QUALIFIER = re.compile(r"[（(][^()（）]*[)）]")
_SEPARATOR = re.compile("[;；]")
_EDGE = " \t\n.。!?？！“”\""


def gloss_boost(query: str, candidate: SemanticCandidate) -> float:
    """Only boost literal evidence, never the lemma shared by its homonyms.

    Keep the true cosine score intact. Exact equivalents outweigh the frequency
    bonus. Short fragments can only break close ties; avoid those for negations
    and require word boundaries in alphabetic text.
    """
    query = normalize_query(query).strip(_EDGE)
    if not query:
        return 0.0
    explicit_only = _NEGATION.search(query)
    best = 0.0
    if query == normalize_query(candidate.definition_nl).strip(_EDGE):
        best = 0.14
    for text in (candidate.translation_zh, candidate.translation_en):
        for part in _SEPARATOR.split(normalize_query(text)):
            term = part.strip(_EDGE)
            if query == term:
                return 0.16
            if explicit_only:
                continue
            term = _QUALIFIER.sub("", term).strip(_EDGE)
            if not term or term not in query:
                continue
            if query == term:
                best = max(best, 0.10)
            elif _ZH.fullmatch(term):
                best = max(best, 0.065 if query.endswith(term) else 0.05)
            elif len(term) >= 4 and re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", query):
                best = max(best, 0.05)
    return best
