#!/usr/bin/env python3
"""Validate explicit editorial decisions and serialize a private learner edition.

No gloss or example is generated here. Editorial material and raw exports live
outside Git. A draft can be inspected for QA but cannot be installed.
"""
import argparse
import collections
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import unicodedata

HAN = re.compile(r"[\u3400-\u9fff]")
MARKER = re.compile(r"woordenboek vermeldt (?:ook )?(?:deze betekenis|dit gebruik)|historische benaming voor een hoeveelheid|"
                    r"#aigc|\[\d+\]|,,|(?:on)?overgankelijk|inergatief|ditransitief|"
                    r"\b(?:synset|wordnet)\b|this means to sense|or be in that state|"
                    r"或处于该状态|这个动作或状态|表示词义|\bgeen meervoud\b", re.I)
TAGS = dict(N='NOUN', WW='VERB', BW='ADV', VZ='ADP', VG='CONJ', TW='NUM',
            VNW='PRON', TSW='INTJ', SYMBOOL='SYM', SCONJ='CONJ')
KNOWN = set("ABBR ADJ ADP ADV ADVERB-NUM AUX CONJ DET INTJ LID NOUN NUM ORDN PART "
            "POST PREFIX PRON PRON-ADV PROPN SYM VERB".split())
GRAMMAR = {'overgankelijk': '及物动词', 'onovergankelijk': '不及物动词', 'ditransitief': '双宾语动词',
           'inergatief': '不及物动词', 'ergatief': '不及物动词', 'wederkerend': '反身用法',
           'wederkerig': '相互用法', 'onpersoonlijk': '无人称用法'}
REGISTER = {'figuurlijk': '比喻用法', 'informeel': '非正式用语', 'verouderd': '旧用法',
            'pejoratief': '含贬义', 'scheldwoord': '骂人用语', 'formeel': '正式用语',
            'spreektaal': '口语', 'vulgair': '粗俗用语', 'Belgisch-Nederlands': '比利时荷兰语',
            'Zuid-Nederlands': '南部地区用语', 'Noord-Nederlands': '北部地区用语'}
RE_GRAM = re.compile(r"^(" + "|".join(GRAMMAR) + r")\s*[:,;]?\s*", re.I)
RE_REGISTER = re.compile(r"^\((" + "|".join(REGISTER) + r")\)\s*[:,;]?\s*")
FORM_QUALITY = {"canonical": 4, "odwn": 3, "subtlex": 2, "cc100": 1}
EDITORIAL_ID = 1_000_000_000


def clean(s):
    return ' '.join(unicodedata.normalize("NFC", (s or '').replace('#aigc', '')).split())


def sentence(s, chinese=False):
    s = clean(s)
    if chinese:
        s = re.sub(r"(?<=[\u3400-\u9fff])\.$", "。", s)
        s = re.sub(r"\?$", "？", s)
        s = re.sub("!$", "！", s)
    if s and not re.search(r'[。！？.!?…][”’"»」）)]?$', s):
        s += '。' if chinese else '.'
    return s


def definition(s, pos, note):
    s = re.sub(r"\s*\[\d+(?:\s*[,–-]\s*\d+)*\]", "", clean(s))
    if pos == 'PROPN':
        s = re.sub(r"^\((?:mannelijke|vrouwelijke) naam\)\s+(?=\S)", "", s)
    s = re.sub(r"\bv\.e\.(?=\s)", "van een", s)
    s = re.sub(r"\bv\.d\.(?=\s)", "van de", s)
    s = re.sub(r"\bv\.h\.(?=\s)", "van het", s)
    s = re.sub(r"\bm\.n\.(?=\s)", "met name", s)
    s = re.sub(r"\bo\.a\.(?=\s)", "onder andere", s)
    s = re.sub(r"\biem\.(?=\s)", "iemand", s)
    labels = []
    while s:
        match = RE_GRAM.match(s) if pos in ('VERB', 'AUX') else None
        register = RE_REGISTER.match(s)
        if match:
            labels.append(GRAMMAR[match[1].lower()])
            s = s[match.end():]
        elif register:
            labels.append(REGISTER[register[1]])
            s = s[register.end():]
        else:
            break
    if not note and labels:
        note = '，'.join(dict.fromkeys(labels))
    return s, sentence(note, True) or None


