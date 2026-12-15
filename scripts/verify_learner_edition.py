#!/usr/bin/env python3
"""Read-only release checks using the deployed service role, without external calls.

Run against a restored database with DATABASE_URL set. The default requires an
active edition. --candidate checks an inactive release without switching traffic.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lexicon_search.db import Database
from lexicon_search.dictionary import DictionaryIndex
from lexicon_search.meaning_match import phrase_key
from lexicon_search.repositories import SearchRepository
from lexicon_search.service import SearchService
from scripts.frontend_api_contracts import (
    EntryResponse, LookupResponse, SenseExamplesResponse, SuggestResponse,
)

CHINESE = re.compile(r"[\u3400-\u9fff]")
DEBRIS = re.compile(
    r"woordenboek vermeldt (?:ook )?(?:deze betekenis|dit gebruik)|historische benaming voor een hoeveelheid|"
    r"#aigc|\[\d+\]|,,|(?:on)?overgankelijk|inergatief|ditransitief|\bgeen meervoud\b|"
    r"\b(?:synset|wordnet)\b|this is used to mean|this means to sense|or be in that state|"
    r"表示.{0,40}这一用法|表示词义|这个动作或状态|或处于该状态", re.I)


def require(condition, item):
    if not condition:
        raise ValueError(f"Edition check failed at {item}")


def check_example(example, item):
    require(example['ex_nl'] and not CHINESE.search(example['ex_nl']), item)
    require(not DEBRIS.search(example['ex_nl']), item)
    require(any(t['lang'] == 'zh' and CHINESE.search(t['translation'])
                for t in example['translations']), item)


def check_entry(entry, word, edition):
    lid = word.lemma_id
    EntryResponse.model_validate(entry, strict=True)
    require(entry and entry['lemma_id'] == lid and entry['lemma'] == word.lemma, lid)
    require(entry['level'] == word.level and entry['edition'] == edition, lid)
    senses = entry['senses']['items']
    require(0 < len(senses) == entry['senses']['total'], lid)
    require(len({s['translation_zh'] for s in senses}) == len(senses), lid)
    tags = [(p['pos'], p['label_zh']) for p in entry['parts_of_speech']]
    require(list(dict.fromkeys((s['pos'], s['pos_label_zh']) for s in senses)) == tags, lid)
    require(all(label and CHINESE.search(label) for _, label in tags), lid)
    require(entry['supplemental'] == (lid >= 1_000_000_000), ('supplemental',lid))
    refs = [s for s in entry['sources'] if s['source_type'] == 'reference']
    if entry['supplemental']:
        require(entry['level'] is None and entry['project_level'] is None and refs and
                all(s['editorial_addition'] for s in senses), ('new lemma',lid))
    ids = {s['sense_id'] for s in senses}
    for ref in refs:
        require(ref['name'] and ref['url'].startswith('https://') and set(ref['sense_ids']) <= ids,
                ('reference',lid))
    require([{k: v for k, v in reading.items() if k != 'auto_select'} for reading in entry['readings']] == [
        {'sense_id': s['sense_id'], 'sense_no': s['sense_no'], 'spelling': s['display_lemma']}
        for s in senses if s['display_lemma']], ('readings',lid))
    for part in entry['parts_of_speech']:
        articles = {s['article'] for s in senses if s['pos'] == part['pos']}
        require(part['article'] == (next(iter(articles)) if len(articles) == 1 else None),
                ('part article',lid))
    seen = set()
    for i, s in enumerate(senses, 1):
        sid = s['sense_id']
        require(s['sense_no'] == i and s['is_primary'] == (i == 1), sid)
        require(s['article'] is None or (s['pos'] == 'NOUN' and s['article'] in ('de', 'het', 'de / het')),
                ('article',sid))
        require(s['display_lemma'] is None or (s['display_lemma'] != word.lemma and
                not CHINESE.search(s['display_lemma'])), ('reading',sid))
        require(bool(s['source_sense_ids']) != s['editorial_addition'], sid)
        require(s['editorial_addition'] or sid in s['source_sense_ids'], sid)
        zh, en, nl = s['translation_zh'], s['translation_en'], s['definition_nl']
        require(zh and CHINESE.search(zh) and not re.search('[a-zA-Z]{4}', zh), sid)
        require(en and nl and not CHINESE.search(en + nl), sid)
        require(not s['usage_note'] or CHINESE.search(s['usage_note']), sid)
        require(not DEBRIS.search('|'.join([zh, en, nl, s['usage_note'] or ''])), sid)
        require([t['gloss'] for t in s['translations']] == [zh, en], sid)
        require(0 < len(s['examples']['items']) <= s['examples']['total'], sid)
        for e in s['examples']['items']:
            check_example(e, sid)
            require(e['sense_id'] == sid and e['ex_nl'].casefold() not in seen, sid)
            seen.add(e['ex_nl'].casefold())
    for name, key in [('forms','form'),('corpus_examples','ex_nl'),('expressions','expression_nl')]:
        group = entry[name]
        require(len({x[key] for x in group['items']}) == len(group['items']), (lid,name))
    pos_ids = {p['lemma_pos_entry_id'] for p in entry['parts_of_speech']}
    require(all(f['lemma_pos_entry_id'] is None or f['lemma_pos_entry_id'] in pos_ids
                for f in entry['forms']['items']), ('unrelated form POS',lid))
    require(all(f['display_label_zh'] and f['display_label_zh'] != '其他词形'
                for f in entry['forms']['items']), ('generic form label', lid))
    for ex in entry['corpus_examples']['items']:
        check_example(ex, (lid,ex['lemma_example_id']))
    for x in entry['expressions']['items']:
        require(x['sense_id'] in {s['sense_id'] for s in senses}
                and CHINESE.search(x['explanation_zh']) and CHINESE.search(x['example_zh']), lid)
    require(all(w['lemma_id'] != lid for w in entry['alternatives']), lid)


async def verify_relations(db, repo):
    """Compare every reviewed edge to the exact payload delivered by the search repository."""
    async with db.acquire() as c:
        counts = await c.fetchrow("""
            select count(*) reviews, count(*) filter (where relation_type is null) withheld,
                   (select count(*) from public.sense_relations)
                   + (select count(*) from public.lemma_relations) raw_count
              from learner.relation_reviews where edition=$1
        """, repo.edition)
        require(counts['reviews'] == counts['raw_count'] > 0, 'missing relation reviews')
        rows = await c.fetch("""
            select r.source, r.relation_type, r.from_sense_id, r.to_sense_id,
                   f.lemma_id src, t.lemma_id dst, t.zh, t.en, t.definition_nl, w.spelling,
                   max(r.confidence)::double precision confidence
              from learner.relation_reviews r
              join learner.meanings f on f.edition=r.edition and f.sense_id=r.from_sense_id
              join learner.meanings t on t.edition=r.edition and t.sense_id=r.to_sense_id
              left join learner.readings w on w.edition=t.edition and w.sense_id=t.sense_id
              where r.edition=$1 and r.relation_type is not null
              group by 1,2,3,4,5,6,7,8,9,10
        """, repo.edition)
    expected = {}
    owners = {}
    for r in rows:
        a, b = r['from_sense_id'], r['to_sense_id']
        require(r['src'] != r['dst'] and a != b, ('self relation', a, b))
        owners[a] = r['src']
        key = (a, b, r['source'], r['relation_type'])
        require(key not in expected, ('duplicate relation', key))
        expected[key] = r
    require(expected and not any({a,b} == {2879,44104} for a,b,_,_ in expected), 'electronic base / baseball')
    require((1504,16099,'sense_relations','same_synset') in expected, 'emphasise / underline')
    for a,b,source,kind in expected:
        if source == 'sense_relations':
            require((b,a,source,kind) in expected, ('asymmetric',a,b))
    # Every source with an edge must be isolated from other senses on that word.
    # Repeat the query in batches so we also cover graph fan-out and deduplication.
    seen = set()
    sources = sorted(owners)
    for start in range(0, len(sources), 250):
        batch = sources[start:start+250]
        matches = await repo.load_related_results(list({owners[s] for s in batch}), batch)
        for item in matches:
            sense = item.matched_sense
            a = item.source_result_sense_id
            require(sense and a in batch, ('unmatched relation',a))
            key = a, sense['sense_id'], item.source, item.relation_type
            require(key in expected and key not in seen, ('unexpected relation', key))
            row = expected[key]
            word = repo.words[row['dst']]
            require(item.source_result_lemma_id == row['src'] and item.lemma_id == row['dst']
                    and item.lemma == word.lemma and item.level == word.level
                    and sense['translation_zh'] == row['zh'] and sense['translation_en'] == row['en']
                    and sense['definition_nl'] == row['definition_nl']
                    and sense.get('display_lemma') == row['spelling']
                    and abs(item.score - row['confidence']) < 1e-8, ('related payload',key))
            seen.add(key)
    require(seen == expected.keys(), ('missing relations',len(expected.keys()-seen)))
    for sid in (1504,16099,2879,44104,4573,32197,2021,360):
        lid = await _sense_owner(db, repo.edition, sid)
        require(lid in repo.words, ('no source', sid))
        matches = await repo.load_related_results([lid], [sid])
        require({(m.matched_sense['sense_id'], m.relation_type) for m in matches} ==
                {(b,t) for a,b,_,t in expected if a == sid}, ('leaked meaning', sid))
        require(not await repo.load_related_results([lid], []), ('lemma-only relation', lid))
    return {'relation_reviews':counts['reviews'], 'withheld_relations':counts['withheld'],
            'unique_directed_links': len(seen), 'linked_meanings': len(sources)}


async def _sense_owner(db, edition, sid):
    async with db.acquire() as c:
        return await c.fetchval('select lemma_id from learner.meanings where edition=$1 and sense_id=$2',
                                edition, sid)


async def validate(db, options):
    repo = SearchRepository(db)
    if options.candidate:
        async with db.acquire() as c:
            words, forms = await repo._load_edition(c, options.edition)
    else:
        words, forms = await repo.load_dictionary_rows()
    require(repo.edition == options.edition and words and forms, 'dictionary')
    edition = repo.edition
    async with db.acquire() as c:
        require(not await c.fetchval(
            "select has_table_privilege('learner.meanings','UPDATE') or "
            "has_function_privilege('learner.activate(text)','EXECUTE')"), 'use service role')
        version = await c.fetchrow("select * from learner.editions where edition=$1", edition)
        aliases = dict(await c.fetch("select lemma_id,target_id from learner.redirects where edition=$1", edition))
        source_senses = await c.fetch("""
            select d.source_sense_id,case when d.sense_id is not null
                   then coalesce(a.target_sense_id,d.sense_id) end target
            from learner.decisions d join public.senses s on d.source_sense_id=s.id
            left join learner.redirects a on d.edition=a.edition and s.lemma_id=a.lemma_id
            where d.edition=$1
            union all
            select sense_id,sense_id from learner.meanings where edition=$1 and sense_id>=1000000000
        """, edition)
        totals = dict(await c.fetchrow("""
            select
              (select count(*) from learner.words where edition=$1) headwords,
              (select count(*) from learner.words where edition=$1 and source_lemma_id is null) supplemental,
              (select count(*) from learner.readings where edition=$1) readings,
              (select count(*) from learner.form_senses where edition=$1) form_senses,
              (select count(*) from learner.phrases where edition=$1) phrases,
              (select count(*) from learner.phrase_glosses where edition=$1) phrase_glosses,
              (select count(*) from learner.phrase_aliases where edition=$1) phrase_aliases,
              (select count(*) from learner.articles where edition=$1) articles,
              (select count(*) from learner.citations where edition=$1) citations,
              (select count(*) from learner.meanings m where edition=$1 and not exists
                (select 1 from learner.redirects r where r.edition=m.edition and r.lemma_id=m.lemma_id)) meanings,
              (select count(*) from learner.corpus where edition=$1) corpus,
              (select count(*) from learner.expressions where edition=$1) expressions,
              (select count(*) from learner.meanings where edition=$1 and text_hash is not null) vectors
        """, edition))
    model, index_id = version['embedding_model'], version['index_version']
    index = DictionaryIndex.from_rows(words, forms)
    service = SearchService(index, None, repo, log_queries=False, embedding_model=model, index_version=index_id)
    report = Counter(entries=len(words), aliases=len(aliases), forms=len(forms))
    require(len(words) + len(aliases) == totals['headwords'], 'headword coverage')
    if options.usage:
        from scripts.learner_usage_cases import verify_usage
        report.update(await verify_usage(service))
        report.update(await verify_relations(db, repo))
        # Exercise the same top match as a normal lookup. A legitimate
        # homograph can win only if the intended entry is still reachable.
        for form in forms:
            if not form.recommend:
                continue
            lid = form.lemma.lemma_id
            hits = index.lookup(form.form)
            require(hits and hits[0].confidence >= 0.85, ('not reachable', lid, form.form))
            best_id = hits[0].lemma.lemma_id
            if best_id == lid:
                report['direct_routes'] += 1
            else:
                alternatives = index.alternatives(best_id, form.form)
                require(any(a['lemma_id'] == lid for a in alternatives),
                        ('unreachable homograph', form.form, lid, best_id))
                report['alternative_routes'] += 1
        print('relations', report['relation_reviews'], report['unique_directed_links'], flush=True)
        print('usage', report['usage_cases'], report['linked_forms'], report['alternative_links'], flush=True)
    references = {}
    # The pagination sample includes every hundredth entry. Database row
    # order can vary across identical restores, so sample by stable ID order.
    for i, word in enumerate(sorted(words, key=lambda item: item.lemma_id)):
        lid = word.lemma_id
        result = await service.lookup(word.lemma)
        LookupResponse.model_validate(result, strict=True)
        require((result['best_match'] or {}).get('lemma_id') == lid, ('lookup',lid))
        if not word.recommend:
            require(not any(item.lemma.lemma_id == lid for item in index.suggest(word.lemma)), ('unresolved',lid))
            report['unresolved'] += 1
        entry = await service.entry(lid, sense_limit=50, example_limit=20, form_limit=100)
        check_entry(entry, word, edition)
        report['supplemental'] += int(entry['supplemental'])
        report['readings'] += len(entry['readings'])
        for reading in entry['readings']:
            if reading.get('auto_select') is False:
                spelling = reading['spelling']
                require((lid, spelling) not in repo.readings, ('forced reading',lid,spelling))
                require(any(f['form'] == spelling for f in entry['forms']['items']),
                        ('missing inflection',lid,spelling))
                report['display_only'] += 1
        ids = {s['sense_id'] for s in entry['senses']['items']}
        for phrase in entry['phrases']:
            spelling = phrase['spelling']
            best = (await service.lookup(spelling))['best_match']
            require(phrase['sense_id'] in ids and best and best['lemma_id'] == lid
                    and best['match_type'] == 'phrase' and best['reading'] == phrase
                    and all(f['form'] != spelling for f in entry['forms']['items']),
                    ('collocation', spelling, lid))
            report['phrases'] += 1
            if phrase.get('translation_zh') and phrase.get('translation_en'):
                report['phrase_glosses'] += 1
                match = repo.phrase_index[phrase_key(spelling)][phrase['sense_id']]
                require(match.public() == phrase, ('wrong phrase gloss', spelling, lid))
                for alias in match.aliases:
                    target = repo.phrase_index.get(phrase_key(alias), {}).get(phrase['sense_id'])
                    require(target == match, ('ambiguous phrase alias', spelling, lid, alias))
                    report['phrase_aliases'] += 1
        for form in entry['forms']['items']:
            sid = form.get('sense_id')
            others = form.get('alternatives', [])
            require(len({o['lemma_id'] for o in others}) == len(others)
                    and all(o['lemma_id'] != lid and
                            (o['form'] or o['lemma']).casefold() == form['form'].casefold()
                            for o in others), ('shared spelling', lid, form['form']))
            report['form_alternatives'] += len(others)
            if sid is not None:
                require(sid in ids and repo.readings.get((lid, form['form'])) == sid,
                        ('wrong inflection', lid, form['form'], sid))
                best = (await service.lookup(form['form']))['best_match']
                require(best is not None, ('missing inflection', lid, form['form'], sid))
                if best['lemma_id'] == lid:
                    require(best.get('reading', {}).get('sense_id') == sid,
                            ('inflection lookup', lid, sid))
                    report['direct_inflections'] += 1
                else:
                    alternatives = index.alternatives(best['lemma_id'], form['form'])
                    require(any(a['lemma_id'] == lid for a in alternatives),
                            ('missing alternative inflection', lid, form['form'], sid))
                    report['alternative_inflections'] += 1
                report['form_senses'] += 1
        report['citations'] += sum(r['source_type'] == 'reference' for r in entry['sources'])
        for s in entry['senses']['items']:
            report['articles'] += int(bool(s['article']))
            report['editorial'] += int(s['editorial_addition'])
            references[s['sense_id']] = (lid, s['examples'])
            report['examples'] += s['examples']['total']
            report['meanings'] += 1
        for group, param, count in [('corpus_examples','example','corpus'),('expressions','expression','expressions'),
                                    ('forms','form','shown_forms')]:
            p = entry[group]
            report[count] += p['total']
            while p['has_more']:
                p = (await service.entry(lid, **{param+'_offset':p['next_offset']}))[group]
                require(p['items'], (lid,group))
                if group == 'corpus_examples':
                    for e in p['items']:
                        check_example(e, (lid,e['lemma_example_id']))
        if len(entry['senses']['items']) > 10 or i % 100 == 0:
            leaf = await service.entry(lid, sense_offset=1, sense_limit=10)
            require(leaf['parts_of_speech'] == entry['parts_of_speech']
                    and leaf['readings'] == entry['readings']
                    and leaf['senses']['items'] == entry['senses']['items'][1:11], ('page',lid))
            report['pages_checked'] += 1
        if i and i % 2000 == 0:
            print('entries', i, flush=True)
    for old, current in aliases.items():
        linked = await service.entry(old)
        EntryResponse.model_validate(linked, strict=True)
        require(linked['requested_lemma_id'] == old and linked['lemma_id'] == current, ('redirect',old))
    for k in ('meanings','corpus','expressions','articles','readings','form_senses','phrases','phrase_glosses',
              'phrase_aliases','citations','supplemental'):
        require(report[k] == totals[k], (k,report[k],totals[k]))
    if not options.skip_links:
        for j, (sid, target) in enumerate(source_senses):
            ex = await service.sense_examples(sid)
            if target is None:
                require(ex is None, ('withheld',sid))
                report['withheld'] += 1
                continue
            require(target in references and ex and ex['sense_id'] == target, ('sense',sid,target))
            SenseExamplesResponse.model_validate(ex, strict=True)
            lid, group = references[target]
            require(ex['requested_sense_id'] == sid and ex['lemma_id'] == lid
                    and ex['examples']['items'][:3] == group['items']
                    and ex['examples']['total'] == group['total'], ('examples',sid))
            report['example_links'] += 1
            if j and j % 10000 == 0:
                print('links',j,flush=True)
    suggestions = await service.suggest('huis')
    SuggestResponse.model_validate(suggestions, strict=True)
    require(suggestions['suggestions'], 'suggest')
    require(await repo.fuzzy_lookup('euroa', 5), 'fuzzy')
    if not options.skip_vectors:
        n = await repo.embedding_count(model, index_id)
        require(n == totals['vectors'] and n > 0, ('vectors',n))
        require(await repo.embedding_count('different-model', index_id) == 0, 'model filter')
        async with db.acquire() as c:
            sample = await c.fetch("""
                select m.sense_id,m.lemma_id,m.zh,m.en,m.definition_nl,v.embedding::text vector
                from learner.meanings m join learner.vectors v using(text_hash)
                where m.edition=$1 and v.embedding_model=$2
                order by md5(m.sense_id::text) limit 12
            """,edition,model)
        for item in sample:
            embedding = json.loads(item['vector'])
            results = await repo.match_senses(embedding, 50, index_id)
            require(len(results)==50, ('hnsw',item['sense_id'],len(results)))
            hit = next((s for s in results if s.sense_id==item['sense_id']),None)
            require(hit and hit.vector_similarity > .999 and hit.definition_nl==item['definition_nl']
                    and hit.translation_zh==item['zh'] and hit.translation_en==item['en'], ('self',item['sense_id']))
            await repo.load_related_results([hit.lemma_id], [hit.sense_id])
        require(not await repo.match_senses(embedding, 5, 'absent-version'), 'index filter')
        report['vectors'] = n
        report['vector_probes'] = len(sample)
    print(json.dumps({'edition':edition, **report}, ensure_ascii=False), flush=True)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('edition')
    parser.add_argument('--candidate', action='store_true')
    parser.add_argument('--skip-vectors', action='store_true')
    parser.add_argument('--skip-links', action='store_true')
    parser.add_argument('--usage', action='store_true',
                        help='check Dutch spelling, inflections, known meanings and legacy entry links')
    options = parser.parse_args()
    db = Database(os.environ['DATABASE_URL'], min_size=1, max_size=2)
    await db.connect()
    try:
        await validate(db,options)
    finally:
        await db.close()


if __name__ == '__main__':
    asyncio.run(main())
