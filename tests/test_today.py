import datetime,json,subprocess,sys,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import eju_study_export as ex  # noqa: E402
import eju_today as today  # noqa: E402

EXAMPLE=ROOT/'assets/study-state.example.json'
D=datetime.date.fromisoformat


class TodayTest(unittest.TestCase):
    def setUp(self):
        self.state=ex.load_state(EXAMPLE)

    def test_overdue_retest_comes_first_and_only_one_action_is_given(self):
        b=today.brief(self.state,D('2099-05-10'),20)
        self.assertFalse(b['nothing_due']);self.assertEqual(b['due'][0]['overdue_days'],2)
        self.assertIn('条件概率',b['suggested_first_action']);self.assertIn('没见过的同类题',b['suggested_first_action'])
        text=today.render(b)
        self.assertEqual(text.count('今天先做这一件'),1);self.assertIn('不是记录',text);self.assertIn('距考试 41 天',text)

    def test_before_due_date_falls_back_to_unscheduled_open_item(self):
        b=today.brief(self.state,D('2099-05-07'))
        self.assertEqual(b['due'],[]);self.assertEqual(b['coming_up'][0]['retest_date'],'2099-05-08')
        self.assertIn('逆接与让步',b['suggested_first_action'])

    def test_quiet_when_nothing_is_open(self):
        for it in self.state['items']:
            it.pop('cause',None);it['events']=[{'date':'2099-05-01','result':'independent'}]
        b=today.brief(self.state,D('2099-05-10'))
        self.assertTrue(b['nothing_due']);self.assertIn('不用提醒',today.render(b))

    def test_sprint_and_passed_exam(self):
        self.assertTrue(today.brief(self.state,D('2099-06-01'))['sprint'])
        b=today.brief(self.state,D('2099-06-21'))
        self.assertTrue(b['exam_passed']);self.assertIn('提醒先停',today.render(b))

    def test_brief_never_carries_answers_or_changes_state(self):
        before=json.dumps(self.state,ensure_ascii=False,sort_keys=True)
        b=today.brief(self.state,D('2099-05-10'))
        self.assertEqual(json.dumps(self.state,ensure_ascii=False,sort_keys=True),before)
        self.assertNotIn('只数已知条件成立的情况',json.dumps(b,ensure_ascii=False))

    def test_cli(self):
        run=subprocess.run([sys.executable,str(ROOT/'scripts/eju_today.py'),str(EXAMPLE),'--date','2099-05-10','--json'],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(run.returncode,0,run.stderr);self.assertEqual(json.loads(run.stdout)['format'],'eju-daily-brief')
        bad=subprocess.run([sys.executable,str(ROOT/'scripts/eju_today.py'),str(EXAMPLE),'--date','明天'],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(bad.returncode,2)


if __name__=='__main__':unittest.main()