def pos_tag(pos):
    if pos.startswith('PRONOM-'):
        return 'PRON'
    if pos.startswith(('NUM-', 'ORDN-')):
        return pos.split('-')[0]
    return TAGS.get(pos, pos)


def read_gz(path):
    with gzip.open(path, 'rt', encoding='utf8') as f:
        for line in f:
            yield json.loads(line)


def read_lines(path):
    if path.exists():
        for line in path.read_text(encoding='utf8').splitlines():
            if line.strip() and not line.startswith('# '):
                yield [x.strip() for x in line.split('|')]


def embedding_text(word, zh, en, nl):
    """Stable, compact trilingual input. The full definition is always served."""
    return '\n'.join([word, zh, en, ' '.join(nl.split()[:12])])


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def make_example(x, nl, zh):
    example_id, original, translation, tid, source = x
    return dict(id=example_id, nl=sentence(nl or original), zh=sentence(zh or translation, True),
                edited=bool(nl or zh), src=source, tid=None if zh else tid)


def word_class(lemma, senses, forms, manual):
    raw = lemma.replace('_', ' ')
    pos = {s['pos'] for s in senses}
    kind = 'word'
    if pos <= {'PROPN', 'ABBR', 'SYM'}:
        kind = 'proper' if 'PROPN' in pos else ('abbreviation' if 'ABBR' in pos else 'symbol')
    if all(re.search(r'尚未确认|无法确定|不明缩写|未知缩写|待考|未明确|原义未详|未确认|全称不详|暂不确定|含义不明|待核', s['zh'])
           for s in senses):
        kind = 'unresolved'
    caps = [f['form'] for f in forms if f['c'] and f['form'].casefold() == raw.casefold()
            and f['form'] != raw and not (f['pos'] == 'PROPN' and kind == 'word')]
    if caps and kind != 'word':
        raw = collections.Counter(caps).most_common(1)[0][0]
    if kind == 'proper' and raw == raw.lower():
        raw = raw[:1].upper() + raw[1:]
    if manual:
        spelling, override = manual
        raw = spelling or raw
        kind = override or kind
    return raw, kind


def choose_forms(forms, spelling, pos, kind, rejected=(), approved=()):
    seen = set()
    def rank(f):
        quality = FORM_QUALITY[f['ft'].split('_')[0]]
        # Among identical headword spellings prefer morphology from a
        # published POS. A canonical spelling alone does not prove its tag.
        unrelated = quality == 4 and pos_tag(f['pos'] or '') not in pos
        return -quality, unrelated, -f['freq'], f['id']

    for f in sorted(forms, key=rank):
        quality = FORM_QUALITY[f['ft'].split('_')[0]]
        written = clean(f['form']).replace('_', ' ')
        token = written.casefold()
        p = pos_tag(f['pos'] or '')
        if token in seen or f['id'] in rejected:
            continue
        same = token == spelling.casefold()
        if same:
            written = spelling
        elif f['id'] in approved:
            pass
        elif kind in ('unresolved', 'proper', 'symbol', 'abbreviation'):
            continue
        elif quality == 4:
            # A replaced canonical form (e.g. OCR damage) is searched as an alias only.
            continue
        elif quality <= 2:
            # Corpus-only evidence can aid recognition. Keep unverified spellings
            # out of the displayed paradigm, and require grammatical support.
            if p not in pos or p not in ('NOUN', 'VERB', 'ADJ', 'AUX', 'PRON', 'ADV'):
                continue
            if quality == 1 and (f['freq'] < 50 or re.search(r'[^a-zA-ZÀ-ÿ]', written)):
                continue
        seen.add(token)
        yield (f['id'], written, same or quality >= 3 or f['id'] in approved)


def problems_for(s, siblings):
    problems = []
    pos, nl, zh, en, note, examples = (s[k] for k in ('pos', 'nl', 'zh', 'en', 'note', 'examples'))
    if pos not in KNOWN:
        problems.append('POS')
    if not HAN.search(zh) or not en or HAN.search(en) or not nl or HAN.search(nl):
        problems.append('LANG')
    if re.search(r'[A-Za-z]{4}', zh):
        problems.append('REVIEW-ZH')
    if note and not HAN.search(note):
        problems.append('NOTE')
    if not examples or any(not HAN.search(e['zh']) or HAN.search(e['nl']) or not e['nl'] for e in examples):
        problems.append('EXAMPLE')
    if len(set(e['nl'] for e in examples)) != len(examples):
        problems.append('DUP-EX')
    if MARKER.search('|'.join([nl, zh, en, note or '', *(e['nl'] + e['zh'] for e in examples)])):
        problems.append('MARKER')
    if '~' in nl and s['lemma'] != '~':
        problems.append('TILDE')
    if any(other['zh'] == zh for other in siblings):
        problems.append('DUP-ZH')
    previous = {e['nl'].casefold() for other in siblings for e in other['examples']}
    if any(e['nl'].casefold() in previous for e in examples):
        problems.append('CROSS-SENSE-EX')
    return problems


