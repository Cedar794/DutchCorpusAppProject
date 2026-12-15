from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

from lexicon_search.models import FormSummary, LemmaSummary, LookupCandidate
from lexicon_search.normalization import accent_key, normalize_query, punctuation_key
from lexicon_search.scoring import dictionary_score, normalized_similarity


class DictionaryIndex:
    def __init__(
        self,
        lemmas_by_norm: dict[str, list[LemmaSummary]],
        forms_by_norm: dict[str, list[FormSummary]],
        accent_entries: dict[str, list[LookupCandidate]],
        prefix_entries: dict[str, list[LookupCandidate]],
    ) -> None:
        self.lemmas_by_norm = lemmas_by_norm
        self.forms_by_norm = forms_by_norm
        self.accent_entries = accent_entries
        self.prefix_entries = prefix_entries

    @classmethod
    def from_rows(cls, lemmas: list[LemmaSummary], forms: list[FormSummary]) -> "DictionaryIndex":
        lemmas_by_norm = defaultdict(list)
        forms_by_norm: dict[str, list[FormSummary]] = defaultdict(list)
        accent_entries: dict[str, list[LookupCandidate]] = defaultdict(list)
        prefix_entries: dict[str, list[LookupCandidate]] = defaultdict(list)

        for form in forms:
            forms_by_norm[form.form_norm].append(form)
            candidate = _candidate_from_form(form, form.form_norm, "form_exact")
            if form.lemma.recommend and form.recommend:
                accent_entries[accent_key(form.form_norm)].append(candidate)
                accent_entries[punctuation_key(form.form_norm)].append(candidate)
                prefixes = _prefixes(form.form_norm)
                if form.is_phrase and ("’" in form.form_norm or "'" in form.form_norm):
                    # Mobile keyboards often substitute a typographic apostrophe.
                    # Index each written variant once, keeping the published spelling.
                    plain = form.form_norm.replace("’", "'")
                    prefixes = list(dict.fromkeys(
                        prefixes + _prefixes(plain) + _prefixes(plain.replace("'", "’"))))
                for prefix in prefixes:
                    prefix_entries[prefix].append(candidate)

        for lemma in lemmas:
            lemmas_by_norm[lemma.lemma_norm].append(lemma)
            candidate = _candidate_from_lemma(lemma, "lemma_exact")
            if lemma.recommend:
                accent_entries[accent_key(lemma.lemma_norm)].append(candidate)
                accent_entries[punctuation_key(lemma.lemma_norm)].append(candidate)
                for prefix in _prefixes(lemma.lemma_norm):
                    prefix_entries[prefix].append(candidate)

        for entries in prefix_entries.values():
            entries.sort(key=lambda item: (-item.score, item.lemma.lemma))

        return cls(dict(lemmas_by_norm), dict(forms_by_norm), dict(accent_entries), dict(prefix_entries))

    def lookup(self, query: str, limit: int = 5) -> list[LookupCandidate]:
        normalized = normalize_query(query)
        candidates: list[LookupCandidate] = []

        for form in self.forms_by_norm.get(normalized, []):
            candidates.append(_candidate_from_form(form, normalized, "form_exact"))

        for lemma in self.lemmas_by_norm.get(normalized, []):
            candidates.append(_candidate_from_lemma(lemma, "lemma_exact"))

        if not candidates:
            candidates.extend(self.accent_entries.get(accent_key(normalized), []))

        if not candidates:
            candidates.extend(self.accent_entries.get(punctuation_key(normalized), []))

        return _dedupe_candidates(candidates, normalized, query.strip())[:limit]

    def suggest(self, query: str, limit: int = 10) -> list[LookupCandidate]:
        normalized = normalize_query(query)
        candidates = self.prefix_entries.get(normalized, [])
        ranked = _dedupe_candidates(candidates, normalized, query.strip(),
                                    distinct_phrases=" " in normalized)[:limit]
        return [_suggestion(item, normalized) for item in ranked]

    def alternatives(self, lemma_id: int, spelling: str) -> list[dict]:
        """Expose other exact readings of this spelling, never unverified corpus guesses."""
        key = normalize_query(spelling)
        candidates = [_candidate_from_lemma(w, "lemma_exact") for w in self.lemmas_by_norm.get(key, [])]
        candidates.extend(_candidate_from_form(f, key, "form_exact") for f in self.forms_by_norm.get(key, [])
                          if f.recommend)
        return [c.to_public_dict() for c in _dedupe_candidates(candidates, key, spelling)
                if c.lemma.lemma_id != lemma_id and c.lemma.recommend][:5]


