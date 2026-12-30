import gzip,hashlib,json,tempfile,unittest
from pathlib import Path
from tk_ky_reservation_audit import build,alias,same_identity,CODES
class AuditTest(unittest.TestCase):
    def test_alias(self):
        self.assertTrue(alias('Artist','Artist(아티스트)'))
        self.assertTrue(alias('거꾸로 강을 거슬러 오르는...','거꾸로 강을 거슬러 오르는 저 힘찬 연어들처럼'))
        self.assertFalse(alias('Song','Song (Live)'))
        self.assertFalse(alias('Song','Song (멜로디제거)'))
        self.assertFalse(alias('AB...','ABCD'))
        self.assertFalse(same_identity(('Title','Artist','abc'),{'title':'Other','artist':'Other'}))
    def test_audit(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'ky-web').mkdir();(root/'new-songs').mkdir()
            def write(p,x):(root/p).write_text(json.dumps(x),encoding='utf-8')
            base=[[str(i),'Song'+str(i),'Artist','abcdefghijk'] for i in range(1,100)]
            base.append(['100','Song100','Artist',''])
            raw=gzip.compress(json.dumps(base).encode());(root/'ky-web/catalog-00.json.gz').write_bytes(raw)
            write('ky-web/manifest.json',dict(songs=100,candidates=99,files=[dict(path='catalog-00.json.gz',count=100,sha256=hashlib.sha256(raw).hexdigest())]))
            songs=[dict(provider='KY',number=str(i),title='Song'+str(i),artist='Artist',rank=i) for i in range(1,101)]
            extra=dict(provider='KY',number='101',title='New',artist='Artist')
            write('new-songs/ky-latest.json',dict(provider='KY',schema=1,lastSuccess='today',metadata=[extra],latest=[extra]))
            write('new-songs/ky-world.json',dict(provider='KY',schema=1,metadata=[extra],additionalNumberCount=1))
            for code in CODES:write('new-songs/ky-top100-'+code+'.json',dict(provider='KY',genreCode=code,date='today',songs=songs))
            audit=build(root);self.assertEqual((audit['searchable'],audit['withCandidate'],audit['withoutCandidate'],audit['reviewCount'],audit['priorityCount']),(101,99,2,2,2))
            self.assertEqual(audit['latest']['missing'],1);self.assertFalse(audit['playbackVerified'])
            songs[0]['artist']='Other';write('new-songs/ky-top100-all.json',dict(provider='KY',genreCode='all',date='today',songs=songs))
            audit=build(root);self.assertEqual(audit['reviewCount'],3);self.assertEqual(audit['charts']['all']['missing'],2)
            (root/'ky-web/catalog-00.json.gz').write_bytes(raw+b'bad')
            with self.assertRaises(ValueError):build(root)
if __name__=='__main__':unittest.main()
