import json,subprocess,sys,tempfile,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from eju_core.errors import CoreError
from eju_core.evidence import evidence_map
from eju_core.store import Core

CHAT='''EJU 学习记录 · 2026-12-01 · r3（上一版 r2）· 完整交接
考试：2027-06-20 第1回｜科目：数学1｜模式：常规
本次：F0101 p12 → 独立○；把握：确定但错 0 题；用时：未测
下次第一步：做 F0101 p13
'''


class PortableRecordTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.vault=Path(self.temp.name)/'vault';Core.initialize(self.vault);self.core=Core(self.vault)
        self.resume=self.core.resume_learning();self.sid=self.resume['session_id']

    def item(self):
        return next(i for i in self.core.items.values() if i['kind']=='original' and (i.get('grading') or {}).get('mode') in ('number','choice'))

    def test_empty_vault_exports_a_complete_handoff_header(self):
        record=self.core.export_portable_record(self.sid)
        first=record['text'].splitlines()[0]
        self.assertRegex(first,r'^EJU 学习记录 · \d{4}-\d{2}-\d{2} · core-r0 · 完整交接$')
        self.assertEqual(record['counts']['attempts'],0)
        self.assertIn('下次第一步：未定',record['text'])
        self.assertEqual(self.core.resume_learning()['revision'],0)

    def test_export_lists_latest_attempt_and_exposure_without_inflating_marks(self):
        item=self.item();other=next(i for i in self.core.items.values() if i['kind']=='original' and i['id']!=item['id'] and i.get('groupId')!=item.get('groupId'))
        r=self.core.record_learning_event(self.sid,0,{'id':'x1','type':'exposure','itemId':other['id'],'level':'answer','source':'coach_report'})
        self.assertTrue(r['saved'],r)
        r=self.core.record_learning_event(self.sid,r['revision'],{'id':'a1','type':'attempt','itemId':item['id'],'itemVersion':item['version'],
            'result':'correct','hint':'H2','seenBefore':False,'guessed':False,'answer':str(item['grading']['value']),'reason':'按定义','grading':'automatic','seconds':None})
        self.assertTrue(r['saved'],r)
        record=self.core.export_portable_record(self.sid);text=record['text']
        self.assertEqual(record['counts']['attempts'],1);self.assertEqual(record['counts']['exposures'],1)
        line=next(l for l in text.splitlines() if item['id'] in l and '→' in l)
        self.assertIn('提示后△',line);self.assertIn('H2',line);self.assertIn('用时未测',line);self.assertNotIn('独立○',line)
        self.assertIn('见过答案',next(l for l in text.splitlines() if other['id'] in l))
        self.assertNotIn(item['answer'] if len(str(item['answer']))>3 else '\x00',text.replace(line,''))

    def test_import_keeps_text_as_reference_and_creates_no_evidence(self):
        receipt=self.core.import_portable_record(self.sid,0,'chat-1',CHAT)
        self.assertTrue(receipt['saved']);self.assertFalse(receipt['evidence_created'])
        events=self.core.export_json()['events']
        self.assertEqual([(e['type'],e['source']) for e in events],[('archive','portable_record')])
        self.assertEqual(events[0]['content'],CHAT)
        summary=evidence_map(events,self.core.catalog['items'],self.core.catalog['nodes'])
        self.assertFalse([v for v in summary.values() if v.get('evidence') or v.get('invalid')])
        again=self.core.import_portable_record(self.sid,receipt['revision'],'chat-2',CHAT+'\n')
        self.assertTrue(again['already_imported']);self.assertFalse(again['saved'])
        self.assertEqual(len(self.core.export_json()['events']),1)
        exported=self.core.export_portable_record(self.sid)
        self.assertEqual(exported['counts']['chat_records'],1);self.assertEqual(exported['counts']['attempts'],0)
        self.assertIn('带回的聊天记录：1 条',exported['text'])

    def test_import_rejects_text_that_is_not_a_record(self):
        for text in ('','随便一段话','x'*50001):
            with self.assertRaises(CoreError):self.core.import_portable_record(self.sid,0,'bad-1',text)
        self.assertEqual(self.core.export_json()['events'],[])

    def test_exported_record_can_be_brought_back(self):
        text=self.core.export_portable_record(self.sid)['text']
        self.assertTrue(self.core.import_portable_record(self.sid,0,'round-1',text)['saved'])

    def test_daily_brief_is_read_only_and_quiet_when_nothing_is_due(self):
        brief=self.core.daily_brief()
        self.assertTrue(brief['nothing_due']);self.assertIsNone(brief['suggested_first_action'])
        item=self.item()
        r=self.core.record_learning_event(self.sid,0,{'id':'a1','type':'attempt','itemId':item['id'],'itemVersion':item['version'],
            'result':'incorrect','hint':'H0','seenBefore':False,'guessed':False,'answer':'不对的答案','reason':'猜的','grading':'automatic','seconds':None})
        self.assertTrue(r['saved'],r)
        before=self.core.export_json()
        brief=self.core.daily_brief()
        self.assertFalse(brief['nothing_due']);self.assertEqual(brief['pending_reviews']['count'],1)
        self.assertIn(item['id'],brief['suggested_first_action'])
        self.assertNotIn(str(item['answer']),json.dumps(brief,ensure_ascii=False)) if len(str(item['answer']))>3 else None
        after=self.core.export_json();before.pop('exported_at');after.pop('exported_at')
        self.assertEqual(before,after)
        command=[sys.executable,'-m','eju_core.cli','--vault',str(self.vault),'brief']
        run=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',env={'PYTHONPATH':str(ROOT/'src'),'PATH':'','PYTHONIOENCODING':'utf-8'})
        self.assertEqual(run.returncode,0,run.stdout+run.stderr);self.assertEqual(json.loads(run.stdout)['format'],'eju-daily-brief')

    def test_cli_writes_a_new_file_and_refuses_to_overwrite(self):
        out=Path(self.temp.name)/'record.md'
        command=[sys.executable,'-m','eju_core.cli','--vault',str(self.vault),'export-record',str(out)]
        env={'PYTHONPATH':str(ROOT/'src'),'PATH':'','PYTHONIOENCODING':'utf-8'}
        first=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',env=env)
        self.assertEqual(first.returncode,0,first.stdout+first.stderr)
        self.assertFalse(json.loads(first.stdout)['is_backup'])
        self.assertTrue(out.read_text(encoding='utf-8').startswith('EJU 学习记录 · '))
        second=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',env=env)
        self.assertNotEqual(second.returncode,0)


if __name__=='__main__':unittest.main()