def keyed(path, width):
    result = {}
    for key, *values in read_lines(path):
        if len(values) != width or int(key) in result:
            raise ValueError(f'Invalid or duplicate key {key} at {path}')
        result[int(key)] = values
    return result


def reviewed_relations(base, edition, rows, searchable):
    """Attach both ends to specific, visible meanings of the original words."""
    output = {}
    targets = {sid: lid for lid, sid in searchable}
    reciprocal = set()
    for fields in read_lines(base / 'relations.tsv'):
        source, rid, first, last, old, confidence, left, right, kind, reason = fields
        key = source, int(rid)
        first, last = int(first), int(last)
        if (source not in ('sense_relations', 'lemma_relations') or key in output
                or not 0 <= float(confidence) <= 1 or not HAN.search(reason)):
            raise ValueError(f'Invalid or duplicate relation review: {key}')
        if ((source == 'sense_relations' and old != 'same_synset') or
                (source == 'lemma_relations' and old not in
                 ('family_head', 'family_member', 'collocation', 'related'))):
            raise ValueError(f'Unexpected source type for relation: {key}')
        if not kind and not left and not right:
            left = right = kind = None
        else:
            left, right = int(left), int(right)
            expected = (first, last)
            if source == 'sense_relations':
                expected = tuple(rows.get(sid, {}).get('lid') for sid in expected)
                reciprocal.add((left, right, kind))
            if (kind not in (old, 'related') or None in expected or expected[0] == expected[1]
                    or expected != (targets.get(left), targets.get(right))):
                raise ValueError(f'Wrong word or hidden target in relation: {key}')
        output[key] = (edition, *key, first, last, old, confidence, left, right, kind, reason)
    for left, right, kind in reciprocal:
        if (right, left, kind) not in reciprocal:
            raise ValueError(f'Asymmetric sense relation: {left}, {right}')
    return list(output.values())


