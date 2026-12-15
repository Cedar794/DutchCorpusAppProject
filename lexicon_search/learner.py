"""Read the pinned learner edition. Raw corpus and editorial records stay separate."""
from __future__ import annotations

import json
from typing import Any

from lexicon_search.entry_details import EntryReader, page, public_rows


def part_of_speech(row: dict, primary: bool) -> dict:
    # Imported codes can be more specific than the source app's label set.
    label, english, dutch = {
        "PRON-ADV": ("代副词", "pronominal adverb", "voornaamwoordelijk bijwoord"),
        "ADP": ("介词", "preposition", "voorzetsel"),
        "POST": ("后置词", "postposition", "achterzetsel"),
        "ORDN": ("序数词", "ordinal numeral", "rangtelwoord"),
    }.get(row["pos"], (row["label_zh"], row["label_en"], row["label_nl"]))
    return {
        "lemma_pos_entry_id": row["pid"], "pos": row["pos"], "app_pos": row["app_pos"],
        "label_zh": label, "label_en": english, "label_nl": dutch,
        "gender": row["gender"], "article": row["article"],
        "is_primary": primary, "needs_review": row["needs_review"],
    }


def parts_for_meanings(rows):
    """A shared article is safe only if it covers every noun sense."""
    parts = {}
    for row in rows:
        if row["pos"] not in parts:
            parts[row["pos"]] = part_of_speech(row, not parts)
        elif parts[row["pos"]]["article"] != row["article"]:
            parts[row["pos"]]["article"] = None
    return parts


def example_items(row: dict) -> list[dict[str, Any]]:
    examples = json.loads(row["examples"])
    return [
        {"example_id": ex["id"], "sense_id": row["sense_id"], "ex_nl": ex["nl"],
         "cefr_level": None, "quality_score": None, "source_id": ex.get("src"),
         "edited": ex.get("edited", False),
         "translations": [{"translation_id": ex.get("tid"), "example_id": ex["id"],
                           "lang": "zh", "translation": ex["zh"], "source_id": ex.get("tsrc")}]}
        for ex in examples
    ]


def render_meaning(row: dict, part: dict, ordinal: int) -> dict:
    sid = row["sense_id"]
    examples = example_items(row)
    return {
        "sense_id": sid, "source_sense_ids": row["source_sense_ids"] or [],
        "source_ids": row["source_ids"] or [], "source_id": row["source_id"],
        "editorial_addition": sid >= 1_000_000_000,
        "lemma_pos_entry_id": part["lemma_pos_entry_id"], "pos": part["pos"],
        "article": row["article"], "display_lemma": row["reading"],
        "pos_label_zh": part["label_zh"], "sense_no": ordinal, "app_sense_order": ordinal,
        "definition_nl": row["definition_nl"], "usage_note": row["note_zh"],
        "domain": None, "register": None, "is_primary": ordinal == 1,
        "is_core": row["is_core"], "review_status": row["review_status"], "confidence": None,
        "translation_zh": row["zh"], "translation_en": row["en"],
        "translations": [
            {"translation_id": None, "sense_id": sid, "lang": lang, "gloss": row[lang],
             "explanation": row[lang], "review_status": "unreviewed", "confidence": None,
             "source_id": None, "edited": True}
            for lang in ("zh", "en")
        ],
        "examples": page(examples[:3], len(examples), 0, 3),
        "examples_url": f"/senses/{sid}/examples",
    }


