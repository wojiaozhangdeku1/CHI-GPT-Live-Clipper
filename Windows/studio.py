from jobs import *
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QPushButton,QLabel,QHBoxLayout,QVBoxLayout,QFileDialog,QListWidget,QListWidgetItem,QSplitter,QLineEdit,QSlider,QMessageBox,QProgressBar,QCheckBox,QAbstractItemView,QComboBox)
from PySide6.QtCore import Qt,QUrl,QProcess,QTimer
from PySide6.QtGui import QDesktopServices,QPixmap,QImage,QIcon
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput,QVideoSink

from datetime import datetime
def stamp(x):
    a=int(x);return f'{a//3600:02}:{a//60%60:02}:{a%60:02}'
def btn(name,fn,primary=False):
    b=QPushButton(name);b.clicked.connect(fn)
    if primary:b.setObjectName('primary')
    return b
def line(layout,*widgets):
    row=QHBoxLayout()
    for w in widgets:
        if w is None:row.addStretch()
        else:row.addWidget(w)
    layout.addLayout(row)
def pane():
    box=QWidget();box.setObjectName('pane');return box,QVBoxLayout(box)
def checked(x):return x.checkState()==Qt.Checked
def item(text,on):
    x=QListWidgetItem(text)
    x.setCheckState(Qt.Checked if on else Qt.Unchecked)
    return x
