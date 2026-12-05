import contextlib,io,json,subprocess,sys,tempfile,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import eju_estimate as est  # noqa: E402
import eju_fit  # noqa: E402

PACK='2026-2-ja-tokyo'
PACK_DIR=ROOT/'assets/estimator/packs'/PACK


class EstimatorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack,cls.params=est.load_pack(PACK)
        cls.ids=sorted(est.valid_ids(cls.params))

    def test_scores_match_the_original_scorer(self):
        gold=json.loads((ROOT/'tests/fixtures/estimator_golden.json').read_text(encoding='utf-8'))
        self.assertGreater(len(gold['cases']),50)
        for case in gold['cases']:
            got=est.score(self.params,case['states'])
            for part,expect in case['expect'].items():
                for key,value in expect.items():
                    self.assertEqual(got[part][key],value,(case['states'],part,key))

    def test_all_correct_is_the_ceiling_not_200(self):
        r=est.score(self.params,{})
        self.assertEqual((r['R']['mid'],r['L']['mid']),(199,175))
        self.assertLess(r['R']['hi'],200)

    def test_more_mistakes_never_raise_the_score(self):
        states={}
        prev=est.score(self.params,states)
        for item in self.ids:
            for mark in ('u','w'):
                states[item]=mark
                cur=est.score(self.params,states)
                for part in ('R','L','T'):
                    self.assertLessEqual(cur[part]['lo'],cur[part]['mid'])
                    self.assertLessEqual(cur[part]['mid'],cur[part]['hi'])
                    self.assertLessEqual(cur[part]['mid'],prev[part]['mid']+1e-9)
                prev=cur
        self.assertEqual(prev['L']['mid'],self.params['floor'])
        self.assertGreaterEqual(prev['R']['lo'],self.params['floor'])

    def test_count_mode_follows_the_typical_curve(self):
        r=est.score_counts(self.params,{'R':3,'L':5})
        self.assertEqual(r['R']['mid'],self.params['sections']['R']['typical_curve'][3])
        self.assertEqual(r['L']['mid'],self.params['sections']['L']['typical_curve'][5])
        self.assertLess(r['R']['lo'],r['R']['mid'])
        with self.assertRaises(est.EstimateError):est.score_counts(self.params,{'R':99})

    def test_bad_marks_are_rejected(self):
        for wrong,unsure in (('L-3',''),('R-1','R-1'),('X-1','')):
            with self.assertRaises(est.EstimateError):est.parse_marks(wrong,unsure,self.params)
        self.assertEqual(est.parse_marks('r-3， lr-4','L-20',self.params),{'R-3':'w','LR-4':'w','L-20':'u'})

    def test_cli_writes_a_handoff_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'eju-estimate.json'
            run=subprocess.run([sys.executable,str(ROOT/'scripts/eju_estimate.py'),'score',PACK,'--wrong','R-3,LR-4','--unsure','L-20','--writing','35','--handoff',str(out),'--json'],capture_output=True,text=True,encoding='utf-8')
            self.assertEqual(run.returncode,0,run.stderr)
            result=json.loads(run.stdout)
            self.assertIs(result['official'],False)
            self.assertTrue(result['warnings'])
            data=json.loads(out.read_text(encoding='utf-8'))
        self.assertEqual(data['schema_version'],1)
        self.assertEqual(data['session'],{'year':2026,'round':'第2回'})
        self.assertEqual([s['id'] for s in data['subjects']],['japanese_reading','japanese_listening','japanese_writing'])
        for s in data['subjects']:
            self.assertEqual(s['kind'],'estimate')
            self.assertLessEqual(s['low'],s['mid']);self.assertLessEqual(s['mid'],s['high'])
        bad=subprocess.run([sys.executable,str(ROOT/'scripts/eju_estimate.py'),'score',PACK,'--wrong','L-3'],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(bad.returncode,2)

    def test_pack_carries_no_answers_or_personal_rows(self):
        pack=json.loads((PACK_DIR/'pack.json').read_text(encoding='utf-8'))
        for section in pack['sections']:
            for item in section['items']:self.assertEqual(set(item),{'n','tier'})
        self.assertNotIn('own_backtest',self.params)
        header=(PACK_DIR/'samples.csv').read_text(encoding='utf-8').splitlines()[0]
        self.assertNotIn('note',header.split(','))
        self.assertFalse((PACK_DIR/'answer_key.json').exists())
        self.assertFalse((PACK_DIR/'raw').exists())
        pack_items=[(s['id'],i['n'],i['tier']) for s in pack['sections'] for i in s['items']]
        param_items=[(i['sec'],i['n'],i['tier']) for sc in ('R','L') for i in self.params['sections'][sc]['items']]
        self.assertEqual(pack_items,param_items)

    def test_refit_on_public_samples_stays_close_and_does_not_write(self):
        before=(PACK_DIR/'params.json').read_bytes()
        with contextlib.redirect_stdout(io.StringIO()):
            fitted=eju_fit.main([PACK,'--no-loo'])
        self.assertEqual((PACK_DIR/'params.json').read_bytes(),before)
        for sc in ('R','L'):
            self.assertAlmostEqual(fitted['sections'][sc]['u'],self.params['sections'][sc]['u'],delta=1.0)
            self.assertAlmostEqual(fitted['sections'][sc]['B'],self.params['sections'][sc]['B'],delta=1.0)
            curve=fitted['sections'][sc]['typical_curve']
            self.assertTrue(all(a>=b for a,b in zip(curve,curve[1:])))


if __name__=='__main__':unittest.main()
