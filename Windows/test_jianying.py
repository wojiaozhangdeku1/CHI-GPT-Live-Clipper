import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from direct import render
from jianying import options, export_draft


@unittest.skipUnless(shutil.which('ffmpeg'), '需要 FFmpeg')
class Timeline(unittest.TestCase):
    def test_editable(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            v = out/'原片.mp4'
            song = out/'音乐.mp3'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=s=180x320:r=30:d=25',
                '-f','lavfi','-i','sine=duration=25','-c:v','libx264','-c:a','aac',str(v),
                '-map','1:a','-t','7',str(song)],check=True)
            opts,_ = options(['--format','draft','--title'])
            plan = dict(id=3,name='海蓝宝',cuts=[(1,11,'海蓝宝'),(12,14,''),(15,24,'上手显白')])
            render(v,plan,out,30,opts)
            first = Path(plan['draft'])
            render(v,plan,out,30,opts)
            self.assertNotEqual(str(first),plan['draft'])
            self.assertFalse((out/'精剪成片').exists())
            data = json.loads((first/'draft_content.json').read_text('utf8'))
            self.assertEqual(data['duration'],21000000)
            tracks = {t['name']:t['segments'] for t in data['tracks']}
            video = tracks['原片与原声']
            self.assertEqual([s['source_timerange']['start'] for s in video],[1000000,12000000,15000000])
            self.assertEqual([s['volume'] for s in video],[1,0,1])
            self.assertEqual([s['target_timerange']['start'] for s in tracks['口播字幕']],[0,12000000])
            self.assertEqual(tracks['商品标题'][0]['target_timerange']['duration'],3000000)
            p = export_draft(v,out,'003-音乐',[(0,20,'声')],30,[],opts,song)
            data = json.loads((Path(p)/'draft_content.json').read_text('utf8'))
            bg = next(t for t in data['tracks'] if t['type']=='audio')
            self.assertEqual(sum(s['target_timerange']['duration'] for s in bg['segments']),20000000)
