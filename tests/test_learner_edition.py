import contextlib
import gzip
import io
import json
from pathlib import Path
import tempfile
import unittest

from lexicon_search.dictionary import DictionaryIndex
from lexicon_search.learner import example_items, part_of_speech, parts_for_meanings
from lexicon_search.models import FormSummary, LemmaSummary
from scripts import build_learner_vectors as vectors
from scripts.compile_learner_edition import (
    choose_forms, compile_edition, definition, digest, embedding_text, read_gz, word_class,
)


class IndexTests(unittest.TestCase):
    def test_phrase_suggestions_share_a_lemma_but_not_their_spelling(self):
        from types import SimpleNamespace
        from lexicon_search.meaning_match import PhraseGloss
        from lexicon_search.service import SearchService
        word = LemmaSummary(41, 'om', 'om', 1, 300)
        phrases = {'om de': 4, 'om de dag': 4, 'om de tien minuten': 4, 'om te': 3}
        index = DictionaryIndex.from_rows([word], [
            FormSummary(None, p, p, word, False, 0, is_phrase=True) for p in phrases
        ])
        self.assertEqual(len(index.suggest('om')), 1)
        repo = SimpleNamespace(phrases={41: {
            p: PhraseGloss(p, sid, str(sid), None, None, None) for p, sid in phrases.items()
        }})
        service = SearchService(index, None, repo, log_queries=False, embedding_model='', index_version='')
        import asyncio
        result = asyncio.run(service.suggest('om de'))
        items = result['suggestions']
        self.assertEqual(items[0]['reading'], {'spelling':'om de','sense_id':4})
        self.assertEqual({x['reading']['spelling'] for x in items}, set(phrases) - {'om te'})
        self.assertTrue(all(x['match_type']=='phrase' and x['form'] is None for x in items))
        self.assertEqual(asyncio.run(service.lookup('OM DE DAG'))['best_match']['reading']['sense_id'], 4)

    def test_apostrophes_in_collocations_are_interchangeable(self):
        word = LemmaSummary(1, 'vieren', 'vieren', 1, 300)
        spellings = ('met z’n vieren', "met z'n vieren")
        for stored in spellings:
            index = DictionaryIndex.from_rows([word], [
                FormSummary(None, stored, stored, word, False, 0, is_phrase=True)
            ])
            for query in spellings:
                with self.subTest(stored=stored, query=query):
                    self.assertEqual(index.lookup(query)[0].form, stored)
                    self.assertEqual(index.suggest(query[:8])[0].form, stored)
                    self.assertEqual(index.suggest(query)[0].score, index.lookup(query)[0].score)

    def test_exact_spelling_and_unambiguous_alternatives(self):
        ed = LemmaSummary(1, 'Ed', 'ed', None, 100)
        abbreviation = LemmaSummary(2, 'ED', 'ed', None, 25)
        was = LemmaSummary(3, 'was', 'was', 2, 1)
        zijn = LemmaSummary(4, 'zijn', 'zijn', 1, 99_999_999)
        index = DictionaryIndex.from_rows([ed, abbreviation, was, zijn],
            [FormSummary(None, 'was', 'was', zijn, False, 5_000_000)])
        self.assertEqual(index.lookup('ED')[0].lemma, abbreviation)
        self.assertEqual(index.lookup('Ed')[0].lemma, ed)
        self.assertEqual(index.lookup('was')[0].lemma, was)
        self.assertEqual(index.suggest('was')[0].lemma, was)
        self.assertEqual([a['lemma_id'] for a in index.alternatives(3, 'was')], [4])

    def test_unknown_abbreviations_and_historical_ocr_not_suggested(self):
        held = LemmaSummary(1, 'a.', 'a.', None, 1000, False)
        canonical = LemmaSummary(2, 'Ierland', 'ierland', None, 200)
        index = DictionaryIndex.from_rows([held, canonical], [
            FormSummary(8, 'a.', 'a.', held, True, 500),
            FormSummary(None, 'Ierland', 'lerland', canonical, True, 200, False),
        ])
        for text, word in [('a.',held),('lerland',canonical)]:
            self.assertEqual(index.lookup(text)[0].lemma, word)
            self.assertEqual(index.suggest(text[:1]), [])
        self.assertEqual(index.suggest('ier')[0].lemma, canonical)
        self.assertFalse(index.lookup('á.'))
        self.assertFalse(index.lookup('lerlánd'))

    def test_case_distinct_plural_forms_keep_the_requested_spelling(self):
        word = LemmaSummary(10, 'Belg', 'belg', None, 0)
        index = DictionaryIndex.from_rows([word], [
            FormSummary(None, spelling, 'belgen', word, False, 0)
            for spelling in ['Belgen', 'belgen']
        ])
        for spelling in ['Belgen','belgen']:
            self.assertEqual(index.lookup(spelling)[0].form, spelling)
            self.assertEqual(index.suggest(spelling)[0].form, spelling)

    def test_article_is_global_only_if_every_noun_agrees(self):
        row = dict(pos='NOUN',pid=None,app_pos='noun',label_en='noun',label_zh='名词',
                   label_nl='zelfstandig naamwoord',gender=None,article='de',needs_review=True)
        adj = dict(row,pos='ADJ',article=None)
        for articles, expected in [
            (['de','de'],'de'), (['het','het'],'het'), (['de','het'],None),
            (['de',None,'de'], None), (['de / het','de / het'],'de / het')
        ]:
            rows = [dict(row,article=a) for a in articles]
            parts = parts_for_meanings([rows[0], adj, *rows[1:]])
            self.assertEqual(list(parts), ['NOUN','ADJ'])
            self.assertEqual(parts['NOUN']['article'], expected)
            self.assertIsNone(parts['ADJ']['article'])

    def test_public_labels_and_usage(self):
        row = dict(pos='PRON-ADV',pid=None,app_pos='pronoun',label_en='pronoun',label_zh='代词',
                   label_nl='PRON-ADV',gender=None,article=None,needs_review=True)
        self.assertEqual(part_of_speech(row,True)['label_zh'], '代副词')
        self.assertEqual(part_of_speech(dict(row,pos='ORDN'),True)['label_zh'], '序数词')
        self.assertEqual(definition('overgankelijk [1]  iets bewegen','VERB',None),('iets bewegen','及物动词。'))
        self.assertEqual(definition('(mannelijke naam) jongensnaam','PROPN',None), ('jongensnaam',None))
        self.assertEqual(definition('ditransitief iets overhandigen','VERB',None),
                         ('iets overhandigen','双宾语动词。'))
        self.assertEqual(definition('inergatief lopen','VERB','主动用法'),('lopen','主动用法。'))
        self.assertEqual(word_class('paul',[dict(pos='PROPN',zh='男子名')],[],None),('Paul','proper'))

    def test_prefer_canonical_form_attested_for_revised_pos(self):
        noun = dict(id=1, ft='canonical', form='men', freq=10, pos='NOUN')
        pronoun = dict(noun, id=2, freq=1, pos='PRONOM-INDEF')
        forms = list(choose_forms([noun, pronoun], 'men', {'PRON'}, 'word'))
        self.assertEqual(forms, [(2, 'men', True)])

    def test_unreliable_forms_are_never_public(self):
        raw = [
            dict(id=1,form='testen',ft='canonical',freq=10,pos='VERB'),
            dict(id=2,form='toetsen',ft='odwn_wordform',freq=10,pos='NOUN'),
            dict(id=3,form='testte',ft='cc100_observed',freq=200,pos='VERB'),
            dict(id=4,form='test',ft='subtlex_observed',freq=45,pos='VERB'),
        ]
        forms = list(choose_forms(raw,'testen',{'VERB'},'word',rejected={2},approved={4}))
        self.assertEqual(forms,[(1,'testen',True),(4,'test',True),(3,'testte',False)])

    def test_examples_keep_correct_translation_and_provenance(self):
        ex = example_items(dict(sense_id=2,examples=json.dumps([
            dict(id=19,nl='Ik loop.',zh='我在走路。',src=4,tid=5),
            dict(id=20,nl='Ik wandel.',zh='我在散步。',edited=True),
        ])))
        self.assertEqual(ex[0]['translations'][0]['translation_id'],5)
        self.assertTrue(ex[1]['edited'])
        self.assertIsNone(ex[1]['translations'][0]['translation_id'])
        self.assertEqual(ex[1]['translations'][0]['translation'],'我在散步。')


class CompilationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        batch = self.base/'A'
        batch.mkdir()
        self.out = batch/'001.out'
        self.rows = [dict(sid=sid,lid=lid,lemma=name,pos=pos,nl='aanwezig',
                     ex=[[sid+10,'Het is er.', '就在这儿', 45, 5]])
               for sid,lid,name,pos in [(1,1,'zijn','VERB'), (2,1,'zijn','VERB'),(3,1,'zijn','NOUN'),
                                        (4,2,'zijn.','VERB'),(5,3,'a.','ABBR')]]
        (batch/'001.json').write_text(json.dumps(self.rows))
        for filename, rows in [('live',self.rows),('extra',[])]:
            with gzip.open(self.base/f'{filename}.jsonl.gz','wt') as f:
                for row in rows:
                    print(json.dumps(row),file=f)
        self.out.write_text('1,2|存在|exist|bestaan\n3|!|来源不符\n4|存在|exist|bestaan\n5|全称不详|unknown|onbekend\n')
        (self.base/'aliases.tsv').write_text('2|1|1\n')
        (self.base/'additions.tsv').write_text(
            '1000000001|1|2|他的|his|van hem|Zijn boek is weg.|他的书不见了。|DET|\n')

    def compile(self):
        with contextlib.redirect_stdout(io.StringIO()):
            compile_edition(self.base,'release-1',False)

    def test_preserves_all_decisions_and_indexes_only_eligible_meanings(self):
        self.compile()
        out = self.base/'release-1'
        rows = list(read_gz(out/'inputs.jsonl.gz'))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][1],embedding_text('zijn','存在','exist','bestaan'))
        self.assertEqual(vectors.read_inputs(out/'inputs.jsonl.gz'),dict(rows))
        with gzip.open(out/'edition.sql.gz','rt') as f:
            sql = f.read()
        self.assertIn('release-1,2,1,A001,同义来源合并',sql)
        self.assertIn('release-1,3,,A001,来源不符',sql)
        self.assertIn('release-1,3,a.,unresolved',sql)
        self.assertIn('release-1,2,1,1',sql)
        self.assertTrue(sql.startswith('begin;') and sql.endswith('commit;\n'))

    def test_bad_edition_id_and_partial_data_rejected(self):
        with self.assertRaises(ValueError):
            compile_edition(self.base,'..',False)
        self.out.write_text('1|存在|exist|bestaan\n')
        with self.assertRaisesRegex(ValueError,'Incomplete'):
            self.compile()
        self.assertFalse((self.base/'release-1'/'edition.sql.gz').exists())

    def test_verified_supplement_uses_its_own_spelling_and_article(self):
        (self.base/'supplements.tsv').write_text(
            '1001000001|Belg|word|ANW|https://anw.ivdnt.org/article/Belg\n')
        with (self.base/'additions.tsv').open('a') as f:
            f.write('1000100141|1001000001|1|比利时挽马|Belgian draft horse|trekpaard|'
                    'Een belg trok de kar.|一匹比利时挽马拉着车。|NOUN|\n')
        (self.base/'readings.tsv').write_text('1000100141|belg\n')
        (self.base/'articles.tsv').write_text('1000100141|de\n')
        (self.base/'references.tsv').write_text(
            '1001000001|Taaladvies|https://taaladvies.net/dier-plant-en-fruitnamen-hoofdletters/|1000100141\n')
        self.compile()
        out = self.base/'release-1'
        with gzip.open(out/'edition.sql.gz','rt') as f:
            sql = f.read()
        self.assertIn('release-1,1001000001,Belg,word',sql)
        self.assertIn('release-1,1000100141,de',sql)
        self.assertIn('release-1,1000100141,belg',sql)
        self.assertIn('hoofdletters/,{1000100141}',sql)
        self.assertIn('belg\n比利时挽马\n',list(read_gz(out/'inputs.jsonl.gz'))[-1][1])

    def test_display_only_readings_and_editorial_base_forms_are_explicit(self):
        (self.base/'form-additions.tsv').write_text('1|zijne|带词尾的形式\n1|ben|现在时\n')
        (self.base/'readings.tsv').write_text('1000000001|zijne\n')
        display = self.base/'display-only.tsv'
        display.write_text('1000000001|zijne\n')
        base = self.base/'base-forms.tsv'
        base.write_text('1|ben\n')
        self.compile()
        with gzip.open(self.base/'release-1'/'edition.sql.gz','rt') as f:
            sql = f.read()
        self.assertIn('release-1,1000000001,zijne,False', sql)
        self.assertIn('release-1,1,ben,现在时,True', sql)
        self.assertIn('release-1,1,zijne,带词尾的形式,False', sql)
        base.write_text('1|ben\n1|ben\n')
        with self.assertRaisesRegex(ValueError, 'base form'):
            self.compile()
        base.write_text('2|ben\n')
        with self.assertRaisesRegex(ValueError, 'base form'):
            self.compile()
        base.unlink()
        for line in ('1|zijne', '1000000001|ben', '5|was'):
            display.write_text(line+'\n')
            with self.assertRaisesRegex(ValueError, 'Display-only'):
                self.compile()

    def test_inflection_links_require_a_visible_spelling_and_a_local_sense(self):
        (self.base/'form-additions.tsv').write_text('1|ben|现在时\n')
        links = self.base/'form-senses.tsv'
        links.write_text('1|ben|1\n')
        self.compile()
        with gzip.open(self.base/'release-1'/'edition.sql.gz','rt') as f:
            self.assertIn('release-1,1,ben,1', f.read())
        for line in ('1|ben|4', '1|ben|2', '1|ben|3', '1|was|1',
                     '1|ben|1\n1|ben|1000000001', '1|Ben|1'):
            links.write_text(line+'\n')
            with self.assertRaisesRegex(ValueError, 'inflection'):
                self.compile()

    def test_reject_non_noun_article_and_bad_citation_scope(self):
        (self.base/'articles.tsv').write_text('1|het\n')
        with self.assertRaisesRegex(ValueError,'non-noun'):
            self.compile()
        (self.base/'articles.tsv').unlink()
        for bad in ('1|Reference|https://example.com/entry|4\n',
                    '1|Reference|https://example.com/entry|1,1\n',
                    '1|Reference|javascript:void(0)\n'):
            (self.base/'references.tsv').write_text(bad)
            with self.assertRaisesRegex(ValueError,'citation scope|reference'):
                self.compile()

    def test_search_only_aliases_require_a_matching_published_collocation(self):
        (self.base / 'phrases.tsv').write_text('aanwezig zijn|1\n')
        (self.base / 'phrase-glosses.tsv').write_text('aanwezig zijn|在场|be present|er zijn\n')
        aliases = self.base / 'phrase-aliases.tsv'
        for bad in ('ontbreken|出席', 'aanwezig zijn|', 'aanwezig zijn|在场', 'aanwezig zijn|BE PRESENT',
                    'aanwezig zijn|er zijn', 'aanwezig zijn|出席；到场', 'aanwezig zijn|#aigc',
                    'aanwezig zijn|到场\naanwezig zijn|到场'):
            aliases.write_text(bad + '\n')
            with self.assertRaisesRegex(ValueError, 'collocation alias'):
                self.compile()
        aliases.write_text('aanwezig zijn|到场\n')
        self.compile()
        with gzip.open(self.base / 'release-1' / 'edition.sql.gz', 'rt') as f:
            sql = f.read()
        self.assertIn('copy learner.phrase_aliases from stdin with (format csv);\nrelease-1,aanwezig zijn,到场\n', sql)

    def test_collocation_links_are_unique_and_point_at_published_meanings(self):
        path = self.base/'phrases.tsv'
        path.write_text('aanwezig zijn|1\n')
        translations = self.base/'phrase-glosses.tsv'
        for bad in ('', 'aanwezig zijn||be present|', 'aanwezig zijn|在场|在场|',
                    'iets anders|其他事|something else|', 'aanwezig zijn|在场；|be present|'):
            translations.write_text(bad+'\n')
            with self.assertRaisesRegex(ValueError, 'collocation'):
                self.compile()
        translations.write_text('aanwezig zijn|在场|be present|er zijn\n')
        self.compile()
        with gzip.open(self.base/'release-1'/'edition.sql.gz', 'rt') as f:
            sql = f.read()
        self.assertIn('copy learner.phrases from stdin with (format csv);\nrelease-1,aanwezig zijn,1\n', sql)
        self.assertIn('release-1,aanwezig zijn,在场,be present,er zijn', sql)
        for bad in ('zijn|1', 'aanwezig zijn|2', 'aanwezig zijn|3', 'aanwezig zijn|4',
                    'aanwezig zijn|5', 'aanwezig  zijn|1', 'aanwezig zijn|1\nAanwezig zijn|1',
                    "met z’n vieren|1\nmet z'n vieren|1", '荷兰语 zijn|1'):
            path.write_text(bad+'\n')
            with self.subTest(row=bad), self.assertRaisesRegex(ValueError, 'collocation'):
                self.compile()

    def test_invalid_supplements_and_hidden_readings_are_rejected(self):
        (self.base/'readings.tsv').write_text('3|zijn\n')
        with self.assertRaisesRegex(ValueError,'reading'):
            self.compile()
        (self.base/'readings.tsv').unlink()
        for row in ('4|egel|word|Bron|https://example.org/egel',
                    '1000100000|egel|word||https://example.org/egel',
                    '1000100000|egel|word|Bron|https://example.org/egel'):
            (self.base/'supplements.tsv').write_text(row+'\n')
            with self.assertRaisesRegex(ValueError,'[Ss]upplemental|reference'):
                self.compile()

    def test_cross_lemma_merge_and_redirect_cycle_rejected(self):
        original = self.out.read_text()
        self.out.write_text(original.replace('1,2|','1,2,4|'))
        with self.assertRaisesRegex(ValueError,'Incorrect or duplicate'):
            self.compile()
        self.out.write_text(original)
        (self.base/'aliases.tsv').write_text('2|2|4\n')
        with self.assertRaisesRegex(ValueError,'Invalid redirect'):
            self.compile()

    def test_untranslated_repetitions_and_source_artifacts_rejected(self):
        original = self.out.read_text()
        for bad in ('存在iets','bestaan','所指[1]','表示词义这个动作或状态'):
            with self.subTest(bad):
                self.out.write_text(original.replace('存在',bad,1))
                with self.assertRaisesRegex(ValueError,'QA issues'):
                    self.compile()

    def test_embedding_checkpoint_validates_hash_and_model(self):
        with gzip.open(self.base/'bad.gz','wt') as f:
            print(json.dumps([digest('correct'),'wrong']),file=f)
        with self.assertRaisesRegex(ValueError,'digest'):
            vectors.read_inputs(self.base/'bad.gz')
        blob = vectors.VECTOR.pack(*([0.1]*1024))
        with contextlib.closing(vectors.open_checkpoint(self.base/'cache.sqlite3')) as db:
            db.execute('insert into cache values(?,?,?)',('different-model','a',blob))
            db.execute('insert into cache values(?,?,?)',(vectors.MODEL,'b',blob))
            self.assertEqual(vectors.pending_keys({'a':'unchanged','b':'updated'},db),['a'])
            with self.assertRaisesRegex(ValueError,'Bad cached'):
                vectors.unpack(vectors.VECTOR.pack(*([0.0]*1024)))

    def test_vector_job_refuses_excessive_budget(self):
        from types import SimpleNamespace
        from lexicon_search.api_budget import OnlineModelBudget
        path = self.base/'ledger.sqlite3'
        budget = OnlineModelBudget(str(path),total_cny='1',daily_cny='1')
        budget._reserve('text-embedding-v4',20,0)
        config = SimpleNamespace(api_budget_ledger=str(path),semantic_enabled=True,
             embedding_model=vectors.MODEL,embedding_dim=1024,use_demo_embeddings=False,
             api_budget_total_cny='1',api_budget_daily_cny='1')
        for ceiling in ('0','1.01','10'):
            with self.assertRaises(ValueError):
                vectors.shared_budget(config,ceiling)
        self.assertIsInstance(vectors.shared_budget(config,'0.79'),OnlineModelBudget)


