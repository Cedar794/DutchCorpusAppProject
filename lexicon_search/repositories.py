from __future__ import annotations

import json
from typing import Any

from lexicon_search.db import Database, vector_literal
from lexicon_search.entry_details import EntryReader, public_text
from lexicon_search.learner import LearnerReader
from lexicon_search.meaning_match import PhraseGloss, build_gloss_index, build_phrase_index
from lexicon_search.normalization import normalize_query
from lexicon_search.models import (
    FormSummary,
    LemmaSummary,
    LookupCandidate,
    RelatedResult,
    SearchLogRecord,
    SemanticCandidate,
)
from lexicon_search.scoring import dictionary_score


class SearchRepository:
    def __init__(self, database: Database) -> None:
        self.database = database
        self.edition = None
        self.words: dict[int, LemmaSummary] = {}
        self.gloss_index: dict[str, tuple[str, ...]] = {}
        self.readings: dict[tuple[int, str], int] = {}
        self.phrases: dict[int, dict[str, PhraseGloss]] = {}
        self.phrase_index: dict[str, dict[int, PhraseGloss]] = {}
        self.reader = EntryReader(database)

    async def load_entry(self, lemma_id: int, **pagination) -> dict | None:
        return await self.reader.load_entry(lemma_id, **pagination)

    async def load_sense_examples(self, sense_id: int, **pagination) -> dict | None:
        return await self.reader.load_sense_examples(sense_id, **pagination)

    async def ping(self):
        async with self.database.acquire() as connection:
            await connection.fetchval('select 1')

    async def embedding_count(self, model, index_version):
        async with self.database.acquire() as connection:
            if self.edition:
                row = await connection.fetchrow("""
                    select count(*) required,count(v.text_hash) indexed
                    from learner.editions e join learner.meanings m using (edition)
                    left join learner.vectors v on v.embedding_model=e.embedding_model
                      and v.text_hash=m.text_hash
                    where e.edition=$1 and e.embedding_model=$2 and e.index_version=$3
                      and m.text_hash is not null
                """, self.edition, model, index_version)
                return row['indexed'] if row['indexed'] == row['required'] else 0
            # One active version must never mix embeddings from different models.
            rows = await connection.fetch(
                'select embedding_model, count(*) n from public.sense_embeddings '
                'where index_version=$1 group by embedding_model', index_version)
        if any(row['embedding_model'] != model for row in rows):
            raise ValueError('Index version contains embeddings from another model')
        return sum(row['n'] for row in rows)

    async def load_dictionary_rows(self) -> tuple[list[LemmaSummary], list[FormSummary]]:
        async with self.database.acquire() as connection:
            # Pin one edition for the lifetime of the in-memory search index.
            if await connection.fetchval("select to_regnamespace('learner') is not null"):
                edition = await connection.fetchval("select edition from learner.editions where active")
                if edition:
                    return await self._load_edition(connection, edition)
            lemma_rows = await connection.fetch(
                """
                select id, lemma, lemma_norm, level, coalesce(cc100_freq, subtlex_freq, 0) as frequency
                from public.lemmas
                where review_status = 'accepted'
                """
            )
            form_rows = await connection.fetch(
                """
                select
                  f.id as form_id,
                  f.form,
                  f.form_norm,
                  f.is_canonical,
                  coalesce(fcs.freq_count, 0) as frequency,
                  l.id as lemma_id,
                  l.lemma,
                  l.lemma_norm,
                  l.level,
                  coalesce(l.cc100_freq, l.subtlex_freq, 0) as lemma_frequency
                from public.forms f
                join public.lemmas l on l.id = f.lemma_id
                left join public.form_corpus_stats fcs on fcs.form_id = f.id
                where l.review_status = 'accepted' and f.is_active
                """
            )

        lemmas = [
            LemmaSummary(
                lemma_id=int(row["id"]),
                lemma=row["lemma"],
                lemma_norm=row["lemma_norm"],
                level=row["level"],
                frequency=int(row["frequency"] or 0),
            )
            for row in lemma_rows
        ]
        lemmas_by_id = {lemma.lemma_id: lemma for lemma in lemmas}
        forms = [
            FormSummary(
                form_id=int(row["form_id"]),
                form=row["form"],
                form_norm=row["form_norm"],
                lemma=lemmas_by_id[int(row["lemma_id"])],
                is_canonical=bool(row["is_canonical"]),
                frequency=int(row["frequency"] or 0),
            )
            for row in form_rows
            if int(row["lemma_id"]) in lemmas_by_id
        ]
        return lemmas, forms

    async def _load_edition(self, connection, edition):
        rows = await connection.fetch("""
            select w.lemma_id,w.spelling,w.kind,l.lemma_norm,l.level,a.target_id,
                   coalesce(l.cc100_freq,l.subtlex_freq,0) frequency
            from learner.words w left join public.lemmas l on l.id=w.source_lemma_id
            left join learner.redirects a using(edition,lemma_id)
            where w.edition=$1 and (w.source_lemma_id is null or l.review_status='accepted')
        """, edition)
        words = {
            r["lemma_id"]: LemmaSummary(
                r["lemma_id"], r["spelling"], normalize_query(r["spelling"]),
                r["level"] if r["kind"] == "word" else None,
                r["frequency"], recommend=r["kind"] != "unresolved",
            ) for r in rows if r["target_id"] is None
        }
        reading_rows = await connection.fetch("""
            select m.lemma_id,r.spelling,m.sense_id,r.auto_select
            from learner.readings r join learner.meanings m using (edition,sense_id)
            where m.edition=$1 order by m.ordinal
        """, edition)
        # Some inflections have their own reading as well as the usual
        # grammatical role. Prefer the entry explaining both, without jumping
        # to the specialised sense (e.g. kleintjes in a fixed expression).
        displayed = {(r["lemma_id"], r["spelling"]) for r in reading_rows if not r["auto_select"]}
        forms = [
            FormSummary(r["form_id"], r["spelling"], normalize_query(r["spelling"]),
                        words[r["lemma_id"]], r["is_canonical"], r["frequency"], r["visible"],
                        has_named_reading=(r["lemma_id"], r["spelling"]) in displayed)
            for r in await connection.fetch("""
                select v.form_id,v.lemma_id,v.spelling,v.visible,f.is_canonical,coalesce(t.freq_count,0) frequency
                from learner.forms v join public.forms f on f.id=v.form_id
                left join public.form_corpus_stats t on t.form_id=v.form_id
                where v.edition=$1 and f.is_active
                union all
                -- An explicitly reviewed base adjective (e.g. aanstaand)
                -- merits the same ranking bonus as a canonical spelling.
                select null::bigint,lemma_id,spelling,true,is_base,0
                from learner.form_additions
                where edition=$1
            """, edition)
            if r["lemma_id"] in words
        ]
        for r in rows:
            # Keep older underscored spellings and links searchable.
            word = words.get(r["target_id"] or r["lemma_id"])
            if word and r["lemma_norm"] and r["lemma_norm"] != word.lemma_norm:
                forms.append(FormSummary(None, word.lemma, r["lemma_norm"], word, True,
                                         word.frequency, recommend=False))
        # Preserve the word ID for deep links. The exact, case-sensitive
        # spelling selects a reading only when the user supplied that spelling.
        readings = {}
        known = {(f.lemma.lemma_id, f.form_norm) for f in forms if f.recommend}
        for r in reading_rows:
            if not r["auto_select"]:
                continue
            word = words.get(r["lemma_id"])
            if not word or not word.recommend or word.lemma == r["spelling"]:
                continue
            readings.setdefault((word.lemma_id, r["spelling"]), r["sense_id"])
            key = normalize_query(r["spelling"])
            if key != word.lemma_norm and (word.lemma_id, key) not in known:
                forms.append(FormSummary(None, r["spelling"], key, word, False, 0))
                known.add((word.lemma_id, key))
        # Case-aware inflection links are explicit. Inferring them from a
        # suffix would mix e.g. Schotten (people) and schotten (partitions).
        for r in await connection.fetch("""
            select lemma_id, spelling, sense_id from learner.form_senses where edition=$1
        """, edition):
            readings[r["lemma_id"], r["spelling"]] = r["sense_id"]
        self.readings = readings
        phrases: dict[int, dict[str, PhraseGloss]] = {}
        for r in await connection.fetch("""
            select m.lemma_id,p.phrase,p.sense_id,m.text_hash,g.zh,g.en,g.equivalents_nl,
                   array(select a.alias from learner.phrase_aliases a
                          where a.edition=p.edition and a.phrase=p.phrase
                          order by a.alias) as aliases
            from learner.phrases p join learner.meanings m using (edition,sense_id)
            left join learner.phrase_glosses g on g.edition=p.edition and g.phrase=p.phrase
            where p.edition=$1 and m.text_hash is not null order by m.ordinal,p.phrase,m.sense_id
        """, edition):
            word = words.get(r["lemma_id"])
            if word and word.recommend:
                phrase = r["phrase"]
                phrases.setdefault(word.lemma_id, {})[phrase] = PhraseGloss(
                    phrase, r["sense_id"], r["text_hash"], r["zh"], r["en"], r["equivalents_nl"],
                    tuple(r["aliases"]))
                forms.append(FormSummary(None, phrase, normalize_query(phrase), word, False, 0,
                                         is_phrase=True))
        self.phrases = phrases
        self.phrase_index = build_phrase_index(p for group in phrases.values() for p in group.values())
        self.gloss_index = build_gloss_index(await connection.fetch("""
            select m.zh,m.en,m.text_hash
            from learner.meanings m join learner.words w using (edition,lemma_id)
            where m.edition=$1 and m.text_hash is not null and w.kind<>'unresolved'
            order by m.ordinal,m.sense_id
        """, edition))
        self.words = words
        self.edition = edition
        self.reader = LearnerReader(self.database, edition)
        return list(words.values()), forms

    async def match_senses(
        self,
        embedding: list[float],
        candidate_count: int,
        index_version: str,
        *, gloss_hashes: tuple[str, ...] = (),
    ) -> list[SemanticCandidate]:
        literal = vector_literal(embedding)
        async with self.database.acquire() as connection:
            if self.edition:
                async with connection.transaction(readonly=True):
                    # HNSW defaults to 40. Allow for earlier revisions in the shared vector table.
                    search_width = min(1000, max(100, candidate_count * 3))
                    await connection.execute(f"set local hnsw.ef_search={search_width}")
                    rows = await connection.fetch("""
                    with nearest as materialized (
                      select v.text_hash, v.embedding <=> $1::extensions.vector(1024) distance
                      from learner.vectors v
                      where v.embedding_model=(select embedding_model from learner.editions
                        where edition=$4 and index_version=$3)
                      order by v.embedding <=> $1::extensions.vector(1024) limit $5
                    ), combined as (
                      select * from nearest
                      union all
                      select v.text_hash, v.embedding <=> $1::extensions.vector(1024) distance
                      from learner.vectors v
                      where v.embedding_model=(select embedding_model from learner.editions
                        where edition=$4 and index_version=$3)
                        and v.text_hash=any($6::text[])
                        and not exists(select 1 from nearest n where n.text_hash=v.text_hash)
                    )
                    select m.sense_id,m.lemma_id,m.ordinal,m.pos,w.spelling lemma,r.spelling reading,
                           case when w.kind='word' then l.level end level,
                           m.definition_nl,m.zh translation_zh,m.en translation_en,
                           1.0-n.distance similarity,coalesce(l.cc100_freq,l.subtlex_freq,0) frequency
                    from combined n join learner.meanings m on m.text_hash=n.text_hash and m.edition=$4
                    join learner.words w using (edition,lemma_id)
                    left join learner.readings r on r.edition=m.edition and r.sense_id=m.sense_id
                    left join public.lemmas l on l.id=w.source_lemma_id
                    left join public.senses s on s.id=m.sense_id
                    where (w.source_lemma_id is null or l.review_status='accepted') and w.kind<>'unresolved'
                      and (m.sense_id>=1000000000 or (s.review_status<>'rejected'
                        and s.merged_into_sense_id is null))
                    order by (n.text_hash=any($6::text[])) desc,n.distance,m.ordinal,m.sense_id
                    limit $2::integer+cardinality($6::text[])
                    """, literal, candidate_count, index_version, self.edition, search_width, gloss_hashes)
            else:
                rows = await connection.fetch("""
                select *
                from public.match_senses($1::extensions.vector(1024), $2::integer, $3::text)
                """, literal, candidate_count, index_version)
        return [
            SemanticCandidate(
                sense_id=int(row["sense_id"]),
                lemma_id=int(row["lemma_id"]),
                lemma=row["lemma"],
                level=row["level"],
                definition_nl=row["definition_nl"] or "",
                translation_zh=row["translation_zh"] or "",
                translation_en=row["translation_en"] or "",
                vector_similarity=float(row["similarity"]),
                sense_order=row["ordinal"] if self.edition else None,
                reading=row["reading"] if self.edition else None,
                pos=row["pos"] if self.edition else None,
                frequency=int(row["frequency"] or 0),
            )
            for row in rows
        ]

    async def fuzzy_lookup(self, query_norm: str, limit: int) -> list[LookupCandidate]:
        async with self.database.acquire() as connection:
            if self.edition:
                rows = await connection.fetch("""
                    with hits as (
                        select lemma_id,null::bigint form_id,null::text form,true is_canonical,
                               'lemma_fuzzy' match_type,similarity(lower(spelling),$1) text_similarity
                        from learner.words where edition=$3 and lower(spelling) % $1
                        union all
                        select f.lemma_id,f.id,v.spelling,f.is_canonical,
                               'form_fuzzy',similarity(lower(v.spelling),$1)
                        from public.forms f join learner.forms v on v.form_id=f.id
                        where v.edition=$3 and v.visible and f.is_active and lower(v.spelling) % $1
                        union all
                        select lemma_id,null::bigint,spelling,is_base,'form_fuzzy',similarity(lower(spelling),$1)
                        from learner.form_additions where edition=$3 and lower(spelling) % $1
                    )
                    select * from (
                        select distinct on (h.lemma_id) h.*,w.spelling lemma,lower(w.spelling) lemma_norm,
                            case when w.kind='word' then l.level end level,
                            coalesce(l.cc100_freq,l.subtlex_freq,0) frequency
                        from hits h join learner.words w using(lemma_id)
                        left join public.lemmas l on l.id=w.source_lemma_id
                        where w.edition=$3 and w.kind<>'unresolved'
                          and (w.source_lemma_id is null or l.review_status='accepted')
                          and not exists (select 1 from learner.redirects a
                            where a.edition=$3 and a.lemma_id=w.lemma_id)
                        order by h.lemma_id,h.text_similarity desc,h.is_canonical desc,h.form_id
                    ) c order by text_similarity desc,frequency desc,lemma limit $2
                """, query_norm, limit, self.edition)
            else:
                rows = await connection.fetch("""
                select *
                from (
                  select distinct on (lemma_id) *
                  from (
                  select
                    l.id as lemma_id,
                    l.lemma,
                    l.lemma_norm,
                    l.level,
                    coalesce(l.cc100_freq, l.subtlex_freq, 0) as frequency,
                    null::bigint as form_id,
                    null::text as form,
                    true as is_canonical,
                    'lemma_fuzzy' as match_type,
                    similarity(l.lemma_norm, $1) as text_similarity
                  from public.lemmas l
                  where l.review_status = 'accepted'
                    and l.lemma_norm % $1
                  union all
                  select
                    l.id as lemma_id,
                    l.lemma,
                    l.lemma_norm,
                    l.level,
                    coalesce(fcs.freq_count, l.cc100_freq, l.subtlex_freq, 0) as frequency,
                    f.id as form_id,
                    f.form,
                    f.is_canonical,
                    'form_fuzzy' as match_type,
                    similarity(f.form_norm, $1) as text_similarity
                  from public.forms f
                  join public.lemmas l on l.id = f.lemma_id
                  left join public.form_corpus_stats fcs on fcs.form_id = f.id
                  where l.review_status = 'accepted' and f.is_active
                    and f.form_norm % $1
                  ) candidates
                  order by lemma_id, text_similarity desc, frequency desc, is_canonical desc
                ) unique_candidates
                order by text_similarity desc, frequency desc, lemma asc
                limit $2
                """, query_norm, limit)
        output = []
        for row in rows:
            lemma = self.words.get(row["lemma_id"]) or LemmaSummary(
                lemma_id=int(row["lemma_id"]),
                lemma=row["lemma"],
                lemma_norm=row["lemma_norm"],
                level=row["level"],
                frequency=int(row["frequency"] or 0),
            )
            breakdown = dictionary_score(
                exact_match=False,
                normalized_similarity_value=float(row["text_similarity"] or 0.0),
                frequency=int(row["frequency"] or 0),
                is_canonical=bool(row["is_canonical"]),
                level=lemma.level,
            )
            output.append(
                LookupCandidate(
                    lemma=lemma,
                    form_id=None if row["form_id"] is None else int(row["form_id"]),
                    form=row["form"],
                    match_type=row["match_type"],
                    score=breakdown.score,
                    confidence=min(breakdown.score, 1.0),
                )
            )
        return output

    async def fuzzy_suggest(self, query_norm: str, limit: int) -> list[LookupCandidate]:
        return await self.fuzzy_lookup(query_norm, limit)

    async def write_query_log(self, record: SearchLogRecord, request_metadata: dict[str, Any]) -> None:
        async with self.database.acquire() as connection:
            await connection.execute(
                """
                insert into public.search_query_logs (
                  query, mode, detected_language, latency_ms, candidate_count, result_count,
                  top_lemma_ids, top_sense_ids, cache_hit, embedding_model, index_version, request_metadata
                )
                values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12::jsonb)
                """,
                record.query,
                record.mode,
                record.detected_language,
                record.latency_ms,
                record.candidate_count,
                record.result_count,
                record.top_lemma_ids,
                record.top_sense_ids,
                record.cache_hit,
                record.embedding_model,
                record.index_version,
                json.dumps(request_metadata, ensure_ascii=False, sort_keys=True),
            )

    async def load_related_results(self, lemma_ids: list[int], sense_ids: list[int]) -> list[RelatedResult]:
        if not lemma_ids and not sense_ids:
            return []
        async with self.database.acquire() as connection:
            if self.edition:
                # Never expand a learner hit by the headword alone. Even a
                # word-family link can be misleading for a different homonym.
                rows = await connection.fetch("""
                    select distinct on (r.from_sense_id, r.to_sense_id, r.source, r.relation_type)
                           t.lemma_id, f.lemma_id source_lemma_id, r.from_sense_id, r.to_sense_id,
                           r.source, r.relation_type, r.confidence::double precision score,
                           t.zh, t.en, t.definition_nl, w.spelling display_lemma
                    from learner.relation_reviews r
                    join learner.meanings f on f.edition=r.edition and f.sense_id=r.from_sense_id
                    join learner.meanings t on t.edition=r.edition and t.sense_id=r.to_sense_id
                    join learner.words fw on fw.edition=f.edition and fw.lemma_id=f.lemma_id
                    join learner.words tw on tw.edition=t.edition and tw.lemma_id=t.lemma_id
                    left join learner.readings w on w.edition=t.edition and w.sense_id=t.sense_id
                    left join public.lemmas fl on fl.id=fw.source_lemma_id
                    left join public.lemmas tl on tl.id=tw.source_lemma_id
                    left join public.senses fs on fs.id=f.sense_id and fs.lemma_id=f.lemma_id
                    left join public.senses ts on ts.id=t.sense_id and ts.lemma_id=t.lemma_id
                    where r.edition=$1 and r.relation_type is not null
                      and f.lemma_id=any($2::bigint[]) and r.from_sense_id=any($3::bigint[])
                      and f.text_hash is not null and t.text_hash is not null and f.lemma_id<>t.lemma_id
                      and (fw.source_lemma_id is null or fl.review_status='accepted')
                      and (tw.source_lemma_id is null or tl.review_status='accepted')
                      and (f.sense_id>=1000000000 or (fs.review_status<>'rejected'
                           and fs.merged_into_sense_id is null))
                      and (t.sense_id>=1000000000 or (ts.review_status<>'rejected'
                           and ts.merged_into_sense_id is null))
                    order by r.from_sense_id,r.to_sense_id,r.source,r.relation_type,r.confidence desc
                """, self.edition, lemma_ids, sense_ids)
                return [
                    RelatedResult(
                        lemma_id=r["lemma_id"], lemma=self.words[r["lemma_id"]].lemma,
                        relation_type=r["relation_type"], source_result_lemma_id=r["source_lemma_id"],
                        source_result_sense_id=r["from_sense_id"], source=r["source"], score=r["score"],
                        level=self.words[r["lemma_id"]].level,
                        matched_sense={
                            "sense_id": r["to_sense_id"], "definition_nl": public_text(r["definition_nl"]),
                            "translation_zh": public_text(r["zh"]), "translation_en": public_text(r["en"]),
                            **({"display_lemma": r["display_lemma"]} if r["display_lemma"] else {}),
                        },
                    )
                    for r in rows if r["lemma_id"] in self.words and self.words[r["lemma_id"]].recommend
                ]
            rows = await connection.fetch("""
                select
                  lr.lemma_id_to as lemma_id,
                  l.lemma,
                  lr.relation_type,
                  lr.lemma_id_from as source_result_lemma_id,
                  null::bigint as source_result_sense_id,
                  'lemma_relations' as source,
                  lr.confidence::double precision as score
                from public.lemma_relations lr
                join public.lemmas l on l.id = lr.lemma_id_to
                where lr.lemma_id_from = any($1::bigint[]) and l.review_status='accepted'
                union all
                select
                  target.lemma_id as lemma_id,
                  l.lemma,
                  sr.relation_type,
                  source.lemma_id as source_result_lemma_id,
                  sr.sense_id_from as source_result_sense_id,
                  'sense_relations' as source,
                  sr.confidence::double precision as score
                from public.sense_relations sr
                join public.senses source on source.id = sr.sense_id_from
                join public.senses target on target.id = sr.sense_id_to
                join public.lemmas l on l.id = target.lemma_id
                where sr.sense_id_from = any($2::bigint[])
                  and sr.sense_id_to is not null
                  and source.review_status <> 'rejected'
                  and target.review_status <> 'rejected' and l.review_status='accepted'
            """, lemma_ids, sense_ids)
        return [
            RelatedResult(
                lemma_id=int(row["lemma_id"]), lemma=row["lemma"], relation_type=row["relation_type"],
                source_result_lemma_id=int(row["source_result_lemma_id"]),
                source_result_sense_id=row["source_result_sense_id"], source=row["source"],
                score=float(row["score"] or 0.0),
            )
            for row in rows
        ]

    async def load_senses_for_embedding(self, limit=None) -> list["SenseEmbeddingInput"]:
        from lexicon_search.index_builder import SenseEmbeddingInput

        async with self.database.acquire() as connection:
            rows = await connection.fetch(
                """
                select s.id as sense_id, l.lemma, l.level, coalesce(p.pos, '') as pos,
                       coalesce(nullif(s.display_definition_nl, ''), s.definition_nl, '') as definition_nl,
                       coalesce(zh.gloss, '') as translation_zh,
                       coalesce(en.gloss, '') as translation_en
                from public.senses s
                join public.lemmas l on l.id=s.lemma_id
                left join public.lemma_pos_entries p on p.id=s.lemma_pos_entry_id
                left join lateral (
                    select gloss from public.sense_translations
                    where sense_id=s.id and lang='zh' and review_status<>'rejected' and btrim(gloss)<>''
                    order by case review_status when 'accepted' then 0 when 'needs_review' then 1 else 2 end,
                      confidence desc nulls last, id desc limit 1
                ) zh on true
                left join lateral (
                    select gloss from public.sense_translations
                    where sense_id=s.id and lang='en' and review_status<>'rejected' and btrim(gloss)<>''
                    order by case review_status when 'accepted' then 0 when 'needs_review' then 1 else 2 end,
                      confidence desc nulls last, id desc limit 1
                ) en on true
                where s.merged_into_sense_id is null and s.review_status<>'rejected'
                  and l.review_status='accepted'
                  and btrim(coalesce(nullif(s.display_definition_nl, ''),s.definition_nl,'')) <> ''
                order by row_number() over (
                    partition by l.level, coalesce(p.pos, '')
                    order by coalesce(l.cc100_freq, l.subtlex_freq, 0) desc, s.id
                ), l.level, coalesce(p.pos, ''), s.id
                limit $1
                """, limit,
            )
        return [SenseEmbeddingInput(**dict(row)) for row in rows]

    async def load_embedding_hashes(self, model, dimension, version):
        async with self.database.acquire() as connection:
            rows = await connection.fetch(
                'select sense_id, embedding_text_hash from public.sense_embeddings '
                'where embedding_model=$1 and embedding_dim=$2 and index_version=$3',
                model, dimension, version)
        return {row['sense_id']: row['embedding_text_hash'] for row in rows}

    async def upsert_sense_embeddings(self, rows: list[tuple[int, str, int, str, str, str, str]]) -> None:
        if not rows:
            return
        async with self.database.acquire() as connection:
            await connection.executemany(
                """
                insert into public.sense_embeddings (
                  sense_id, embedding_model, embedding_dim, embedding,
                  embedding_text_hash, embedding_text_preview, index_version
                )
                values ($1, $2, $3, $4::extensions.vector(1024), $5, $6, $7)
                on conflict (sense_id, embedding_model, embedding_dim) do update set
                  embedding = excluded.embedding,
                  embedding_text_hash = excluded.embedding_text_hash,
                  embedding_text_preview = excluded.embedding_text_preview,
                  index_version = excluded.index_version,
                  updated_at = now()
                """,
                rows,
            )
