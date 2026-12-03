import copy
import datetime as dt
from pathlib import Path
import tempfile
import unittest
import tk_new_songs as m

class ChartTests(unittest.TestCase):
    def item(self, provider='TJ', number='123'):
        return m.row(provider,number,'제목','가수','2026-12-01',m.TJ)

    def test_baseline_then_add_and_deduplicate_providers(self):
        state={}; day=dt.date(2026,12,4)
        self.assertEqual(m.update(state,{'TJ':[self.item()], 'KY':[self.item('KY')]},{},day,'t'),[])
        new=m.update(state,{'TJ':[self.item(),self.item(number='456')],
                            'KY':[self.item('KY'),self.item('KY','456')]},{},day,'u')
        self.assertEqual({r['id'] for r in new},{'TJ:456','KY:456'})
        self.assertEqual(len(state['pending']),1)
        self.assertFalse(m.update(state,{'TJ':[self.item(number='456')]},{},day,'v'))

    def test_failure_does_not_create_baseline_or_forget_ids(self):
        state={}; day=dt.date(2026,12,4)
        m.update(state,{}, {'TJ':'offline'},day,'t')
        self.assertFalse(m.update(state,{'TJ':[self.item()]},{},day,'u'))
        before=copy.deepcopy(state['sources']['TJ']['seen'])
        m.update(state,{}, {'TJ':'offline'},day,'v')
        self.assertEqual(state['sources']['TJ']['seen'],before)

    def test_three_calendar_days_expire_only_chart_keep_month_and_favorites_independent(self):
        state={}; day=dt.date(2026,12,3)
        m.update(state,{'TJ':[self.item()]},{},day,'t')
        for i in range(4,8):
            m.update(state,{'TJ':[self.item(number=str(i))]},{},dt.date(2026,12,i),'t')
        state['sourcesPublic']={}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);m.publish_files(root,state,dt.date(2026,12,7))
            chart=m.read(root/'new-songs/chart.json',{})
            self.assertEqual(chart['dates'],['2026-12-05','2026-12-06','2026-12-07'])
            self.assertEqual(len(chart['songs']),3)
            self.assertEqual(len(m.read(root/'new-songs/months/2026-12.json',{})['songs']),4)
            self.assertEqual(len(state['songs']),4)

    def test_tj_rejects_incomplete_response(self):
        with self.assertRaises(ValueError):
            m.parse_tj({'resultCode':'99','resultData':{'itemsTotalCount':1,'items':[]}},'202612')

    def test_rolling_tj_month_and_ky_end_page(self):
        x={'resultCode':'99','resultData':{'itemsTotalCount':1,'items':[dict(pro=1,indexTitle='곡',indexSong='가수',publishdate='2026-12-01')]}}
        self.assertEqual(len(m.parse_tj(x,'202611')),1)
        markup='<form id="search_chart_frm"><ul class="search_chart_list"><li class="search_chart_num">곡번호</li></ul></form>'
        self.assertEqual(m.parse_ky(markup,2),([],None))
        with self.assertRaises(ValueError):m.parse_ky(markup,1)

    def test_svg_escapes_source_text_and_paginates(self):
        r=dict(self.item(),addedDate='2026-12-04');r['title']='<script>bad</script>'
        svg=m.poster([r],'2026-12',1,1)
        self.assertNotIn('<script>',svg)
        self.assertIn('&lt;script&gt;',svg)

if __name__=='__main__':unittest.main()