class MeaningMatchTests(unittest.IsolatedAsyncioTestCase):
    def candidate(self, sid, zh, en, similarity):
        from lexicon_search.models import SemanticCandidate
        return SemanticCandidate(sid, 9, 'bank', 1, 'geldinstelling' if sid == 2 else 'wolkenbank',
                                 zh, en, similarity, 51000)

    async def test_finance_clouds_and_seating_choose_different_senses(self):
        from unittest.mock import AsyncMock
        from lexicon_search.semantic import SemanticSearchEngine
        from types import SimpleNamespace
        repo = SimpleNamespace(edition='nl-test', match_senses=AsyncMock(return_value=[
            self.candidate(1, '大片云层', 'bank of clouds', .3953),
            self.candidate(2, '银行', 'bank; financial institution', .3585),
            self.candidate(3, '沙发', 'sofa; couch', .36),
            self.candidate(4, '长椅；长凳', 'bench', .36),
        ]))
        embedder = SimpleNamespace(embed_text=AsyncMock(return_value=[.2] * 1024))
        engine = SemanticSearchEngine(embedder, repo, 'learner-v1')
        for q, sid in [('银行贷款的利率',2),('geldinstelling',2),('客厅的沙发',3),('长椅',4),
                       ('a wooden bench',4),('大片云层',1),('bank of clouds',1)]:
            with self.subTest(query=q):
                hit = (await engine.search(q,1))['results'][0]
                self.assertEqual(hit['matched_sense']['sense_id'], sid)
                self.assertAlmostEqual(sum(hit['matched_reason'].values()), hit['score'], places=5)
                self.assertEqual(hit['matched_sense']['semantic_score'],hit['matched_reason']['semantic_score'])
        self.assertEqual(embedder.embed_text.await_count, 7)
        self.assertEqual(repo.match_senses.await_count, 7)

    def test_no_partial_credit_for_negations_substrings_or_one_character(self):
        from lexicon_search.meaning_match import gloss_boost
        s = self.candidate(2, '银行；钱', 'bank; financial institution', .33)
        for query in ('不是银行','not a bank','bankruptcy','赚钱','钱币',''):
            self.assertEqual(gloss_boost(query, s), 0.0)
        self.assertGreater(gloss_boost('BANK', s), gloss_boost('a bank', s))
        self.assertGreater(gloss_boost('a bank', s), 0)

    async def test_descriptions_prioritize_specific_meanings_over_common_clue_words(self):
        from unittest.mock import AsyncMock
        from types import SimpleNamespace
        from lexicon_search.meaning_match import is_description, gloss_boost
        from lexicon_search.models import SemanticCandidate
        from lexicon_search.semantic import SemanticSearchEngine
        for query in ('过筛的工具', 'a small animal covered in spines', 'een dier met stekels'):
            self.assertTrue(is_description(query))
        for query in ('利息', 'a wooden bench', '客厅里的沙发'):
            self.assertFalse(is_description(query))
        hits = [
            SemanticCandidate(1, 1, 'dier', 1, 'levend wezen', '动物', 'animal', .49, 999999),
            SemanticCandidate(2, 2, 'egel', None, 'zoogdier met stekels', '刺猬', 'hedgehog', .54, 0),
        ]
        repo = SimpleNamespace(edition='nl-test', match_senses=AsyncMock(return_value=hits))
        embedder = SimpleNamespace(embed_text=AsyncMock(return_value=[.2]*1024))
        engine = SemanticSearchEngine(embedder, repo, 'learner-v1')
        for query in ('a small animal covered in spines', '遇到危险就缩成一团的小动物'):
            results = (await engine.search(query,2))['results']
            self.assertEqual(results[0]['lemma'], 'egel')
            self.assertAlmostEqual(results[1]['score'],sum(results[1]['matched_reason'].values()), places=5)
        self.assertEqual((await engine.search('动物',1))['results'][0]['lemma'], 'dier')
        loan = SemanticCandidate(3, 3, 'rente', None, 'geld dat je betaalt voor een lening',
                                 '利息', 'interest', .5, 0)
        self.assertGreater(gloss_boost('bedrag dat je betaalt voor geleend geld', loan), .05)
        self.assertEqual(gloss_boost('geen geld dat je betaalt voor een lening', loan), 0)
        self.assertEqual(gloss_boost('a person who does something', loan), 0)

    async def test_exact_phrase_beats_a_similar_but_incorrect_frequency(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from lexicon_search.meaning_match import PhraseGloss, build_phrase_index
        from lexicon_search.models import SemanticCandidate
        from lexicon_search.semantic import SemanticSearchEngine
        p = PhraseGloss('om de dag', 1, 'om-hash', '每隔一天（即每两天一次）', 'every other day',
                        'een dag wel en een dag niet')
        repo = SimpleNamespace(edition='nl-test', phrase_index=build_phrase_index([p]),
                               match_senses=AsyncMock(return_value=[
                                   SemanticCandidate(1, 41, 'om', 1, 'met tussenpozen',
                                                     '每隔……', 'at intervals of', .34, 51000),
                                   SemanticCandidate(2, 77, 'dagelijks', 1, 'elke dag',
                                                     '每天', 'every day', .63, 51000),
                               ]))
        engine = SemanticSearchEngine(SimpleNamespace(embed_text=AsyncMock(return_value=[.5]*1024)),
                                      repo, 'learner-v1')
        for q in ('每隔一天', 'Every other day', 'één dag wel en één dag niet', 'om de dag'):
            result = (await engine.search(q, 1))['results'][0]
            self.assertEqual(result['matched_phrase'], p.public())
            self.assertEqual(result['matched_sense']['translation_zh'], '每隔……')
            self.assertEqual(repo.match_senses.await_args.kwargs['gloss_hashes'], ('om-hash',))
            self.assertAlmostEqual(sum(result['matched_reason'].values()), result['score'], places=5)
        for q in ('每天', 'every day', 'not every other day', '不是每隔一天'):
            self.assertNotIn('matched_phrase', (await engine.search(q, 1))['results'][0])

    async def test_exact_equivalent_survives_rewrite_and_absent_approximate_result(self):
        from unittest.mock import AsyncMock
        from types import SimpleNamespace
        from lexicon_search.meaning_match import build_gloss_index
        from lexicon_search.models import SemanticCandidate
        from lexicon_search.query_rewrite import RewriteResult
        from lexicon_search.semantic import SemanticSearchEngine
        hits = [
            SemanticCandidate(70, 8, 'queen', None, 'Engels woord voor koningin',
                              '（英语）女王', 'queen', .73, 1900, 1),
            SemanticCandidate(71, 9, 'koningin', 1, 'vrouwelijke vorst',
                              '女王', 'queen; female monarch', .55, 10000, 1),
        ]
        rows = [dict(zh=h.translation_zh,en=h.translation_en,text_hash=str(h.sense_id)) for h in hits]
        index = build_gloss_index(rows + [rows[-1]])
        self.assertEqual(index['queen'],('70','71'))
        self.assertEqual(index['女王'],('70','71'))
        repo = SimpleNamespace(edition='test',gloss_index=index,match_senses=AsyncMock(return_value=hits))
        embedder = SimpleNamespace(embed_text=AsyncMock(return_value=[.2]*1024))
        rewriter = SimpleNamespace(model='test',rewrite=AsyncMock(return_value=RewriteResult('monarch','ok')))
        result = await SemanticSearchEngine(embedder,repo,'learner-v1',rewriter=rewriter).search('Queen!',1)
        self.assertEqual(repo.match_senses.await_args.kwargs['gloss_hashes'],('70','71'))
        self.assertEqual(result['results'][0]['lemma'],'koningin')
        self.assertEqual(result['results'][0]['matched_sense']['semantic_score'],.55)
        embedder.embed_text.assert_awaited_once_with('monarch')
