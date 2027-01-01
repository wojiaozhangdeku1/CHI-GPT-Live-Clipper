import tempfile
import unittest
from pathlib import Path
from jianying import options
from timelines import combine,prepare,finish,read_json,write_json


class Multi(unittest.TestCase):
    def test_batch(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)
            opts=options(['--format','draft','--multi'])[0]
            prepare(opts,out,2)
            drafts=[]
            for i in (1,2):
                p=opts.draft_dir/f'CHI-{i:03d}-示例-12345678'
                p.mkdir()
                write_json(p/'draft_meta_info.json',{})
                write_json(p/'draft_content.json',dict(duration=i*1000000,tracks=[dict(type='video')],materials={}))
                drafts.append(p)
            finish(opts,out,out/'source.mov',drafts)
            project=Path((out/'剪映工程位置.txt').read_text(encoding='utf-8-sig'))
            base=project/'Timelines'
            index=read_json(base/'project.json')
            layout=read_json(project/'timeline_layout.json')
            ids=layout['dockItems'][0]['timelineIds']
            self.assertEqual(len(set(ids)),2)
            self.assertEqual(index['main_timeline_id'],ids[0])
            self.assertEqual(layout['dockItems'][0]['timelineNames'],['001-示例','002-示例'])
            for i,tid in enumerate(ids,1):
                doc=read_json(base/tid/'draft_content.json')
                self.assertEqual(doc['id'],tid)
                self.assertEqual(doc['duration'],i*1000000)
            self.assertNotIn('id',read_json(drafts[0]/'draft_content.json'))
            with self.assertRaises(ValueError):
                combine([drafts[0],drafts[0]],out,'重复')
            finish(opts,out,out/'source.mov',drafts[:1])
            self.assertTrue((opts.project_root/drafts[0].name/'draft_content.json').exists())