def _prefixes(value: str) -> list[str]:
    maximum = 128 if " " in value else 20
    return [value[:index] for index in range(1, min(len(value), maximum) + 1)]


def _suggestion(item: LookupCandidate, query: str) -> LookupCandidate:
    """The prefix index stores full spellings. Only a completed word is exact."""
    full = normalize_query(item.form or item.lemma.lemma)
    if full == query or (item.match_type == "phrase" and full.replace("’", "'") == query.replace("’", "'")):
        return item
    score = dictionary_score(
        exact_match=False, normalized_similarity_value=len(query) / max(len(full), 1),
        frequency=item.lemma.frequency, is_canonical=item.is_canonical, level=item.lemma.level,
    ).score
    if item.is_canonical and full == item.lemma.lemma_norm:
        return replace(item, match_type="lemma_prefix", form=None, form_id=None,
                       score=score, confidence=min(score, 1.0))
    return replace(item, match_type=item.match_type.replace("_exact", "_prefix"),
                   score=score, confidence=min(score, 1.0))


def _candidate_from_form(form: FormSummary, query: str, match_type: str) -> LookupCandidate:
    # A spelling attested only in the corpus can suggest an entry, but must
    # not claim that the queried spelling is one of its published forms.
    hint = not form.recommend and not form.is_canonical
    breakdown = dictionary_score(
        exact_match=not hint and form.form_norm == query,
        normalized_similarity_value=normalized_similarity(query, form.form_norm),
        frequency=form.frequency or form.lemma.frequency,
        is_canonical=form.is_canonical,
        level=form.lemma.level,
    )
    return LookupCandidate(
        lemma=form.lemma,
        form_id=None if hint else form.form_id,
        form=None if hint else form.form,
        match_type="form_hint" if hint else ("phrase" if form.is_phrase else match_type),
        is_canonical=form.is_canonical and form.recommend,
        has_named_reading=form.has_named_reading and form.recommend,
        score=breakdown.score,
        confidence=min(breakdown.score, 1.0),
    )


def _candidate_from_lemma(lemma: LemmaSummary, match_type: str) -> LookupCandidate:
    breakdown = dictionary_score(
        exact_match=True,
        normalized_similarity_value=1.0,
        frequency=lemma.frequency,
        is_canonical=True,
        level=lemma.level,
    )
    return LookupCandidate(
        lemma=lemma,
        form_id=None,
        form=None,
        match_type=match_type,
        is_canonical=True,
        score=breakdown.score,
        confidence=min(breakdown.score, 1.0),
    )


def _dedupe_candidates(candidates: list[LookupCandidate], query: str, written: str = "",
                       *, distinct_phrases: bool = False) -> list[LookupCandidate]:
    # A frequent inflection of another word must not hide an exact headword.
    def priority(item):
        exact_form = item.form is not None and normalize_query(item.form) == query
        return (item.match_type == "form_hint", item.lemma.lemma_norm != query, item.lemma.lemma != written,
                item.match_type != "lemma_exact" if item.lemma.lemma_norm == query else False,
                item.form != written, not exact_form,
                # An exact base form outranks a participle of another
                # headword; abbreviated and regular forms can also tie at
                # the cap of the frequency boost. Use frequency before A-Z.
                exact_form and not item.is_canonical,
                exact_form and not item.has_named_reading,
                -item.score, -item.lemma.frequency, item.lemma.lemma)

    best: dict[tuple[int, str | None], LookupCandidate] = {}
    for candidate in candidates:
        phrase = candidate.form if distinct_phrases and candidate.match_type == "phrase" else None
        key = candidate.lemma.lemma_id, phrase
        existing = best.get(key)
        if existing is None or priority(candidate) < priority(existing):
            best[key] = candidate
    return sorted(best.values(), key=priority)