class LearnerReader(EntryReader):
    def __init__(self, database, edition: str):
        super().__init__(database)
        self.edition = edition

    async def _meanings(self, connection, lemma_id):
        # POS is based on the *whole* visible entry, independent of pagination.
        # Attach a corpus POS entry only if it agrees with the revised meaning.
        return await connection.fetch("""
            select m.*, coalesce(s.is_core,false) is_core, s.source_id,
                   coalesce(s.review_status::text,'unreviewed') review_status,
                   p.id pid, p.gender, a.article, r.spelling reading, r.auto_select, coalesce(p.needs_review, true) needs_review,
                   t.app_pos, coalesce(t.app_pos_label_zh,t.description_zh) label_zh,
                   coalesce(t.app_pos_label_en,t.english) label_en, t.dutch label_nl,
                   src.source_sense_ids, src.source_ids
            from learner.meanings m left join public.senses s on s.id=m.sense_id and s.lemma_id=m.lemma_id
            left join learner.articles a on a.edition=m.edition and a.sense_id=m.sense_id
            left join learner.readings r on r.edition=m.edition and r.sense_id=m.sense_id
            join public.pos_tags t on t.tag=m.pos
            left join lateral (
                select id, gender, needs_review from public.lemma_pos_entries
                where lemma_id=m.lemma_id and pos=m.pos order by is_primary desc, id limit 1
            ) p on true
            cross join lateral (
                select array_agg(o.id order by o.id) source_sense_ids,
                       array_agg(distinct o.source_id) filter (where o.source_id is not null) source_ids
                from learner.decisions d join public.senses o on o.id=d.source_sense_id
                where d.edition=m.edition and d.sense_id=m.sense_id
                  and o.review_status<>'rejected' and o.merged_into_sense_id is null
            ) src
            where m.edition=$1 and m.lemma_id=$2 and (m.sense_id>=1000000000
              or (s.review_status<>'rejected' and s.merged_into_sense_id is null))
            order by m.ordinal
        """, self.edition, lemma_id)

    async def _sources(self, connection, result):
        sources = await super()._sources(connection, result)
        for citation in await connection.fetch("""
            select title, url, sense_ids from learner.citations
            where edition=$1 and lemma_id=$2 order by title, url
        """, self.edition, result["lemma_id"]):
            sources.append({
                "source_id": None, "source_key": None, "name": citation["title"],
                "source_type": "reference", "url": citation["url"], "license": None,
                "sense_ids": citation["sense_ids"],
                "license_url": None, "attribution": None, "version": None,
            })
        return sources

    async def load_entry(
        self, lemma_id: int, *, sense_offset=0, sense_limit=20,
        form_offset=0, form_limit=50, example_offset=0, example_limit=5,
        expression_offset=0, expression_limit=20,
    ) -> dict | None:
        async with self.database.acquire() as connection:
            async with connection.transaction(isolation="repeatable_read", readonly=True):
                lemma = await connection.fetchrow("""
                    select w.lemma_id,w.spelling lemma,w.spelling display_lemma,w.kind entry_kind,
                           w.source_lemma_id is null as supplemental,
                           w.edition,case when w.kind='word' then l.level end level,
                           l.level project_level,l.cefr_level,coalesce(l.is_academic,false) is_academic,
                           l.word_family,l.family_head_lemma_id,coalesce(l.needs_review,true) needs_review,
                           l.source_id,
                           coalesce(l.cc100_freq,l.subtlex_freq,0) frequency
                    from learner.words w left join public.lemmas l on l.id=w.source_lemma_id
                    where w.edition=$1 and w.lemma_id=coalesce(
                      (select target_id from learner.redirects where edition=$1 and lemma_id=$2),$2)
                      and (w.source_lemma_id is null or l.review_status='accepted')
                """, self.edition, lemma_id)
                if lemma is None:
                    return None
                result = dict(lemma)
                if result["lemma_id"] != lemma_id:
                    result["requested_lemma_id"] = lemma_id
                    lemma_id = result["lemma_id"]
                result["entry_url"] = f"/entries/{lemma_id}"
                rows = await self._meanings(connection, lemma_id)
                if not rows:
                    return None
                parts = parts_for_meanings(rows)
                result["parts_of_speech"] = list(parts.values())
                result["readings"] = [
                    {"sense_id": r["sense_id"], "sense_no": r["ordinal"], "spelling": r["reading"],
                     **({"auto_select": False} if not r["auto_select"] else {})}
                    for r in rows if r["reading"] and r["reading"] != result["lemma"]
                ]
                senses = [
                    render_meaning(row, parts[row["pos"]], num)
                    for num, row in enumerate(rows[sense_offset:sense_offset+sense_limit], sense_offset+1)
                ]
                result["senses"] = page(senses, len(rows), sense_offset, sense_limit)
                forms = public_rows(await connection.fetch("""
                    select f.id form_id,f.lemma_pos_entry_id,v.spelling form,f.form_type,
                           f.app_form_role,coalesce(v.label_zh,case
                             when v.spelling=$3 then '词头'
                             when f.form_type like '%grammaticalNumber=plural' then '复数'
                             when f.form_type='odwn_tense=pastParticiple' then '过去分词'
                             when f.form_type='odwn_tense=pastTense' then '过去式'
                             else '其他词形' end) display_label_zh,
                           f.display_label_en,f.morph_features,
                           f.is_canonical,f.is_observed,f.needs_review,f.confidence::float8,f.source_id,
                           x.sense_id
                    from learner.forms v join public.forms f on v.form_id=f.id
                    left join learner.form_senses x on x.edition=v.edition and x.lemma_id=v.lemma_id
                                                 and x.spelling=v.spelling
                    where v.edition=$1 and v.lemma_id=$2 and v.visible and f.is_active
                    order by (v.spelling=$3) desc, f.form_norm, f.id
                """, self.edition, lemma_id, result["lemma"]))
                forms.extend(public_rows(await connection.fetch("""
                    select null::bigint form_id,null::bigint lemma_pos_entry_id,spelling form,
                           'editorial' form_type,'dictionary_wordform' app_form_role,
                           label_zh display_label_zh,null::text display_label_en,
                           null::jsonb morph_features,is_base is_canonical,false is_observed,
                           true needs_review,null::float8 confidence,null::bigint source_id,x.sense_id
                    from learner.form_additions left join learner.form_senses x using (edition,lemma_id,spelling)
                    where edition=$1 and lemma_id=$2 order by spelling
                """, self.edition, lemma_id)))
                visible_pos_ids = {p["lemma_pos_entry_id"] for p in parts.values()}
                for form in forms:
                    if form["lemma_pos_entry_id"] not in visible_pos_ids:
                        form["lemma_pos_entry_id"] = None
                result["forms"] = page(forms[form_offset:form_offset+form_limit], len(forms),
                                       form_offset, form_limit)
                # Corpus examples are supplementary, never automatically attached to a meaning.
                corpus = public_rows(await connection.fetch("""
                    select x.id lemma_example_id,x.lemma_pos_entry_id,x.form_id,x.ex_nl,
                           x.quality_score::float8,x.source_id,c.zh
                    from learner.corpus c
                    join public.lemma_examples x on x.id=c.example_id and x.lemma_id=c.lemma_id
                    where c.edition=$1 and c.lemma_id=$2 and x.is_active
                    order by x.quality_score desc nulls last,x.id
                """, self.edition, lemma_id))
                for item in corpus:
                    item["translations"] = [{"lang": "zh", "translation": item.pop("zh"),
                                             "translation_id": None, "source_id": None, "edited": True}]
                result["corpus_examples"] = page(corpus[example_offset:example_offset+example_limit],
                                                 len(corpus), example_offset, example_limit)
                result["corpus_examples"]["sense_disambiguated"] = False
                expressions = public_rows(await connection.fetch("""
                    select e.id expression_id,e.lemma_pos_entry_id,d.sense_id,e.entry_kind,
                           e.expression_type,x.expression_nl,x.definition_nl,null::text usage_note,
                           x.en gloss_en,x.en explanation_en,x.zh gloss_zh,x.zh explanation_zh,
                           x.example_nl,x.example_zh,e.review_status,e.confidence::float8,e.source_id
                    from learner.expressions x
                    join public.lexical_expressions e on e.id=x.expression_id and e.lemma_id=x.lemma_id
                    join learner.decisions d on e.sense_id=d.source_sense_id and d.edition=$1
                    join public.senses s on s.id=e.sense_id and s.lemma_id=e.lemma_id
                    where x.edition=$1 and e.lemma_id=$2
                      and e.review_status<>'rejected' and s.review_status<>'rejected'
                      and s.merged_into_sense_id is null and d.sense_id=any($3::bigint[])
                    order by e.id
                """, self.edition, lemma_id, [r["sense_id"] for r in rows]))
                result["expressions"] = page(
                    expressions[expression_offset:expression_offset+expression_limit],
                    len(expressions), expression_offset, expression_limit)
                result["sources"] = await self._sources(connection, result)
                return result

    async def load_sense_examples(self, sense_id: int, *, offset=0, limit=10) -> dict | None:
        async with self.database.acquire() as connection:
            async with connection.transaction(isolation="repeatable_read", readonly=True):
                row = await connection.fetchrow("""
                    with resolved as (
                        select coalesce(a.target_sense_id,d.sense_id) sense_id
                        from learner.decisions d join public.senses o on o.id=d.source_sense_id
                        join public.lemmas h on h.id=o.lemma_id
                        left join learner.redirects a on a.edition=d.edition and a.lemma_id=o.lemma_id
                        where d.edition=$1 and d.source_sense_id=$2 and d.sense_id is not null
                          and h.review_status='accepted' and o.review_status<>'rejected'
                          and o.merged_into_sense_id is null
                        union all select $2::bigint where $2::bigint>=1000000000
                    )
                    select m.sense_id,m.lemma_id,m.examples from resolved
                    join learner.meanings m using(sense_id)
                    join learner.words w using(edition,lemma_id)
                    left join public.lemmas l on l.id=w.source_lemma_id
                    left join public.senses s on s.id=m.sense_id
                    where m.edition=$1 and (w.source_lemma_id is null or l.review_status='accepted')
                      and (m.sense_id>=1000000000 or
                        (s.review_status<>'rejected' and s.merged_into_sense_id is null))
                """, self.edition, sense_id)
                if not row:
                    return None
                examples = example_items(row)
                result = {"edition": self.edition, "sense_id": row["sense_id"],
                          "requested_sense_id": sense_id, "lemma_id": row["lemma_id"],
                          "entry_url": f"/entries/{row['lemma_id']}",
                          "examples": page(examples[offset:offset+limit], len(examples), offset, limit)}
                result["sources"] = await self._sources(connection, result)
                return result
