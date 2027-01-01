"""Build independent, editable local Jianying timelines from CHI cuts."""
import json
from pathlib import Path
import tempfile
import time
import uuid


def options(args):
    import argparse
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--format', choices=['draft', 'mp4', 'both'], default='mp4')
    parser.add_argument('--draft-dir', type=Path)
    parser.add_argument('--multi',action='store_true')
    parser.add_argument('--style',choices=['品牌白','新中式','电商亮黄','轻盈粉白','极简'])
    parser.add_argument('--points',action='store_true')
    parser.add_argument('--title', action='store_true')
    return parser.parse_known_args(args)


def export_draft(video, out, name, lines, fps, captions, opts, music=None, canvas=(1080,1920)):
    import pyJianYingDraft as jy
    root = opts.draft_dir or out/'剪映草稿'
    if opts.draft_dir and not root.is_dir():
        raise ValueError('请重新选择已有的剪映草稿目录')
    root.mkdir(parents=True, exist_ok=True)
    uid = str(uuid.uuid4()).upper()
    label = 'CHI-' + name.strip('. ')[:48] + '-' + uid[:8]
    target = root/label
    source = jy.VideoMaterial(str(video.resolve()))
    with tempfile.TemporaryDirectory(dir=root) as temp:
        script = jy.DraftFolder(temp).create_draft(label, *canvas, fps=round(fps))
        def track(kind, title):
            return script.append_track(jy.TrackSpec(kind, title))
        main = track(jy.TrackType.video, '原片与原声')
        clock = 0
        elapsed = 0.0
        for start, length, words in lines:
            pos = round(start*jy.SEC)
            elapsed += length
            end = round(elapsed*jy.SEC)
            if pos < 0 or end <= clock:
                raise ValueError('无效切点')
            script.add_segment(jy.VideoSegment(source, jy.Timerange(clock,end-clock),
                source_timerange=jy.Timerange(pos,end-clock), volume=1.0 if words else 0.0), main)
            clock = end
        if music and music.is_file():
            song = jy.AudioMaterial(str(music.resolve()))
            if song.duration < 100000:
                raise ValueError('配乐过短')
            bg = track(jy.TrackType.audio, '背景音乐')
            for pos in range(0,clock,song.duration):
                duration = min(song.duration,clock-pos)
                script.add_segment(jy.AudioSegment(song,jy.Timerange(pos,duration),
                    source_timerange=jy.Timerange(0,duration),volume=0.16),bg)
        from captions25 import STYLES, highlights
        selected=getattr(opts,'style',None)
        def text_layer(title, rows, y, size):
            color,bold,border='FFFFFF',True,40
            if selected and title=='口播字幕':
                color,size,bold,border,y,_=STYLES[selected]
            if title=='商品卖点':color='FFDF94'
            rgb=tuple(x/255 for x in bytes.fromhex(color))
            layer = track(jy.TrackType.text,title)
            for a,b,text in rows:
                script.add_segment(jy.TextSegment(text,jy.Timerange(a,b-a),
                    style=jy.TextStyle(size=size,color=rgb,bold=bold,align=1,auto_wrapping=True),
                    clip_settings=jy.ClipSettings(transform_y=y),border=jy.TextBorder(width=border)),layer)
        if captions:
            text_layer('口播字幕',[(round(a*jy.SEC),min(clock,round(b*jy.SEC)),t)
                                    for a,b,t in captions],-.62,7)
        if getattr(opts,'points',False):
            points=highlights(captions)
            if points:text_layer('商品卖点',[(round(a*jy.SEC),min(clock,round(b*jy.SEC)),s) for a,b,s in points],
                                 .39 if opts.title else .64,7.6)
        if opts.title:
            text_layer('商品标题',[(0,min(clock,3000000),name.partition('-')[2] or name)],.68,9)
        script.save()
        folder = Path(temp)/label
        info = folder/'draft_meta_info.json'
        meta = json.loads(info.read_text(encoding='utf-8-sig'))
        now = time.time_ns()//1000
        meta.update(draft_id=uid,draft_name=label,draft_fold_path=target.as_posix(),
                    draft_root_path=root.as_posix(),tm_duration=clock,
                    tm_draft_create=now,tm_draft_modified=now)
        info.write_text(json.dumps(meta,ensure_ascii=False),encoding='utf8')
        if target.exists():
            raise FileExistsError(target)
        folder.rename(target)
    return str(target)
