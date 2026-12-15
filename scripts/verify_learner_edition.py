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

CHINESE = re.compile(r"[\u3400-\u9fff]")
DEBRIS = re.compile(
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
    require(entry['readings'] == [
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
        print('usage', report['usage_cases'], report['linked_forms'], report['alternative_links'], flush=True)
    references = {}
    for i, word in enumerate(words):
        lid = word.lemma_id
        result = await service.lookup(word.lemma)
        require((result['best_match'] or {}).get('lemma_id') == lid, ('lookup',lid))
        if not word.recommend:
            require(not any(item.lemma.lemma_id == lid for item in index.suggest(word.lemma)), ('unresolved',lid))
            report['unresolved'] += 1
        entry = await service.entry(lid, sense_limit=50, example_limit=20, form_limit=100)
        check_entry(entry, word, edition)
        report['supplemental'] += int(entry['supplemental'])
        report['readings'] += len(entry['readings'])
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
        for form in entry['forms']['items']:
            sid = form.get('sense_id')
            if sid is not None:
                require(sid in ids and repo.readings.get((lid, form['form'])) == sid,
                        ('wrong inflection', lid, form['form'], sid))
                best = (await service.lookup(form['form']))['best_match']
                if best and best['lemma_id'] == lid:
                    require(best['reading']['sense_id'] == sid, ('inflection lookup', lid, sid))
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
        require(linked['requested_lemma_id'] == old and linked['lemma_id'] == current, ('redirect',old))
    for k in ('meanings','corpus','expressions','articles','readings','form_senses','phrases','phrase_glosses',
              'citations','supplemental'):
        require(report[k] == totals[k], (k,report[k],totals[k]))
    if not options.skip_links:
        for j, (sid, target) in enumerate(source_senses):
            ex = await service.sense_examples(sid)
            if target is None:
                require(ex is None, ('withheld',sid))
                report['withheld'] += 1
                continue
            require(target in references and ex and ex['sense_id'] == target, ('sense',sid,target))
            lid, group = references[target]
            require(ex['requested_sense_id'] == sid and ex['lemma_id'] == lid
                    and ex['examples']['items'][:3] == group['items']
                    and ex['examples']['total'] == group['total'], ('examples',sid))
            report['example_links'] += 1
            if j and j % 10000 == 0:
                print('links',j,flush=True)
    require((await service.suggest('huis'))['suggestions'], 'suggest')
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
