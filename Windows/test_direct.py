"""Run with the project virtual environment. No network, no video export."""
import unittest
from direct import unsafe, correct, selection, pieces, stamp, subtitles, Path, tempfile

class Checks(unittest.TestCase):
    def test_sell(self):
        for t in ['原价三千多','一口价','今天才999','只要九十九','拍下有券','超高性价比','不过千','送你一条','三位数价格','300多块钱','925银的才399','买回去','拍下送妈妈','直播间特惠','折扣','比上一款便宜','到手一百二','工费另算','最后一单','99元','第二件半价','9.9包邮','领红包','满减','开个小六百','立省50']:
            self.assertTrue(unsafe(t),t)
    def test_size(self):
        for t in ['天然的海蓝宝','S925银镶嵌','18K金','5颗海蓝宝石','1.2克拉','上手很显白','天然的绿松石']:
            self.assertFalse(unsafe(t),t)
    def test_map(self):
        data=dict(recording='1234567890abcdef',items=[dict(id=2),dict(id=21)])
        self.assertEqual(selection(data,'CHI-1234567890abcdef 精剪 002、021、002'),data['items'])
        for t in ('','000','001、002','CHI-1234567890abcdee 精剪 002','2-21'):
            with self.assertRaises(ValueError):selection(data,t)
        self.assertEqual(stamp(44103),'12:15:03')
    def test_vocab(self):
        self.assertEqual(correct('母背银香 海兰宝 马背珍珠'),'母贝银镶 海蓝宝 马贝珍珠')
        self.assertEqual(correct('彩金镶嵌'),'彩金镶嵌')
        self.assertEqual(correct('彩晶镶嵌'),'彩晶镶嵌')
    def test_captions(self):
        text='大小的燕子贴合你的耳垂，优质的绿松石配上母贝的设计很轻盈'
        self.assertTrue(all(0<len(x)<=12 for x in pieces(text)))
        with tempfile.TemporaryDirectory() as folder:
            a=Path(folder)/'test.ass';s=a.with_suffix('.srt')
            subtitles([(0,7,text),(7,2,'')],s,a)
            self.assertIn('00:00:07,000',s.read_text(encoding='utf-8-sig'))
            self.assertIn(r'\fax-0.18',a.read_text(encoding='utf8'))
if __name__=='__main__':unittest.main()
