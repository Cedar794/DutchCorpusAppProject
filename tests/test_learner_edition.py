import contextlib
import gzip
import io
import json
from pathlib import Path
import tempfile
import unittest

from lexicon_search.dictionary import DictionaryIndex
from lexicon_search.learner import example_items, part_of_speech
from lexicon_search.models import FormSummary, LemmaSummary
from scripts import build_learner_vectors as vectors
from scripts.compile_learner_edition import (
    choose_forms, compile_edition, definition, digest, embedding_text, read_gz, word_class,
)


class IndexTests(unittest.TestCase):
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
        for bad in ('存在iets','bestaan','所指[1]'):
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
