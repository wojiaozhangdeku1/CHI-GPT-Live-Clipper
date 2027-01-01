"""Build a new desktop Jianying project from CHI's original JSON exports."""
import json
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path


def read_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f'请使用 CHI 导出的原始分条备份：{path.parent.name}') from exc


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf8')


def combine(folders, root, title):
    folders = list(dict.fromkeys(Path(p).resolve() for p in folders))
    if len(folders) < 2:
        raise ValueError('请选择至少两条不同的 CHI 分条草稿')
    if not root.is_dir():
        raise ValueError('草稿目录不存在')
    now = time.time_ns() // 1000
    main = str(uuid.uuid4()).upper()
    title = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_', title)[:40]
    label = f'CHI-{title}·多时间线-{main[:8]}'
    target = root.resolve()/label
    rows = []
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        project = Path(tmp)/label
        base = project/'Timelines'
        base.mkdir(parents=True)
        for i, folder in enumerate(folders):
            if (folder/'Timelines').exists():
                raise ValueError('请选择未在剪映中改写的 CHI 分条备份')
            content = read_json(folder/'draft_content.json')
            meta = read_json(folder/'draft_meta_info.json')
            if not content.get('tracks') or content.get('duration',0) <= 0:
                raise ValueError(f'空时间线：{folder.name}')
            for kind in ('videos','audios'):
                for item in content['materials'].get(kind, []):
                    if item.get('path') and not Path(item['path']).is_file():
                        raise ValueError('素材离线：'+item['path'])
            tid = str(uuid.uuid4()).upper() if i else main
            name = re.sub(r'-[A-Fa-f0-9]{8}$','',folder.name.removeprefix('CHI-'))
            if any(x['name']==name for x in rows):
                name += f' ({i+1})'
            rows.append(dict(id=tid,name=name,is_marked_delete=False,create_time=now+i,update_time=now+i))
            sub = base/tid
            sub.mkdir()
            content.update(id=tid,name=name)
            write_json(sub/'draft_content.json',content)
            cover = folder/'draft_cover.jpg'
            if cover.is_file():
                shutil.copyfile(cover,sub/cover.name)
            if not i:
                shutil.copyfile(sub/'draft_content.json',project/'draft_content.json')
                if cover.is_file():
                    shutil.copyfile(cover,project/cover.name)
                meta.update(draft_id=main,draft_name=label,draft_fold_path=target.as_posix(),
                            draft_root_path=target.parent.as_posix(),tm_duration=content['duration'],
                            tm_draft_create=now,tm_draft_modified=now,
                            draft_cover=cover.name if cover.is_file() else '')
                write_json(project/'draft_meta_info.json',meta)
        config=dict(color_space=0,hdr_vivid=False,mixed_track_mode_on=False,
                    render_index_track_mode_on=False,use_float_render=False)
        write_json(base/'project.json',dict(config=config,id=main,main_timeline_id=main,
                   create_time=now,update_time=now,version=0,timelines=rows))
        dock=dict(dockIndex=0,ratio=1,timelineIds=[x['id'] for x in rows],
                  timelineNames=[x['name'] for x in rows])
        write_json(project/'timeline_layout.json',dict(activeTimeline=main,dockItems=[dock],layoutOrientation=1))
        if target.exists():
            raise FileExistsError(target)
        project.rename(target)
    return target


def prepare(opts, out, count):
    if opts and opts.multi and opts.format!='mp4' and count>1:
        opts.project_root = opts.draft_dir or out/'剪映草稿'
        if opts.draft_dir and not opts.draft_dir.is_dir():
            raise ValueError('草稿目录不存在')
        opts.project_root.mkdir(parents=True,exist_ok=True)
        opts.draft_dir = out/'分条备份'
        opts.draft_dir.mkdir(exist_ok=True)


def finish(opts, out, video, drafts):
    if not getattr(opts,'project_root',None) or not drafts:
        return
    if len(drafts)==1:
        target = opts.project_root/Path(drafts[0]).name
        if target.exists():
            raise FileExistsError(target)
        shutil.copytree(drafts[0],target)
        meta = read_json(target/'draft_meta_info.json')
        meta.update(draft_fold_path=target.as_posix(),draft_root_path=target.parent.as_posix())
        write_json(target/'draft_meta_info.json',meta)
    else:
        target = combine(drafts,opts.project_root,video.parent.name or video.stem)
    (out/'剪映工程位置.txt').write_text(str(target),encoding='utf-8-sig')
    print('剪映工程已生成',target,flush=True)
