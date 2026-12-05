import json,subprocess,sys,tempfile,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import eju_study_export as ex  # noqa: E402

EXAMPLE=ROOT/'assets/study-state.example.json'


def item(*events,**extra):
    return dict({'id':'i','node':'n','events':[{'date':d,'result':r,**({'same_item_redo':True} if redo else {})} for d,r,redo in events]},**extra)


class StudyExportTest(unittest.TestCase):
    def setUp(self):
        self.state=ex.load_state(EXAMPLE)

    def test_seen_is_not_mastered(self):
        level=lambda *e:ex.LEVELS[ex.item_level(item(*e))]
        self.assertEqual(level(),'未测')
        self.assertEqual(level(('2099-01-01','seen_only',False)),'只看过')
        self.assertEqual(level(('2099-01-01','answer_seen',False)),'只看过')
        for weak in ('hinted','guessed','wrong'):
            self.assertEqual(level(('2099-01-01',weak,False)),'待回炉')
        self.assertEqual(level(('2099-01-01','independent',False)),'独立做对一次')
        self.assertEqual(level(('2099-01-01','independent',False),('2099-01-02','independent',False)),'独立做对一次')
        self.assertEqual(level(('2099-01-01','independent',False),('2099-01-03','independent',False)),'隔几天后仍独立做对')
        # 同一道原题重做不算隔天再测
        self.assertEqual(level(('2099-01-01','independent',False),('2099-01-09','independent',True)),'独立做对一次')
        self.assertEqual(level(('2099-01-01','wrong',False),('2099-01-09','independent',True)),'待回炉')
        # 之前的独立做对不抵消后来的错
        self.assertEqual(level(('2099-01-01','independent',False),('2099-01-05','independent',False),('2099-01-09','wrong',False)),'待回炉')
        self.assertEqual(level(('2099-01-01','independent',False),('2099-01-05','wrong',False),('2099-01-09','independent',False)),'独立做对一次')

    def test_map_takes_the_weakest_item_and_keeps_self_report_apart(self):
        text=ex.render_map(self.state)
        row=lambda node:next(l for l in text.splitlines() if f'|{node}|' in l)
        self.assertIn('|独立做对一次|2|',row('条件概率'))
        self.assertIn('待回炉',row('逆接与让步'));self.assertIn('已会（未检验）',row('逆接与让步'))
        self.assertIn('只看过',row('需求与供给'))
        self.assertIn('不能换算成分数',text)

    def test_mistakes_and_onepage_list_only_open_items(self):
        mistakes=ex.render_mistakes(self.state)
        self.assertIn('原创练习 条件概率 v1',mistakes);self.assertIn('原创练习 接续词 v1',mistakes)
        self.assertNotIn('条件概率 v2',mistakes);self.assertNotIn('需求曲线',mistakes)
        self.state['items'][0]['retest_status']='passed'
        self.assertNotIn('条件概率 v1',ex.render_mistakes(self.state))
        page=ex.render_onepage(self.state)
        self.assertIn('「ものの」后面才是作者要说的',page);self.assertNotIn('分母只数',page)
        self.assertLessEqual(len(page.splitlines()),30)

    def test_anki_file_is_tab_separated_with_headers(self):
        self.state['items'][0]['card']['back']='第一行\n第二行\t带制表符'
        lines=ex.render_anki(self.state).splitlines()
        self.assertEqual(lines[0],'#separator:tab');self.assertIn('#columns:Front\tBack\tSource\tTags',lines)
        cards=[l for l in lines if not l.startswith('#')]
        self.assertEqual(len(cards),1);self.assertEqual(len(cards[0].split('\t')),4)
        self.assertEqual(cards[0].split('\t')[1],'第一行 第二行 带制表符')
        for it in self.state['items']:it.pop('card',None)
        with self.assertRaises(ex.ExportError):ex.render_anki(self.state)

    def test_ics_is_valid_enough_and_deterministic(self):
        self.state['items'][0]['node']='条件概率,'+'很长的节点名'*12
        text=ex.render_ics(self.state)
        self.assertEqual(text,ex.render_ics(self.state))
        lines=text.split('\r\n')
        self.assertEqual(lines[0],'BEGIN:VCALENDAR');self.assertEqual(lines[-2],'END:VCALENDAR')
        self.assertEqual(text.count('BEGIN:VEVENT'),2);self.assertEqual(text.count('END:VEVENT'),2)
        self.assertTrue(all(len(l.encode('utf-8'))<=75 for l in lines))
        self.assertIn('DTSTART;VALUE=DATE:20990508',text);self.assertIn('DTEND;VALUE=DATE:20990509',text)
        unfolded=text.replace('\r\n ','')
        self.assertIn('条件概率\\,',unfolded);self.assertIn('很长的节点名'*12,unfolded)

    def test_core_export_maps_hints_guesses_and_exposure(self):
        events=[{'id':'a','type':'attempt','itemId':'Q1','nodes':['M.a','M.b'],'date':'2099-01-01','result':'correct','hint':'H2','guessed':False,'seenBefore':False},
                {'id':'b','type':'attempt','itemId':'Q2','nodes':['M.c'],'date':'2099-01-01','result':'correct','hint':'H0','guessed':True,'seenBefore':False},
                {'id':'c','type':'exposure','itemId':'Q3','date':'2099-01-01','level':'answer'},
                {'id':'d','type':'attempt','itemId':'Q4','nodes':['M.d'],'date':'2099-01-01','result':'correct','hint':'H0','guessed':False,'seenBefore':False},
                {'id':'e','type':'attempt','itemId':'Q5','nodes':['M.e'],'date':'2099-01-01','result':'correct','hint':'H0','guessed':False,'seenBefore':False},
                {'id':'f','type':'retract','targetId':'e','date':'2099-01-02'},
                {'id':'g','type':'archive','content':'EJU 学习记录','date':'2099-01-02'}]
        state=ex.validate(ex.from_core_export({'format':'eju-core-export','events':events}))
        got={it['id']:(it['node'],[e['result'] for e in it['events']]) for it in state['items']}
        self.assertEqual(got,{'Q1':('M.b',['hinted']),'Q2':('M.c',['guessed']),'Q3':('未标节点',['answer_seen']),'Q4':('M.d',['independent'])})

    def test_cli_refuses_to_overwrite_and_reports_bad_input(self):
        script=str(ROOT/'scripts/eju_study_export.py')
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'map.md'
            run=lambda *a:subprocess.run([sys.executable,script,*a],capture_output=True,text=True,encoding='utf-8')
            self.assertEqual(run('map',str(EXAMPLE),'-o',str(out)).returncode,0)
            self.assertTrue(out.read_text(encoding='utf-8').startswith('# 掌握地图'))
            self.assertEqual(run('map',str(EXAMPLE),'-o',str(out)).returncode,2)
            self.assertEqual(run('map',str(EXAMPLE),'-o',str(out),'--force').returncode,0)
            bad=Path(tmp)/'bad.json';bad.write_text(json.dumps({'items':[{'id':'x','node':'n','events':[{'date':'5月1日','result':'wrong'}]}]}),encoding='utf-8')
            r=run('map',str(bad));self.assertEqual(r.returncode,2);self.assertIn('YYYY-MM-DD',r.stderr)


if __name__=='__main__':unittest.main()