def compile_edition(base, edition, draft):
    if not re.fullmatch('[a-z0-9][a-z0-9.-]{0,63}', edition) or (edition == 'draft' and not draft):
        raise ValueError('Invalid edition ID')
    source = base / 'live.jsonl.gz'
    rows = {r['sid']: r for r in read_gz(source)}
    forms = collections.defaultdict(list)
    for f in read_gz(base / 'extra.jsonl.gz'):
        forms[f['lid']].append(f)
    spelling = keyed(base / 'spelling.tsv', 2)
    aliases = {lid: (int(other), int(sid)) for lid, (other, sid) in keyed(base / 'aliases.tsv', 2).items()}
    form_rules = keyed(base / 'form-rules.tsv', 2)
    form_labels = keyed(base / 'form-labels.tsv', 1)
    rejected = {key for key, (rule, _) in form_rules.items() if rule == 'reject'}
    approved = {key for key, (rule, _) in form_rules.items() if rule == 'show'}
    if rejected | approved != form_rules.keys() or form_rules.keys() - {f['id'] for fs in forms.values() for f in fs}:
        raise ValueError('Invalid form rule')
    corrections = {}
    for path in sorted(base.glob('corrections*.tsv')):
        for sid, *changes in read_lines(path):
            if int(sid) in corrections or len(changes)>7 or not any(changes):
                raise ValueError(f'Invalid or duplicate revision {sid} at {path}')
            corrections[int(sid)] = changes + [''] * (7-len(changes))
    additional = collections.defaultdict(list)
    for sid, eid, nl, zh in read_lines(base / 'examples.tsv'):
        additional[int(sid)].append(make_example([int(eid), '', '', None, None], nl, zh))
    groups = collections.defaultdict(list)
    words, meanings, decisions, selected, issues, texts = [], [], [], [], [], {}
    citations = {}
    def cite(lid, title, url, ids=()):
        if (not title or not re.fullmatch(r'https://[a-zA-Z0-9.-]+/[^\s]*', url)
                or (lid, url) in citations):
            raise ValueError(f'Invalid or duplicate reference {lid}')
        if len(set(ids)) != len(ids) or set(ids) - {m['sid'] for m in groups[lid]}:
            raise ValueError(f'Invalid citation scope {lid}')
        citations[lid, url] = (edition, lid, title, url, '{' + ','.join(map(str, ids)) + '}')

    new_words = keyed(base / 'supplements.tsv', 4)
    source_ids = {r['lid'] for r in rows.values()}
    for lid, (word, kind, title, url) in new_words.items():
        if (lid < EDITORIAL_ID or lid in source_ids or lid in aliases or lid in spelling
                or kind not in ('word', 'proper') or not word or word != clean(word)):
            raise ValueError(f'Invalid supplemental headword {lid}')
        groups[lid] = []
        cite(lid, title, url)
        spelling[lid] = [word, kind]
    seen = set()
    files = sorted(base.glob('[ABCD]/[0-9][0-9][0-9].out'))
    for path in files:
        batch = path.parent.name + path.stem
        expected = {r['sid'] for r in json.loads(path.with_suffix('.json').read_text())}
        handled = set()
        for n, fields in enumerate(read_lines(path), 1):
            ids, zh, en, nl, ex, tr, tag, note = fields + [''] * (8-len(fields))
            ids = [int(i) for i in ids.split(',')]
            sid = ids[0]
            r = rows[sid]
            lid = r['lid']
            if (len(ids) != len(set(ids)) or seen.intersection(ids) or not expected.issuperset(ids)
                    or any(rows[i]['lid'] != lid for i in ids)):
                raise ValueError(f'Incorrect or duplicate IDs in {batch}/{n}: {ids}')
            seen.update(ids)
            handled.update(ids)
            if zh == '!':
                if len(ids) != 1 or not HAN.search(en):
                    raise ValueError(f'Invalid exclusion {batch}/{n}')
                decisions.append((edition, sid, None, batch, en))
                continue
            if sid in corrections:
                zh, en, nl, ex, tr, tag, note = [
                    change or value for change, value in
                    zip(corrections[sid], [zh, en, nl, ex, tr, tag, note], strict=True)
                ]
            decisions.extend((edition, i, sid, batch, '同义来源合并' if i != sid else None) for i in ids)
            pos = pos_tag(tag or r['pos'])
            nl, note = definition(nl or r['nl'], pos, note)
            zh = clean(zh or r['zg']).rstrip('。')
            en = clean(en or r['eg'])
            examples = [make_example(r['ex'][0], ex, tr), *additional[sid]]
            item = dict(sid=sid, lemma=r['lemma'], pos=pos, zh=zh, en=en, nl=nl, note=note,
                        examples=examples, ids=ids, batch=batch)
            problems = problems_for(item, groups[lid])
            if ex and not tr and clean(ex) != clean(r['ex'][0][1]):
                problems.append('TRANSLATION')
            if problems:
                issues.append((batch, n, r['lemma'], sid, ','.join(problems), zh, en, nl))
            groups[lid].append(item)
        if handled != expected:
            raise ValueError(f'Incomplete {batch} {expected - handled}')
    if not draft and seen != rows.keys():
        raise ValueError(f'Missing {len(rows.keys()-seen)} source senses')
    for lid in {rows[s]['lid'] for s in seen} - groups.keys():
        issues.append(('ALL-HIDDEN', lid, next(r['lemma'] for r in rows.values() if r['lid'] == lid)))
    additions = keyed(base / 'additions.tsv', 9)
    for sid, (lid, position, zh, en, nl, ex, tr, tag, note) in additions.items():
        lid, position = int(lid), int(position)
        if sid < EDITORIAL_ID or sid in rows or lid not in groups or lid in aliases or sid in corrections:
            raise ValueError(f'Invalid original editorial entry {lid}/{sid}')
        if not 1 <= position <= len(groups[lid]) + 1:
            raise ValueError(f'Invalid editorial position {lid}/{sid}')
        pos = pos_tag(tag)
        nl, note = definition(nl, pos, note)
        lemma = new_words[lid][0] if lid in new_words else groups[lid][0]['lemma']
        item = dict(sid=sid, lemma=lemma, pos=pos, zh=clean(zh), en=clean(en), nl=nl,
                    note=note, examples=[make_example([sid, '', '', None, None], ex, tr), *additional[sid]],
                    ids=[], batch='editorial')
        problems = problems_for(item, groups[lid])
        if problems:
            issues.append(('editorial', lid, item['lemma'], sid, ','.join(problems), zh, en, nl))
        groups[lid].insert(position-1, item)
    if any(not groups[lid] for lid in new_words):
        raise ValueError('Supplemental headword without a meaning')
    for lid, title, url, *scope in read_lines(base / 'references.tsv'):
        if int(lid) not in groups or int(lid) in aliases:
            raise ValueError(f'Unknown reference target {lid}')
        if len(scope) > 1:
            raise ValueError(f'Invalid citation scope {lid}')
        cite(int(lid), title, url, [int(i) for i in scope[0].split(',')] if scope and scope[0] else [])
    articles = {sid: a for sid, (a,) in keyed(base / 'articles.tsv', 1).items()}
    nouns = {s['sid'] for lid, group in groups.items() if lid not in aliases
             for s in group if s['pos'] == 'NOUN'}
    if articles.keys() - nouns or set(articles.values()) - {'de','het','de / het'}:
        raise ValueError('Invalid article or non-noun target')
    readings = {sid: word for sid, (word,) in keyed(base / 'readings.tsv', 1).items()}
    active = {s['sid'] for lid, group in groups.items() if lid not in aliases for s in group}
    if readings.keys() - active or any(not w or len(w) > 128 or w != clean(w) or HAN.search(w)
                                      for w in readings.values()):
        raise ValueError('Invalid spelling or reading target')
    for lid, (other, sid) in aliases.items():
        if (lid not in groups or other in aliases or len(groups[lid]) != 1 or
                not any(s['sid'] == sid for s in groups.get(other, []))):
            raise ValueError(f'Invalid redirect {lid} -> {other}/{sid}')
    review = []
    headwords = {}
    supplements = [(edition, int(lid), clean(form), label)
                   for lid, form, label in read_lines(base / 'form-additions.tsv')]
    extra_forms = {(lid, form) for _, lid, form, _ in supplements}
    if len(extra_forms) != len(supplements) or any(
            lid not in groups or lid in aliases or not form or not HAN.search(label)
            for _, lid, form, label in supplements):
        raise ValueError('Invalid or duplicate added form')
    for lid, senses in sorted(groups.items()):
        word, kind = word_class(senses[0]['lemma'], senses, forms[lid], spelling.get(lid))
        words.append((edition, lid, word, kind))
        if lid not in aliases:
            if word in headwords:
                issues.append(('DUP-HEAD', lid, word, headwords[word]))
            headwords[word] = lid
            selected.extend((edition, lid, *f, form_labels.get(f[0], [None])[0]) for f in choose_forms(
                forms[lid], word, {s['pos'] for s in senses}, kind, rejected, approved)
                if (lid, f[1]) not in extra_forms)
        for i, s in enumerate(senses, 1):
            key = None
            reading = readings.get(s['sid'], word)
            if kind != 'unresolved' and lid not in aliases:
                text = embedding_text(reading, s['zh'], s['en'], s['nl'])
                key = digest(text)
                texts[key] = text
            meanings.append((edition, lid, s['sid'], i, s['pos'], s['nl'], s['zh'], s['en'], s['note'],
                             json.dumps(s['examples'], ensure_ascii=False, separators=(',', ':')), key))
            review.append(dict(lid=lid, word=word, kind=kind, redirect=aliases.get(lid),
                               reading=reading, article=articles.get(s['sid']), **s))
    exids = [e['id'] for s in review for e in s['examples']]
    if len(exids) != len(set(exids)):
        raise ValueError('Repeated example ID')
    if form_labels.keys() - {f[2] for f in selected if f[4]}:
        raise ValueError('Unknown or hidden form label')
    visible_forms = extra_forms | {(f[1], f[3]) for f in selected if f[4]}
    # A spelling can label a sense without selecting it. For example,
    # vervelende is also an ordinary inflection of the adjective vervelend.
    display_only = {sid: word for sid, (word,) in keyed(base / 'display-only.tsv', 1).items()}
    owners = {r['sid']: r['lid'] for r in review}
    if any(readings.get(sid) != word or (owners[sid], word) not in visible_forms
           for sid, word in display_only.items()):
        raise ValueError('Display-only reading must also be a visible form')
    preferred = [(int(lid), form) for lid, form in read_lines(base / 'base-forms.tsv')]
    base_forms = set(preferred)
    if len(base_forms) != len(preferred) or not base_forms <= extra_forms:
        raise ValueError('Invalid or duplicate editorial base form')
    named_readings = {(r['lid'], r['reading']) for r in review}
    searchable = {(r['lid'], r['sid']) for r in review if not r['redirect'] and r['kind'] != 'unresolved'}
    form_senses = {}
    for raw_lid, form, raw_sid in read_lines(base / 'form-senses.tsv'):
        lid, sid = int(raw_lid), int(raw_sid)
        key = lid, form
        if (key in form_senses or key in named_readings or key not in visible_forms
                or (lid, sid) not in searchable):
            raise ValueError(f'Invalid sense-specific inflection {lid}/{form}/{sid}')
        form_senses[key] = sid
    # Curated example and usage lookups are independent of word forms.
    # Never shadow an existing word, spelling or verb form with a collocation.
    phrases = {}
    reserved = {word.casefold().replace("’", "'") for _, word in visible_forms | named_readings}
    eligible = {sid for _, sid in searchable}
    for phrase, raw_sid in read_lines(base / 'phrases.tsv'):
        key, sid = phrase.casefold().replace("’", "'"), int(raw_sid)
        if (key in phrases or key in reserved or sid not in eligible or ' ' not in phrase
                or phrase != clean(phrase) or len(phrase) > 128 or HAN.search(phrase)
                or MARKER.search(phrase)):
            raise ValueError(f'Invalid collocation {phrase}/{sid}')
        phrases[key] = (edition, phrase, sid)
    phrase_glosses = {}
    for phrase, zh, en, nl in read_lines(base / 'phrase-glosses.tsv'):
        fields = (zh, en, nl)
        if (phrase in phrase_glosses or not HAN.search(zh) or not en or HAN.search(en + nl)
                or MARKER.search('|'.join(fields)) or any(s != clean(s) or len(s) > 512 for s in fields)
                or any(not p.strip() for s in fields if s for p in re.split('[;；]', s))):
            raise ValueError(f'Invalid collocation translation {phrase}')
        phrase_glosses[phrase] = (edition, phrase, zh, en, nl or None)
    if phrase_glosses.keys() != {phrase for _, phrase, _ in phrases.values()}:
        raise ValueError('Each collocation must have a matching translation')
    phrase_aliases = {}
    for phrase, alias in read_lines(base / 'phrase-aliases.tsv'):
        if (phrase not in phrase_glosses or not alias or alias != clean(alias) or len(alias) > 512
                or MARKER.search(alias) or re.search('[;；]', alias) or not any(c.isalpha() for c in alias)):
            raise ValueError(f'Invalid collocation alias for {phrase}')
        _, _, zh, en, nl = phrase_glosses[phrase]
        known = [phrase, *re.split('[;；]', zh), *re.split('[;；]', en), *re.split('[;；]', nl or '')]
        key = (phrase, alias.casefold())
        if key in phrase_aliases or key[1] in {x.strip().casefold() for x in known}:
            raise ValueError(f'Duplicate collocation alias for {phrase}')
        phrase_aliases[key] = (edition, phrase, alias)
    corpus = []
    for eid, (lid, zh) in keyed(base / 'corpus.tsv', 2).items():
        lid = int(lid)
        if lid not in groups or lid in aliases or not HAN.search(zh) or MARKER.search(zh):
            raise ValueError(f'Invalid corpus translation {eid}')
        corpus.append((edition, lid, eid, sentence(zh, True)))
    expressions = []
    for eid, (lid, phrase, zh, en, nl, ex, tr) in keyed(base / 'expressions.tsv', 7).items():
        lid = int(lid)
        if (lid not in groups or lid in aliases or not HAN.search(zh) or not HAN.search(tr) or
                not all([phrase, en, nl, ex]) or HAN.search(phrase + en + nl + ex) or
                MARKER.search('|'.join([phrase, zh, en, nl, ex, tr]))):
            raise ValueError(f'Invalid expression {eid}')
        expressions.append((edition, lid, eid, phrase, zh, en, nl, sentence(ex), sentence(tr, True)))
    relations = reviewed_relations(base, edition, rows, searchable)
    out = base / ('draft' if draft else edition)
    out.mkdir(exist_ok=True)
    (out / 'issues.tsv').write_text(''.join('|'.join(map(str, row)) + '\n' for row in issues))
    with (out/'review.jsonl').open('w') as fh:
        for row in review:
            print(json.dumps(row, ensure_ascii=False), file=fh)
    with (out/'forms.tsv').open('w') as fh:
        for _, lid, fid, written, visible, _ in selected:
            print(lid, fid, written, int(visible), sep='|', file=fh)
    print(dict(files=len(files), words=len(words), meanings=len(meanings), sources=len(decisions),
               new_words=len(new_words), articles=len(articles), citations=len(citations), readings=len(readings),
               redirects=len(aliases), additions=len(additions), form_senses=len(form_senses),
               withheld=sum(1 for d in decisions if d[2] is None), examples=sum(len(s['examples']) for s in review),
               forms=len(selected), added_forms=len(supplements), corpus=len(corpus),
               expressions=len(expressions), phrases=len(phrases), phrase_aliases=len(phrase_aliases),
               inputs=len(texts), issues=len(issues),
               relation_reviews=len(relations), retained=sum(bool(row[-2]) for row in relations)))
    if draft:
        return
    if issues:
        raise ValueError(f'Unresolved QA issues in {out}/issues.tsv')
    stray = (set(additional) | set(corrections)) - {m[2] for m in meanings}
    if stray:
        raise ValueError(f'Supplementary example or revision without target: {stray}')
    if len(spelling.keys()-groups.keys()):
        raise ValueError('Unknown spelling override')
    sha = hashlib.sha256(gzip.decompress(source.read_bytes())).hexdigest()
    with gzip.open(out / 'edition.sql.gz', 'wt', encoding='utf8') as f:
        print('begin;', file=f)
        for table, values in [
            ('editions(edition,source_sha256,embedding_model,index_version)',
             [(edition, sha, 'text-embedding-v4', 'learner-v1')]),
            ('words(edition,lemma_id,spelling,kind)', words), ('meanings', meanings),
            ('citations', citations.values()),
            ('articles', [(edition, sid, value) for sid, value in articles.items()]),
            ('readings(edition,sense_id,spelling,auto_select)',
             [(edition, sid, value, sid not in display_only) for sid, value in readings.items()]),
            ('decisions', decisions), ('forms', selected),
            ('form_additions(edition,lemma_id,spelling,label_zh,is_base)',
             [(*row, (row[1], row[2]) in base_forms) for row in supplements]),
            ('form_senses', [(edition, lid, form, sid) for (lid, form), sid in form_senses.items()]),
            ('phrases', phrases.values()),
            ('phrase_glosses', phrase_glosses.values()),
            ('phrase_aliases', phrase_aliases.values()),
            ('relation_reviews', relations),
            ('corpus', corpus), ('expressions', expressions),
            ('redirects', [(edition, lid, other, sid) for lid, (other, sid) in aliases.items()])
        ]:
            print(f"copy learner.{table} from stdin with (format csv);", file=f)
            csv.writer(f, lineterminator='\n').writerows(values)
            print(r'\.', file=f)
        # The activation checks join all these tables. Old pg_stats from a
        # small pilot can otherwise cause a quadratic nested loop on first load.
        for name in ('words', 'meanings', 'decisions', 'forms', 'form_additions',
                     'corpus', 'expressions', 'redirects', 'citations', 'articles', 'readings',
                     'form_senses', 'phrases', 'phrase_glosses', 'phrase_aliases', 'relation_reviews'):
            print(f'analyze learner.{name};', file=f)
        print(f"select learner.check_relations('{edition}');", file=f)
        print('commit;', file=f)
    with gzip.open(out / 'inputs.jsonl.gz', 'wt', encoding='utf8') as f:
        for key, text in texts.items():
            print(json.dumps([key, text], ensure_ascii=False), file=f)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('base', type=Path)
    parser.add_argument('--draft', action='store_true')
    parser.add_argument('--edition', default='draft')
    options = parser.parse_args()
    if not options.draft and options.edition == 'draft':
        parser.error('Choose a release name with --edition')
    compile_edition(options.base, options.edition, options.draft)
