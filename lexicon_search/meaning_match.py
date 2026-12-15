"""Combine literal translations with nearby meanings, independently of the headword."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import re

from lexicon_search.models import SemanticCandidate
from lexicon_search.normalization import normalize_query


_NEGATION = re.compile(r"[不没未非无]|(?<!\w)(?:not|no|never|without|except|niet|geen|zonder|nooit|behalve)(?!\w)")
_ZH = re.compile(r"[\u3400-\u9fff]{2,}")
_QUALIFIER = re.compile(r"[（(][^()（）]*[)）]")
_SEPARATOR = re.compile("[;；]")
_EDGE = " \t\n.。!?？！“”\""
_LANGUAGE_LABEL = re.compile(r"[（(](?:英语|英文|法语|德语|西班牙语)(?:引词|词|介词|称谓)?[）)]")
_HAN_CHAR = re.compile(r"[\u3400-\u9fff]")
_HAN_TRIGRAM = re.compile(r"(?=([\u3400-\u9fff]{3}))")
# Optional sentence adverbs after a pronoun and an indefinite classifier
# after a preposition can interrupt a published Chinese expression. This
# variant is for candidate discovery only. Never change the literal key.
_INCIDENTAL = re.compile(r"(?<=[我你您他她它们])(?:其实|实际上|的确)|(?<=[在到从])某个")
_OBJECT = re.compile(r"[\u3400-\u9fff]{1,6}")
_CATEGORY_END = re.compile(r"的(?:工具|动物|人|东西|地方|器具|动词|名词|形容词)$")
_WORD = re.compile(r"[^\W\d_\u3400-\u9fff]+")
_TIME_NUMERAL = re.compile(r"(?<![\d.,+-])(10|[1-9])\s*(?=(?:天|日|周|个星期|分钟|小时)(?:以?后|之?[内后]|一次|$))")
_DIGITS_ZH = "零一二三四五六七八九十"
_GENERIC = frozenset("about animal being could iemand iets mensen person small something "
                     "their there these thing which whose wordt worden where".split())


def gloss_key(value: str) -> str:
    return normalize_query(value).strip(_EDGE)


@dataclass(frozen=True)
class PhraseGloss:
    spelling: str
    sense_id: int
    text_hash: str
    zh: str | None
    en: str | None
    equivalents_nl: str | None
    aliases: tuple[str, ...] = ()

    def public(self) -> dict:
        item = {"spelling": self.spelling, "sense_id": self.sense_id}
        if self.zh and self.en:
            item.update(translation_zh=self.zh, translation_en=self.en)
        return item


def phrase_key(value: str) -> str:
    # A stressed numeral and the unstressed spelling occur in descriptions
    # of time intervals. Preserve other accents and punctuation in the lookup.
    key = re.sub(r"\béén\b", "een", gloss_key(value).replace("’", "'"))
    # Only match whole time quantities in the curated phrase index. Never
    # turn 13 days into 3 days or discard a qualifier such as "within".
    return _TIME_NUMERAL.sub(lambda m: _DIGITS_ZH[int(m[1])], key)


def build_phrase_index(phrases) -> dict[str, dict[int, PhraseGloss]]:
    """Index only complete, checked expressions. Never extrapolate from a token."""
    direct, equivalents = defaultdict(dict), defaultdict(dict)
    for item in phrases:
        if not item.zh or not item.en:
            continue
        direct[phrase_key(item.spelling)][item.sense_id] = item
        for alias in item.aliases:
            key = phrase_key(alias)
            if key:
                equivalents[key].setdefault(item.sense_id, item)
        for lang, field in (("zh", item.zh), ("en", item.en), ("nl", item.equivalents_nl or "")):
            for part in _SEPARATOR.split(field):
                key = phrase_key(part)
                if key and (lang != "nl" or " " in key):
                    equivalents[key].setdefault(item.sense_id, item)
                if lang == "zh" and "（" in key:
                    plain = _QUALIFIER.sub("", key).strip()
                    if len(plain) >= 3 and _ZH.fullmatch(plain):
                        equivalents[plain].setdefault(item.sense_id, item)
    return {**equivalents, **direct}


def phrase_options(key: str, index: dict[str, dict[int, PhraseGloss]]) -> tuple[PhraseGloss, ...]:
    """Propose complete expressions embedded in a longer description.

    A proposal is never a literal match. For example "hardly ever" can be
    quoted in a question about its opposite. Only a successful sense
    selection can make a proposal appear in the response.
    """
    if not key or key in index:
        return ()
    variant = _INCIDENTAL.sub("", key)
    matches = {}
    for term, entries in index.items():
        if term not in key and term not in variant:
            continue
        if _HAN_CHAR.search(term):
            # A span of three characters must still occur uninterrupted.
            if not any(part in key for part in _HAN_TRIGRAM.findall(term)):
                continue
        elif (" " not in term or not re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", key)):
            continue
        for entry in entries.values():
            matches[entry] = max(matches.get(entry, 0), len(term))
    return tuple(sorted(matches, key=lambda x: (-matches[x], x.spelling, x.sense_id))[:5])


def is_description(query: str) -> bool:
    """Distinguish a definition from a short term or translation."""
    key = gloss_key(query)
    return (len(_WORD.findall(key)) >= 4 or len(_HAN_CHAR.findall(key)) >= 9
            or bool(_CATEGORY_END.search(key)))


def _definition_overlap(query: str, candidate: SemanticCandidate) -> bool:
    """Look for a contiguous phrase with a content word, within a single gloss."""
    tokens = _WORD.findall(query)
    triples = {
        tuple(tokens[i:i + 3]) for i in range(len(tokens) - 2)
        if any(len(word) >= 5 and word not in _GENERIC for word in tokens[i:i + 3])
    }
    if not triples:
        return False
    for text in (candidate.definition_nl, candidate.translation_en):
        for part in _SEPARATOR.split(text.casefold()):
            words = _WORD.findall(part)
            if any(tuple(words[i:i + 3]) in triples for i in range(len(words) - 2)):
                return True
    return False


def _equivalents(zh: str, en: str):
    for text in (zh, en):
        for part in _SEPARATOR.split(normalize_query(text)):
            literal = part.strip(_EDGE)
            if literal:
                yield literal, _QUALIFIER.sub("", literal).strip(_EDGE)


def build_gloss_index(rows) -> dict[str, tuple[str, ...]]:
    """A release-pinned inverse index of literal translations to vector hashes.

    A low-frequency equivalent need not be in the initial ANN shortlist.
    Index only the already published, embeddable senses. Values are ordered
    deterministically by editorial rank, then sense ID at load time.
    """
    groups = defaultdict(dict)
    for row in rows:
        for literal, plain in _equivalents(row["zh"], row["en"]):
            groups[literal][row["text_hash"]] = None
            if plain and literal != plain:
                groups[plain][row["text_hash"]] = None
    return {key: tuple(values) for key, values in groups.items()}


@dataclass(frozen=True)
class GlossMatch:
    boost: float = 0.0
    complete: bool = False
    phrase: PhraseGloss | None = None


def _matches_object_slot(query: str, term: str) -> bool:
    """Match a short object inside a labelled Chinese gloss, e.g. 给……洗澡."""
    left, sep, right = term.partition("……")
    if (not sep or left not in {"给", "替", "帮", "把", "为", "对", "向", "使", "让", "将"}
            or not _ZH.fullmatch(right) or not query.startswith(left) or not query.endswith(right)):
        return False
    return _OBJECT.fullmatch(query[len(left):-len(right)]) is not None


def match_gloss(query: str, candidate: SemanticCandidate) -> GlossMatch:
    """Prefer the explicit equivalent, then the unqualified, everyday sense.

    A foreign citation like an English word in a book title is still available
    via lookup, but should not outrank its Dutch translation. Match fragments
    conservatively and preserve the true cosine score in the response.
    """
    query = gloss_key(query)
    if not query:
        return GlossMatch()
    if (_LANGUAGE_LABEL.search(candidate.translation_zh)
            and (query == gloss_key(candidate.lemma)
                 or candidate.definition_nl.casefold().startswith("engels woord voor "))):
        return GlossMatch()
    primary = candidate.sense_order == 1
    complete = query == gloss_key(candidate.definition_nl)
    best = 0.20 if complete else 0.0
    explicit_only = _NEGATION.search(query)
    description = is_description(query)
    # A common word inside a description is usually a clue, not the answer.
    scale = 0.1 if description else 1.0
    if description and not explicit_only and _definition_overlap(query, candidate):
        best = max(best, 0.07)
    for literal, term in _equivalents(candidate.translation_zh, candidate.translation_en):
        if query == literal:
            return GlossMatch(0.39 if primary else 0.31, True)
        if not term or explicit_only:
            continue
        if query == term:
            best = max(best, 0.21 if primary else 0.11)
            complete = True
        elif _matches_object_slot(query, term):
            # An argument can change the sense. Prefer the matching frame
            # over one shared word, but never displace a complete translation.
            best = max(best, 0.17)
        elif term not in query:
            continue
        elif _ZH.fullmatch(term):
            best = max(best, scale * (0.065 if query.endswith(term) else 0.05))
        elif len(term) >= 4 and re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", query):
            best = max(best, scale * 0.05)
    return GlossMatch(best, complete)


def gloss_boost(query: str, candidate: SemanticCandidate) -> float:
    return match_gloss(query, candidate).boost