class Studio(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('CHI 直播切片 2.5.1')
        self.resize(1210,790);self.setMinimumSize(970,615)
        self.setAcceptDrops(True)
        w=QWidget();self.setCentralWidget(w);v=QVBoxLayout(w)
        v.setContentsMargins(18,15,18,15);v.setSpacing(11)
        h=QLabel('CHI 直播切片 2.5.1');h.setObjectName('title')
        self.status=QLabel('拖入拍摄文件夹或单条录像')
        self.open=btn('导入录像',self.pick)
        self.scan=btn('传统粗剪',self.start)
        self.auto=QCheckBox('粗剪后自动导出')
        self.folder_btn=btn('文件夹口播',self.folder_mode,True)
        line(v,h,self.status,None,self.folder_btn,self.open,self.auto,self.scan)
        self.catalog_btn=btn('① 截图选品',self.make_page,True)
        self.codes=QLineEdit()
        self.codes.setPlaceholderText('粘贴选品页复制的编号，或输入 002、003')
        self.finish_btn=btn('② 按编号精剪',self.finish_selected,True)
        self.codes.returnPressed.connect(self.finish_selected)
        self.fix_btn=btn('单条补剪',self.fix_one)
        line(v,self.catalog_btn,self.codes,self.finish_btn,self.fix_btn)
        self.formats=QComboBox()
        for label,key in [('仅剪映草稿','draft'),('草稿 + MP4','both'),('仅 MP4','mp4')]:
            self.formats.addItem(label,key)
        self.multi=QCheckBox('多时间线')
        self.multi.setChecked(True)
        self.multi.setToolTip('同批多条合并为一个剪映工程。取消勾选则每条单独建草稿。')
        self.merge_btn=btn('合并已有草稿',self.merge_drafts)
        self.with_title=QCheckBox('加 3 秒商品标题')
        self.draft_dir=QLineEdit()
        base=Path(os.environ.get('LOCALAPPDATA',''))/'JianyingPro/User Data/Projects/com.lveditor.draft'
        self.prefs=APP/'cache'/'draft-settings.json'
        initial=str(base) if base.is_dir() else ''
        try:
            initial=read(self.prefs).get('directory',initial)
        except (OSError,ValueError,AttributeError):pass
        self.draft_dir.setText(initial)
        self.draft_dir.setToolTip('请与剪映设置中的草稿保存目录保持一致。原录像和配乐请保留在原位置。')
        self.draft_dir.setPlaceholderText('留空则保存到本次输出文件夹下的「剪映草稿」')
        self.draft_dir.setClearButtonEnabled(True)
        self.choose_dir=btn('选择草稿目录',self.choose_draft)
        self.formats.currentIndexChanged.connect(lambda *_:self.lock(self.busy))
        line(v,QLabel('导出格式'),self.formats,self.multi,self.with_title,self.draft_dir,self.choose_dir,self.merge_btn)
        from captions25 import STYLES
        self.substyle=QComboBox();self.substyle.addItems([*STYLES,'原版'])
        self.points=QCheckBox('顶部卖点')
        self.points.setToolTip('默认关闭。勾选后在画面上方额外显示商品关键词，不影响底部口播字幕。')
        self.substyle.currentTextChanged.connect(lambda s:self.points.setEnabled(s!='原版' and not self.busy))
        line(v,QLabel('单条字幕'),self.substyle,self.points,QLabel('精剪可选样式，原声粗剪仅在草稿中加字幕。'),None)
        self.bar=QProgressBar();self.bar.setMaximumHeight(4);self.bar.setTextVisible(False)
        v.addWidget(self.bar)
        split=QSplitter();v.addWidget(split,1)
        left,l=pane();split.addWidget(left)
        self.count=QLabel('01    商品候选')
        line(l,self.count,None,btn('全选',lambda:self.all(True)),btn('清空勾选',lambda:self.all(False)))
        self.list=QListWidget();self.list.setWordWrap(True)
        self.list.setAlternatingRowColors(True)
        l.addWidget(self.list)
        self.list.currentRowChanged.connect(self.showclip)
        self.list.itemChanged.connect(self.selection)
        self.stats=QLabel('仅导出 18 秒以上、60 秒以内的单条')
        l.addWidget(self.stats)
        middle,m=pane();split.addWidget(middle)
        self.clock=QLabel('00:00:00')
        line(m,QLabel('02    原片预览'),None,self.clock)
        self.screen=QLabel('拖入录像后，选择商品预览');self.screen.setAlignment(Qt.AlignCenter)
        self.screen.setStyleSheet("background:#18262c;color:#b4ccc9;border-radius:8px")
        from PySide6.QtWidgets import QSizePolicy
        self.screen.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored);m.addWidget(self.screen,1)
        self.player=QMediaPlayer(self);self.sound=QAudioOutput(self)
        self.player.setAudioOutput(self.sound);self.sink=QVideoSink(self);self.player.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self.draw)
        self.pending=False;self.player.mediaStatusChanged.connect(self.loaded)
        self.player.errorOccurred.connect(lambda *_:self.status.setText('预览异常，请检查本机解码器'))
        self.slider=QSlider(Qt.Horizontal);m.addWidget(self.slider)
        self.player.durationChanged.connect(lambda ms:self.slider.setMaximum(ms))
        self.player.positionChanged.connect(self.position)
        self.slider.sliderMoved.connect(self.seek)
        line(m,btn('播放 / 暂停',self.toggle),btn('预览选句',self.preview))
        line(m,btn('此处加 2 秒静音镜头',self.silent))
        right,r=pane();split.addWidget(right)
        self.length=QLabel('0.0 秒')
        line(r,QLabel('03    口播与切点'),None,self.length)
        self.title=QLineEdit();self.title.setPlaceholderText('选中候选后，可修改商品名');r.addWidget(self.title)
        self.title.textEdited.connect(self.rename)
        self.words=QListWidget();self.words.setWordWrap(True)
        r.addWidget(self.words)
        self.words.itemClicked.connect(self.listen)
        self.words.itemChanged.connect(self.change)
        self.tip=QLabel('点击原句试听，勾选保留。红色为疑似价格，禁止导出。')
        self.tip.setWordWrap(True);r.addWidget(self.tip)
        line(r,btn('保存选句',self.persist),btn('移除静音镜头',self.unsilent))
        split.setSizes([286,382,436])
        self.folder=APP/'本地切片'
        self.latest=None
        self.logline=QLabel('草稿引用原录像，请勿移动素材。请确认草稿目录与剪映设置一致，导出后重新打开剪映查看。')
        v.addWidget(self.logline)
        self.dest=QPushButton('输出到  '+self.folder.name);self.dest.clicked.connect(self.folderpick)
        self.export=btn('导出原声粗剪',self.render,True)
        self.review=btn('生成复核资料',self.pack)
        line(v,self.dest,btn('打开结果',self.browse),btn('用 OKut 编辑',self.edit),None,self.review,btn('载入复核',self.import_review),self.export)
        self.task=QProcess(self);self.task.setProcessChannelMode(QProcess.MergedChannels)
        self.task.readyReadStandardOutput.connect(self.output)
        self.task.finished.connect(self.done)
        self.task.errorOccurred.connect(self.failed)
        self.v=None;self.idx=-1;self.data=[];self.rows=[];self.queue=[];self.stopat=0;self.busy=False
        self.lock(False)
    def draw(self,frame):
        if frame.isValid() and self.screen.isVisible():
            img=frame.toImage()
            if not img.isNull():self.screen.setPixmap(QPixmap.fromImage(img.scaled(self.screen.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation)))
    def loaded(self,status):
        if status==QMediaPlayer.LoadedMedia and self.pending:
            self.pending=False
            QTimer.singleShot(80, self.initial_frame)
    def initial_frame(self):
        if self.idx>=0 and not self.player.isPlaying():self.showclip(self.idx)
    def msg(self,s):QMessageBox.information(self,'CHI 直播切片',str(s))
    def folder_mode(self,checked=False,path=None):
        from folder_ui import FolderWindow
        path=path or QFileDialog.getExistingDirectory(self,'选择拍摄文件夹（包含子文件夹）')
        if path:FolderWindow(self,Path(path)).exec()
    def pick(self):
        f,_=QFileDialog.getOpenFileName(self,'导入直播录像','','直播录像 (*.mp4 *.mov *.mkv *.flv *.ts *.m4v *.avi)')
        if f:self.load(Path(f))
    def dragEnterEvent(self,e):
        if not self.busy and e.mimeData().hasUrls():e.acceptProposedAction()
    def dropEvent(self,e):
        if self.busy:return
        path=Path(e.mimeData().urls()[0].toLocalFile())
        if path.is_dir():self.folder_mode(path=path)
        else:self.load(path)
    def load(self,v):
        if not v.is_file() or v.suffix.lower() not in '.mp4 .mov .mkv .flv .ts .m4v .avi'.split():return self.msg('请选择本地录像文件')
        if self.data:self.persist()
        self.screen.clear()
        self.player.stop();self.queue=[];self.stopat=0;self.sound.setMuted(False)
        self.codes.clear();self.v=v.resolve();self.p=cache(self.v);self.latest=None
        self.status.setText(v.name[:28]);self.status.setToolTip(str(v))
        self.pending=True
        self.player.setSource(QUrl.fromLocalFile(str(self.v)))
        self.data=[];self.rows=[];self.idx=-1;self.list.clear();self.words.clear();self.title.clear()
        self.count.setText('01    商品候选');self.lock(False)
        self.logline.setText('点击截图选品。已有选品页时直接粘贴编号即可。')
        if (self.p/'candidates.json').exists():self.restore()
    def merge_drafts(self):
        from timelines import combine
        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        folder=QFileDialog.getExistingDirectory(self,'选择含多条 CHI 原始草稿的文件夹',str(self.folder))
        if not folder:return
        sources=sorted(p for p in Path(folder).glob('CHI-*') if (p/'draft_content.json').is_file() and not (p/'Timelines').exists())
        if len(sources)<2:return self.msg('请选含至少两条 CHI 原始草稿的目录，例如「分条备份」。')
        dialog=QDialog(self);dialog.setWindowTitle('选择要合并的时间线')
        layout=QVBoxLayout(dialog)
        title=QLineEdit(Path(folder).parent.name)
        layout.addWidget(QLabel('工程名称'));layout.addWidget(title)
        picks=QListWidget()
        for p in sources:picks.addItem(item(p.name,True))
        layout.addWidget(picks)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons);dialog.resize(540,360)
        if not dialog.exec():return
        root=Path(self.draft_dir.text().strip() or folder)
        try:
            project=combine([p for i,p in enumerate(sources) if checked(picks.item(i))],root,title.text().strip() or '合并')
        except Exception as exc:return self.msg(str(exc))
        self.msg('已新建多时间线工程，原草稿保留。\n'+str(project))
    def choose_draft(self):
        folder=QFileDialog.getExistingDirectory(self,'选择剪映设置中显示的草稿保存目录',self.draft_dir.text())
        if folder:self.draft_dir.setText(folder)
    def lock(self,b):
        self.formats.setEnabled(not b)
        self.substyle.setEnabled(not b)
        self.points.setEnabled(not b and self.substyle.currentText()!='原版')
        for control in [self.multi,self.merge_btn,self.with_title,self.draft_dir,self.choose_dir]:
            control.setEnabled(not b and self.formats.currentData()!='mp4')
        self.busy=b
        for w in [self.folder_btn,self.open,self.auto,self.dest,self.list,self.title,self.words]:w.setEnabled(not b)
        self.scan.setEnabled(not b and self.v is not None)
        self.scan.setText('重新粗剪' if self.data else '传统粗剪')
        for control in [self.codes,self.catalog_btn,self.finish_btn,self.fix_btn]:
            control.setEnabled(not b and self.v is not None)
        for w in [self.export,self.review]:w.setEnabled(not b and bool(self.data))
        self.bar.setRange(0,0 if b else 100);self.bar.setValue(0 if b else 100)
    def make_page(self):
        if self.busy or not self.v:return
        self.latest=self.folder/(self.v.stem[:42]+'_'+self.p.name[:8])
        self.run('page',self.latest)
    def fix_one(self):
        if self.busy or not self.v:return
        path,_=QFileDialog.getOpenFileName(self,'选择已复核的单条选句',str(self.latest or self.folder),'复核选句 (*.json)')
        if not path:return
        self.latest=self.folder/(self.v.stem[:42]+'_'+self.p.name[:8])/('补剪_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        self.run('review',self.latest,path)
    def finish_selected(self):
        if self.busy or not self.v:return
        from catalog import selection
        idx=self.p/'catalog.json'
        if not idx.exists():return self.msg('请先生成这条录像的截图选品页。')
        try:selection(read(idx),self.codes.text())
        except ValueError as ex:return self.msg(str(ex))
        self.latest=self.folder/(self.v.stem[:42]+'_'+self.p.name[:8])/('精剪_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        self.run('finish',self.latest,self.codes.text().strip())
    def run(self,mode,*args):
        if mode in ('finish','review','export'):
            args+=('--format',self.formats.currentData())
            if self.substyle.currentText()!='原版':
                args+=('--style',self.substyle.currentText())
                if self.points.isChecked():args+=('--points',)
            if self.formats.currentData()!='mp4':
                folder=self.draft_dir.text().strip()
                if folder and not Path(folder).is_dir():return self.msg('草稿目录不存在，请重新选择或清空。')
                self.prefs.parent.mkdir(exist_ok=True)
                save(self.prefs,dict(directory=folder))
                if folder:args+=('--draft-dir',folder)
                if self.multi.isChecked():args+=('--multi',)
                if self.with_title.isChecked():args+=('--title',)
        self.halt();self.mode=mode;self.logtext='';self.lock(True)
        self.logline.setText('本地分析中…' if mode=='scan' else '正在准备导出…')
        script='direct.py' if mode in ('page','finish','review') else 'jobs.py'
        if mode=='page':self.logline.setText('正在本地提取特写，只生成选品页…')
        if mode=='finish':self.logline.setText('正在本地识别选中商品并制作字幕和音乐…')
        self.task.start(str(Path(sys.executable).with_name('python.exe')),['-X','utf8','-u',str(APP/'Windows'/script),mode,str(self.v),*map(str,args)])
    def start(self):
        if self.data:self.persist()
        self.run('scan')
    def failed(self,err):
        if err==QProcess.FailedToStart:
            self.lock(False);self.msg(self.task.errorString())
    def output(self):
        self.logtext+=bytes(self.task.readAllStandardOutput()).decode('utf8','replace')
        if self.logtext.strip():self.logline.setText(self.logtext.strip().splitlines()[-1][:100])
    def done(self,code,*_):
        self.output();self.lock(False)
        if code:return self.msg('任务失败，请检查文件和磁盘空间。\n'+self.logtext[-750:])
        if self.mode in ('page','finish','review'):
            target=self.latest/'截图选品.html' if self.mode=='page' else self.latest
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
            return
        if self.mode=='scan':
            self.restore()
            if self.auto.isChecked() and self.data:self.render()
        else:self.logline.setText('已完成   ·   '+str(self.latest))
    def restore(self):
        self.rows=read(self.p/'words.json')
        custom=self.p/'user-picks.json'
        self.data=read(custom if custom.exists() else self.p/'candidates.json')
        self.idx=-1;self.list.clear()
        for i,c in enumerate(self.data):
            c['id']=i+1
            x=item('',c.get('on',True));self.list.addItem(x);self.label(i)
        self.count.setText(f'01    候选  {len(self.data)}')
        self.lock(False)
        if self.data:self.list.setCurrentRow(0)
        self.selection()
        self.logline.setText('已加载本地分析。请抽查价格漏识别、同款和切点。' if self.data else '未找到足够长的商品讲解，请检查录像或查看本地识别结果。')
    def selection(self,*_):
        for k in range(self.list.count()):self.data[k]['on']=checked(self.list.item(k))
        self.stats.setText(f"已选 {sum(c.get('on',True) for c in self.data)} 条   ·   18 秒 < 时长 ≤ 60 秒")
    def all(self,on):
        for i in range(self.list.count()):self.list.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)
    def label(self,i):
        c=self.data[i];sec=sum(b-a for a,b,t in c['cuts'])
        self.list.item(i).setText(f"{i+1:02d}   {c['name']}   ·   {sec:.1f} 秒\n{stamp(c['span'][0])}"+('   佩戴候选' if c.get('wear') else ''))
        if self.idx==i:
            self.length.setText(f'{sec:.1f} 秒')
            self.length.setStyleSheet('color:#157862' if 18<sec<60 else 'color:#bd4431')
    def showclip(self,i):
        self.halt();self.idx=i
        if i<0:return
        c=self.data[i];self.title.setText(c['name']);self.label(i)
        self.words.blockSignals(True);self.words.clear()
        lo,hi=c['span']
        rows=[r for r in self.rows if lo-8<=r[0]<hi+24 and r[2]]
        rows.extend(r for r in c['cuts'] if r not in rows)
        first=None
        for r in sorted(rows):
            a,b,t=r
            x=item(f'{stamp(a)}   {t}',r in c['cuts']);x.setData(Qt.UserRole,r)
            if PRICE.search(clean(t)):
                x.setFlags(x.flags() & ~Qt.ItemIsUserCheckable);x.setForeground(Qt.red)
            elif checked(x) and first is None:first=x
            self.words.addItem(x)
        self.words.blockSignals(False)
        if first:self.words.scrollToItem(first,QAbstractItemView.PositionAtTop)
        self.seek(int(1000*(c['cuts'][0][0] if c['cuts'] else lo)))
    def change(self,*_):
        if self.idx<0:return
        xs=[self.words.item(i) for i in range(self.words.count())]
        self.data[self.idx]['cuts']=[x.data(Qt.UserRole) for x in xs if checked(x)]
        self.label(self.idx)
    def rename(self,s):
        if self.idx>=0:self.data[self.idx]['name']=s;self.label(self.idx)
    def persist(self):
        if not self.busy and self.data:
            save(self.p/'user-picks.json',self.data);self.logline.setText('已保存至本地，重新导入同一录像会恢复选择。')
    def silent(self):
        if self.idx<0 or self.busy:return
        t=self.player.position()/1000
        if t+2>self.player.duration()/1000:return self.msg('剩余画面不足 2 秒')
        c=self.data[self.idx]
        if any(a<t+2 and b>t for a,b,_ in c['cuts']):return self.msg('该处已有选句，请选择未使用的画面')
        c['cuts'].append([t,t+2,'【静音展示】']);c['cuts'].sort();self.showclip(self.idx)
    def unsilent(self):
        if self.idx<0 or self.busy:return
        c=self.data[self.idx];c['cuts']=[x for x in c['cuts'] if x[2]!='【静音展示】'];self.showclip(self.idx)
    def halt(self):
        self.queue=[];self.stopat=0;self.player.pause();self.sound.setMuted(False)
    def seek(self,ms):self.halt();self.player.setPosition(ms)
    def toggle(self):
        if self.player.isPlaying():self.halt()
        else:self.player.play()
    def listen(self,x):
        self.halt();self.queue=[x.data(Qt.UserRole)];self.advance()
    def preview(self):
        if self.idx>=0:
            self.halt();self.queue=list(self.data[self.idx]['cuts']);self.advance()
    def advance(self):
        if not self.queue:self.halt();return
        a,b,t=self.queue.pop(0);self.stopat=0;self.sound.setMuted(t=='【静音展示】')
        self.player.setPosition(int(a*1000));self.stopat=int(b*1000);self.player.play()
    def position(self,ms):
        self.clock.setText(stamp(ms/1000))
        if not self.slider.isSliderDown():self.slider.setValue(ms)
        if self.stopat and ms>=self.stopat:self.stopat=0;self.player.pause();QTimer.singleShot(0,self.advance)
    def folderpick(self):
        f=QFileDialog.getExistingDirectory(self,'选择输出目录')
        if f:self.folder=Path(f);self.dest.setText('输出到  '+self.folder.name)
    def browse(self):
        folder=self.latest or self.folder;folder.mkdir(parents=True,exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
    def edit(self):
        if self.idx<0 or not self.latest:return self.msg('请先导出所选片段')
        file=next((self.latest/'工程').glob(f'{self.idx+1:02d}-*.json'),None)
        main=APP.parent/'OKut-MG/Windows/main.py'
        if file and main.exists():QProcess.startDetached(str(main.parents[1]/'runtime/pythonw.exe'),[str(main),str(file)])
        else:self.msg('本次未导出该工程，或无法找到 OKut-MG。')
    def render(self):
        picked=[c for c in self.data if c.get('on')]
        if not picked:return self.msg('请勾选至少一条')
        for c in picked:
            if not 18<sum(b-a for a,b,t in c['cuts'])<=59.96:return self.msg(c['name']+' 时长需超过 18 秒且不超过 60 秒，请调整选句。')
        self.persist()
        self.latest=self.folder/(self.v.stem[:40]+'_'+datetime.now().strftime('%m%d_%H%M%S'))
        self.latest.mkdir(parents=True,exist_ok=True)
        path=self.latest/'选句.json';save(path,picked);self.run('export',self.latest,path)
    def import_review(self):
        if self.busy or not self.data:return
        path,_=QFileDialog.getOpenFileName(self,'选择复核后的选句文件','','复核文件 (*.json)')
        if not path:return
        try:
            data=read(Path(path))
            if data['source']!=str(self.v) or data.get('recording')!=self.p.name:raise ValueError('复核资料与原片不一致')
            known={tuple(r) for r in self.rows}
            import copy
            new=copy.deepcopy(self.data)
            for c in new:c['on']=False
            for ref in data['candidates']:
                key=int(ref['id'])
                if not 1<=key<=len(new):raise ValueError('无效编号')
                target=new[key-1]
                if ref['span']!=target['span']:raise ValueError('候选区间有变化')
                if not ref.get('on',True):continue
                cuts=ref['cuts'];last=0
                for a,b,t in cuts:
                    if a<last-.025 or not a<b or (a,b,t) not in known and not (t=='【静音展示】' and b-a<=4 and b<=self.player.duration()/1000):raise ValueError('请使用原识别句或最多 4 秒的静音展示')
                    if PRICE.search(clean(t)):raise ValueError('不能包含疑似价格句')
                    last=b
                if not 18<sum(b-a for a,b,t in cuts)<=59.96:raise ValueError('时长不符')
                target.update(name=str(ref['name'])[:50],cuts=cuts,on=True)
            self.data=new;self.persist();self.restore();self.logline.setText('已载入复核选句，确认后可直接导出。')
        except Exception as e:self.msg('无法载入复核文件：'+str(e))
    def pack(self):
        self.persist()
        path=self.folder/(self.v.stem[:40]+'_复核');path.mkdir(parents=True,exist_ok=True)
        refs=[]
        for c in self.data:
            if not c.get('on'):continue
            lo,hi=c['span'];refs.append(dict(**c,context=[r for r in self.rows if lo-8<=r[0]<=hi+24]))
        frames=sample(self.v)
        for ref in refs:
            marks=[(a+b)/2 for a,b,t in ref['cuts']]
            if not marks:continue
            for j,s in enumerate([marks[0],marks[len(marks)//2],marks[-1]]):
                f=frames[min(len(frames)-1,int(s//2))]
                im=QImage(f.tobytes(),108,160,324,QImage.Format_RGB888)
                im.scaled(135,240).save(str(path/f"{ref['id']:02d}-{j+1}.jpg"))
        save(path/'候选及上下文.json',dict(source=str(self.v),recording=self.p.name,candidates=refs))
        self.logline.setText('已生成复核资料，不会上传。路径 '+str(path))
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    def closeEvent(self,e):
        if self.busy:self.msg('正在后台处理，完成后即可关闭。');e.ignore();return
        self.persist();self.player.stop();e.accept()
STYLE="""
QWidget {font-family:'Microsoft YaHei UI';font-size:13px;color:#213642;background:#eef3f5}
QWidget#pane,QListWidget,QLineEdit {background:white;border:1px solid #d8e2e4;border-radius:9px}
QLabel,QCheckBox {background:transparent}
QLabel#title {font-weight:700;font-size:21px;color:#123845;padding-right:12px}
QPushButton {background:#ffffff;border:1px solid #cfdddf;border-radius:6px;padding:8px 11px}
QPushButton:hover {background:#e2f4f0} QPushButton#primary {background:#116b60;color:white;font-weight:bold}
QPushButton#primary:hover {background:#0c514a}
QPushButton:disabled,QPushButton#primary:disabled {color:#95a4ab;background:#e6ecee}
QListWidget {alternate-background-color:#f8fafb;outline:none}
QListWidget::item {padding:9px 4px;border-bottom:1px solid #edf2f3}
QListWidget::item:selected {background:#d8f3ec;color:#123e35}
QLineEdit {padding:8px} QProgressBar {border:none;background:#e0e9ec} QProgressBar::chunk {background:#15a38b}
"""
if __name__=='__main__':
    app=QApplication(sys.argv);app.setApplicationName("CHI 直播切片");app.setStyle('Fusion');app.setStyleSheet(STYLE)
    gui=Studio();gui.show()
    if len(sys.argv)>1:
        path=Path(sys.argv[1])
        if path.is_dir():gui.folder_mode(path=path)
        else:gui.load(path)
    sys.exit(app.exec())
