import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from batch25 import candidates,checked_cuts,video_list,fix
from captions25 import STYLES,normalize,make_caps,highlights,styled_files
from jianying import options

class Checks25(unittest.TestCase):
    def test_classifier_and_price(self):
        from direct import unsafe
        for text in ['每一块宝石的玉料','像我胸口的这一块呢','每一块的宝石']:
            self.assertFalse(unsafe(text))
        for text in ['一块钱','每一块宝石只要99元','这件三百块','胸口的这一块呢只卖八十块']:
            self.assertTrue(unsafe(text))
        chunks=[dict(a=0,b=9,marks=[[0,'选自己喜欢的颜色'],[3,'，'],[3.2,'只要99元'],[6,'，'],[6.5,'红玛瑙的材质']],raw='选自己喜欢的颜色，只要99元，红玛瑙的材质',second='选自己喜欢的颜色只要九十九元红玛瑙的材质')]
        rows=candidates(chunks)
        self.assertEqual([r['on'] for r in rows],[True,False,True])
    def test_wordlist(self):
        self.assertEqual(fix('双码头和无师牌'),'双马头和无事牌')
        self.assertEqual(normalize('1.2克拉。'),'1.2克拉')
    def test_prices_and_overlap(self):
        def clip(t,a,b):return dict(a=a,b=b,text=t,on=True)
        with self.assertRaises(ValueError):checked_cuts(dict(duration=50,rows=[clip('今天只要999',0,22)]))
        with self.assertRaises(ValueError):checked_cuts(dict(duration=50,rows=[clip('手镯',1,22),clip('红绳',21,24)]))
        self.assertEqual(len(checked_cuts(dict(duration=50,rows=[clip('手镯',0,12),clip('红绳',12,25)]))),1)
    def test_retake(self):
        def row(i,t):return dict(a=i*3,b=i*3+2,raw=t,marks=[[i*3,t]])
        result=candidates([row(0,'321'),row(1,'今天给大家介绍红玛瑙'),row(2,'今天给大家介绍红玛瑙'),row(3,'刚刚入镜了')])
        self.assertFalse(result[0]['on'])
        self.assertFalse(result[1]['on'])
        self.assertTrue(result[2]['on'])
        self.assertFalse(result[3]['on'])
    def test_styles(self):
        text='今天介绍的是天然红玛瑙搭配平安无事牌'
        marks=[(1+i*.21,t) for i,t in enumerate(text)]
        with tempfile.TemporaryDirectory() as tmp:
            for style in STYLES:
                caps,matched=make_caps([(1,5,text)],marks,style)
                self.assertEqual(matched,[len(text)]*2)
                self.assertAlmostEqual(caps[1][0],len(caps[0][2])*.21)
                self.assertTrue(any('天然红玛瑙' in t for a,b,t in caps))
                self.assertTrue(any('平安无事牌' in t for a,b,t in caps))
                self.assertTrue(highlights(caps))
                p=Path(tmp)
                styled_files(caps,style,highlights(caps),p/'test.srt',p/'test.ass')
                self.assertIn('红玛瑙',(p/'test.srt').read_text('utf-8-sig'))
                self.assertIn('Dialogue:',(p/'test.ass').read_text('utf8'))
    def test_nested(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);(folder/'sub').mkdir()
            (folder/'sub/one.MOV').touch();(folder/'two.mp4').touch()
            (folder/'本地切片').mkdir();(folder/'本地切片/video.mov').touch()
            self.assertEqual(len(video_list(folder)),2)
    def test_cached(self):
        from speech25 import transcribe
        with tempfile.TemporaryDirectory() as tmp:
            local=Path(tmp)/'source';local.mkdir()
            with patch('speech25.cache',return_value=local),patch('speech25.inspect_source',return_value={'duration':5}),patch('speech25.fingerprint',return_value='mock'),patch('speech25.sound',return_value=__import__('numpy').zeros(16000)) as sound:
                transcribe(Path('test.mov'))
                self.assertEqual(transcribe(Path('test.mov'))[1],1)
                self.assertEqual(sound.call_count,1)
