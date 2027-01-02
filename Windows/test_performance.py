"""Tests for local reuse, review modes, and bounded cleanup."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from batch25 import review_text
from engine import save
from speech25 import disposable_files, transcribe


class Performance(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.folder=self.root/('c'*16)
        self.folder.mkdir()
        para=self.root/'para'
        para.mkdir()
        (para/'model.int8.onnx').touch()
        def mock(name,**kwargs):
            obj=patch('speech25.'+name,**kwargs)
            self.addCleanup(obj.stop)
            return obj.start()
        mock('PARA',new=para)
        mock('fingerprint',return_value='b'*14)
        mock('inspect_source',return_value=dict(duration=4))
        self.cache=mock('cache',return_value=self.folder)
        self.sound=mock('sound',return_value=np.zeros(64000,dtype=np.int16))
        self.rows=[dict(a=0,b=2,raw='今天给大家展示',marks=[[0,'今天']]),
                   dict(a=2,b=4,raw='这个是红玛瑙',marks=[[2,'这个']])]
        self.primary=mock('primary_rows',side_effect=lambda *_:[r.copy() for r in self.rows])
        mock('secondary',return_value=object())
        self.check=mock('infer',return_value=('复核',[],[]))
        self.video=Path('素材.mov')

    def test_modes_share_partial_results(self):
        stats={}
        data,_,_=transcribe(self.video,'smart',stats)
        self.assertNotIn('second',data[0])
        self.assertEqual(stats['reviewed'],1)
        self.assertEqual(self.check.call_count,1)
        self.assertEqual(transcribe(self.video,'smart')[1],1)
        self.assertEqual(self.sound.call_count,1)
        data,_,_=transcribe(self.video,True,stats)
        self.assertEqual(stats['review_hits'],1)
        self.assertEqual(self.check.call_count,2)
        self.assertEqual(transcribe(self.video,True)[1],1)
        self.assertEqual(self.primary.call_count,1)
        self.assertNotIn('second',transcribe(self.video,False)[0][1])
        self.assertNotIn('second',transcribe(self.video,'smart')[0][0])

    def test_move_and_change(self):
        transcribe(self.video,True)
        for i in (1,2):
            directory=self.root/str(i)
            directory.mkdir()
            self.cache.return_value=directory
            if i==2:self.sound.return_value[123]=12
            self.assertEqual(transcribe(Path(f'{i}.mov'),True)[1],2-i)
        self.assertEqual(self.primary.call_count,2)

    def test_interruption(self):
        self.check.side_effect=[('完成',[],[]),OSError('中断')]
        with self.assertRaises(OSError):transcribe(self.video,True)
        self.check.side_effect=None
        data=transcribe(self.video,True)[0]
        self.assertEqual([r['second'] for r in data],['完成','复核'])
        self.assertEqual(self.check.call_count,3)

    def test_legacy(self):
        primary=self.folder/('asr25b-'+'b'*14+'-0.json')
        save(primary,self.rows)
        self.assertEqual(transcribe(self.video)[1],1)
        self.sound.assert_not_called()

    def test_cleanup_whitelist(self):
        transcribe(self.video,'smart')
        for directory in (self.root/'projects',self.folder):
            directory.mkdir(exist_ok=True)
            for name in ('已复核.json','request.json','media25.json','draft.json','notes.txt'):
                (directory/name).touch()
        targets=list(disposable_files(self.root.resolve()))
        self.assertEqual(len(targets),3)
        self.assertTrue(all(p.name.startswith(('asr25b-','pcm26-')) for p in targets))

    def test_brief(self):
        rows=[dict(on=False,text='现场指令'),dict(on=True,text='手镯',check=True)]
        text=review_text([dict(id=3,name='演示',source='私人路径',rows=rows)])
        self.assertEqual(text,'003 演示\n002? 手镯')


    def test_pause_does_not_erase_analysis(self):
        from engine import read
        from batch25 import analyze_batch
        save(self.root/'分析.json',[dict(name='已完成')])
        (self.root/'暂停分析.flag').touch()
        analyze_batch(dict(sources=[[1,'素材.mov']],dual=False,receipt='new'),self.root)
        self.assertEqual(read(self.root/'分析.json'),[dict(name='已完成')])
        self.assertTrue(read(self.root/'本次分析.json')['paused'])
        self.assertEqual(read(self.root/'本次分析.json')['sources'],[])

    def test_bad_cache_recovered(self):
        transcribe(self.video,True)
        checks=next(p for p in disposable_files(self.root.resolve()) if p.name.count('-')==3)
        checks.write_text('{',encoding='utf8')
        self.assertEqual(transcribe(self.video,True)[1],0)
        self.assertEqual(self.primary.call_count,1)
        self.assertEqual(self.check.call_count,4)
