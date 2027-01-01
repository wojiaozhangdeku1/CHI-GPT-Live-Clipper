"""Local folder workflow. Media and ASR stay on this computer."""
import sys
import csv
from pathlib import Path
from datetime import datetime
from PySide6.QtWidgets import (QDialog,QLabel,QVBoxLayout,QHBoxLayout,QListWidget,QListWidgetItem,QPushButton,
 QCheckBox,QComboBox,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QLineEdit,QSplitter,QWidget,
 QInputDialog,QFileDialog,QProgressBar,QAbstractItemView)
from PySide6.QtCore import Qt,QUrl,QProcess
from PySide6.QtGui import QDesktopServices,QColor
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from engine import APP,cache,read,save
from batch25 import video_list,project_for,checked_cuts,summary
from captions25 import STYLES,lexicon
from speech25 import PARA,LEX

def reveal(p):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

class FolderWindow(QDialog):
    def __init__(self,host,folder):
        super().__init__(host)
        self.host=host;self.folder=folder.resolve()
        self.files=video_list(self.folder)
        self.home=project_for(self.folder)
        self.out=host.folder/(self.folder.name+'_'+self.home.name[:6])
        self.out.mkdir(parents=True,exist_ok=True)
        self.latest=self.out
        self.saved=self.home/'已复核.json'
        self.items={};self.active=None;self.busy=False
        self.setWindowTitle('CHI 2.5  ·  文件夹口播   /   '+self.folder.name)
        self.resize(1240,805)
        layout=QVBoxLayout(self)
        def line(*widgets):
            row=QHBoxLayout()
            for w in widgets:
                if w is None:row.addStretch()
                else:row.addWidget(w)
            layout.addLayout(row)
        def btn(text,fn,primary=False):
            w=QPushButton(text);w.clicked.connect(fn)
            if primary:w.setObjectName('primary')
            return w
        self.dual=QCheckBox('双模型复核')
        self.dual.setChecked((PARA/'model.int8.onnx').is_file())
        self.dual.setToolTip('SenseVoice 提供时间点，Paraformer 标记异文。关闭后只用 SenseVoice。')
        self.status=QLabel('先勾原片再分析。双击修改秒数和文字，用 | 指定断句。鼠标悬停查看原文。')
        self.scan=btn('① 分析勾选原片',self.analyze,True)
        self.lex=btn('导入词库',self.import_words)
        line(QLabel(f'{len(self.files)} 条素材'),btn('全选',lambda:self.all(True)),btn('清空',lambda:self.all(False)),
             self.dual,self.scan,btn('选片页',lambda:self.open_file('口播选片.html')),
             btn('精简选句',self.brief),self.lex,btn('查看词库',lambda:reveal(LEX)),None)
        self.name=QLineEdit();self.name.setPlaceholderText('商品名 / 时间线名称')
        self.name.textEdited.connect(self.rename)
        self.stats=QLabel('未分析')
        self.status.setMaximumWidth(760)
        self.listen=btn('试听当前句',self.play)
        self.review=QCheckBox('只看异文与排除项');self.review.toggled.connect(self.filter)
        line(QLabel('当前原片'),self.name,self.stats,self.review,self.listen,btn('停止',lambda:self.player.stop()))
        self.files_view=QListWidget()
        self.files_view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table=QTableWidget(0,6)
        self.table.setHorizontalHeaderLabels(['保留','开始秒','结束秒','字幕原句 · 可修改','检查','第二模型 · 上下文'])
        self.table.horizontalHeader().setSectionResizeMode(3,QHeaderView.Stretch)
        for col,width in [(0,48),(1,78),(2,78),(4,148),(5,180)]:self.table.setColumnWidth(col,width)
        self.table.setWordWrap(False)
        self.table.setAlternatingRowColors(True)
        self.table.setStyleSheet("QTableWidget{background:#fff;alternate-background-color:#f3f8f7;gridline-color:#dce7e4;selection-background-color:#ceeee9;selection-color:#17342f} QHeaderView::section{padding:5px;background:#e4f0ee;border:0px;color:#1a534c}")
        split=QSplitter();split.addWidget(self.files_view);split.addWidget(self.table);split.setSizes([270,930])
        layout.addWidget(split,1)
        self.player=QMediaPlayer(self);self.speaker=QAudioOutput(self);self.player.setAudioOutput(self.speaker)
        self.player.positionChanged.connect(self.stop_at);self.end=0;self.pending=None;self.player.mediaStatusChanged.connect(self.loaded)
        self.stylebox=QComboBox();self.stylebox.addItems(STYLES)
        self.points=QCheckBox('独立卖点');self.points.setChecked(True)
        self.selected_only=QCheckBox('仅看保留')
        self.selected_only.toggled.connect(self.filter)
        self.go=btn('② 导出所选原片',self.export,True)
        self.bar=QProgressBar();self.bar.setMaximumHeight(5);self.bar.setTextVisible(False)
        self.bar.setValue(0);layout.addWidget(self.bar)
        line(self.status,None,btn('保存复核',self.persist),btn('打开结果',lambda:reveal(self.latest)))
        line(self.selected_only,btn("按行号勾选",self.select_ids),QLabel('字幕模板'),self.stylebox,self.points,QLabel('主窗口设置 · '+host.formats.currentText()+(' · 多时间线' if host.multi.isChecked() else '')),None,self.go)
        for i,v in enumerate(self.files,1):
            x=QListWidgetItem(f'{i:03}  {v.relative_to(self.folder)}')
            x.setCheckState(Qt.Unchecked);x.setToolTip(str(v));self.files_view.addItem(x)
        self.table.itemChanged.connect(self.change)
        self.files_view.currentRowChanged.connect(self.show_item)
        self.files_view.setTextElideMode(Qt.ElideRight)
        self.worker=QProcess(self);self.worker.setProcessChannelMode(QProcess.MergedChannels)
        self.worker.readyReadStandardOutput.connect(self.progress)
        self.worker.finished.connect(self.done)
        self.worker.errorOccurred.connect(self.failed)
        if self.saved.exists():
            self.restore(read(self.saved),True)
        if self.files:self.files_view.setCurrentRow(next(iter(self.items),0))
        else:self.status.setText('此文件夹中没有支持的视频')
    def warn(self,text):
        QMessageBox.information(self,'CHI 2.5',str(text))
    def all(self,on):
        if self.busy:return
        for i in range(len(self.files)):self.files_view.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)
    def selected(self):
        return [i for i in range(len(self.files)) if self.files_view.item(i).checkState()==Qt.Checked]
    def restore(self,items,initial=False):
        index={str(v):i for i,v in enumerate(self.files)}
        for data in items:
            i=index.get(data['source'])
            if i is None or cache(self.files[i]).name!=data['recording']:continue
            data['id']=i+1;self.items[i]=data
            x=self.files_view.item(i)
            x.setText(f"{i+1:03}  {data['name']}  ·  {self.files[i].stem}")
            if initial and data.get('selected',True):x.setCheckState(Qt.Checked)
        self.show_item(self.files_view.currentRow())
    def persist(self):
        selected=set(self.selected())
        for i,d in self.items.items():d['selected']=i in selected
        if self.items:save(self.saved,list(self.items.values()))
    def open_file(self,file):
        path=self.out/file
        if path.exists():reveal(path)
        else:self.warn('请先分析勾选原片')
    def brief(self):
        rows=[self.items[i] for i in self.selected() if i in self.items]
        if not rows:return self.warn('请勾选已分析原片')
        summary(rows,self.out,False);self.open_file('精简选句.txt')
    def select_ids(self):
        if not self.active or self.busy:return
        import re
        text,ok=QInputDialog.getText(self,'当前原片选句','输入精简选句中的行号，例如 006、051、060。按原片顺序替换勾选。')
        if not ok:return
        if not re.fullmatch(r'\d+(?:[、,，\s]+\d+)*',text.strip()):return self.warn('请输入行号')
        ids={int(x)-1 for x in re.findall(r'\d+',text)}
        if min(ids)<0 or max(ids)>=len(self.active['rows']):return self.warn('超出当前原片行号')
        for n,row in enumerate(self.active['rows']):row['on']=n in ids
        self.show_item(self.files_view.currentRow())
    def import_words(self):
        name,_=QFileDialog.getOpenFileName(self,'UTF-8 CSV：分类、原词、规范词。也可使用商品名称列。','','CSV (*.csv)')
        if not name:return
        try:
            add=[]
            with open(name,encoding='utf-8-sig',newline='') as f:
                for row in csv.DictReader(f):
                    new=(row.get('规范词') or row.get('商品名称') or '').strip()
                    old=(row.get('原词') or new).strip()
                    if not old or not new or any(x.startswith(('=','+','-','@')) for x in (new,old)):continue
                    add.append(['自定义',old,new])
            if not add:raise ValueError('缺少规范词或商品名称')
            with LEX.open('a',encoding='utf8',newline='') as f:csv.writer(f).writerows(add)
            lexicon.cache_clear()
            self.warn(f'已添加 {len(add)} 条。重新分析时会复用语音缓存。')
        except Exception as e:self.warn(e)
    def show_item(self,i):
        self.player.stop()
        self.pending=None
        self.active=self.items.get(i)
        self.table.blockSignals(True);self.table.setRowCount(0)
        self.name.setText(self.active['name'] if self.active else '')
        self.name.setEnabled(bool(self.active))
        if self.active:
            rows=self.active['rows'];self.table.setRowCount(len(rows))
            for j,row in enumerate(rows):
                why=row['why'] or ('模型异文' if row['check'] else '可选')
                for k,text in enumerate(['',str(row['a']),str(row['b']),row['text'],why,row['other']]):
                    cell=QTableWidgetItem(text)
                    if k in (0,4,5):cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
                    if k==0:cell.setCheckState(Qt.Checked if row['on'] else Qt.Unchecked)
                    if k==4:cell.setForeground(QColor('#af4532' if row['why'] else '#a36b10' if row['check'] else '#116b60'))
                    cell.setToolTip(row['raw'] if k==3 else text)
                    self.table.setItem(j,k,cell)
        self.table.blockSignals(False);self.filter();self.count()
        self.table.scrollToTop()
    def filter(self):
        if not self.active:return
        for j,row in enumerate(self.active['rows']):
            self.table.setRowHidden(j,(self.selected_only.isChecked() and not row['on']) or (self.review.isChecked() and not (row['why'] or row['check'])))
    def count(self):
        if not self.active:self.stats.setText('未分析');return
        secs=sum(r['b']-r['a'] for r in self.active['rows'] if r['on'])
        self.stats.setText(f"已选 {secs:.1f} 秒 · 缓存 {self.active['hits']}/{self.active['blocks']}")
    def rename(self,text):
        if self.active:self.active['name']=text
    def change(self,cell):
        if not self.active:return
        row=self.active['rows'][cell.row()];k=cell.column()
        if k==0:row['on']=cell.checkState()==Qt.Checked
        elif k==3:row['text']=cell.text()
        elif k in (1,2):
            field='a' if k==1 else 'b'
            try:
                val=float(cell.text())
                if not 0<=val<=self.active['duration']+.02:raise ValueError
                row[field]=val
            except ValueError:
                self.table.blockSignals(True);cell.setText(str(row[field]));self.table.blockSignals(False)
        self.count()
        if k==0 and self.selected_only.isChecked():self.filter()
    def loaded(self,status):
        if status==QMediaPlayer.LoadedMedia and self.pending is not None:
            start,self.pending=self.pending,None
            self.player.setPosition(start)
            self.player.play()
    def stop_at(self,t):
        if self.end and t>=self.end:self.player.pause();self.end=0
    def play(self):
        j=self.table.currentRow()
        if not self.active or j<0:return
        row=self.active['rows'][j]
        self.player.stop()
        self.end=round(row['b']*1000)
        self.pending=round(row['a']*1000)
        src=QUrl.fromLocalFile(self.active['source'])
        if self.player.source()!=src:self.player.setSource(src)
        else:self.loaded(QMediaPlayer.LoadedMedia)
    def analyze(self):
        ids=self.selected()
        if not ids:return self.warn('勾选要分析的原片')
        if any(i in self.items for i in ids):
            if QMessageBox.question(self,'重新分析','重建所选条目的自动选句，原复核记录另存备份。继续吗？')!=QMessageBox.Yes:return
            save(self.home/('备份'+datetime.now().strftime('%Y%m%d%H%M%S%f')+'.json'),list(self.items.values()))
        self.run(dict(action='analyze',sources=[[i+1,str(self.files[i])] for i in ids],dual=self.dual.isChecked(),out=str(self.out)))
    def export(self):
        chosen=self.selected()
        if not chosen or any(i not in self.items for i in chosen):return self.warn('请先分析勾选原片')
        for i in chosen:
            try:checked_cuts(self.items[i])
            except ValueError as e:
                self.files_view.setCurrentRow(i);return self.warn(f'{i+1:03} · {e}')
        host=self.host
        args=['--format',host.formats.currentData(),'--style',self.stylebox.currentText()]
        if self.points.isChecked():args.append('--points')
        if host.formats.currentData()!='mp4':
            if host.multi.isChecked():args.append('--multi')
            if host.with_title.isChecked():args.append('--title')
            if host.draft_dir.text().strip():args+=['--draft-dir',host.draft_dir.text().strip()]
        dest=self.out/datetime.now().strftime('精剪_%Y%m%d_%H%M%S_%f')
        self.run(dict(action='export',items=[self.items[i] for i in chosen],args=args,title=self.folder.name,out=str(dest)))
    def run(self,req):
        self.persist();self.player.stop()
        self.action=req['action'];self.latest=Path(req['out']);self.last=''
        config=self.home/'request.json';save(config,req)
        self.lock(True);self.status.setText('准备本地处理…')
        self.worker.start(sys.executable,['-X','utf8','-u',str(APP/'Windows'/'batch25.py'),str(config)])
    def lock(self,b):
        self.busy=b
        for w in (self.scan,self.go,self.files_view,self.table,self.lex,self.stylebox,self.points,self.dual,self.name):w.setEnabled(not b)
        self.bar.setRange(0,0 if b else 100);self.bar.setValue(0 if b else 100)
    def progress(self):
        self.last+=bytes(self.worker.readAllStandardOutput()).decode('utf8','replace')
        if self.last.strip():self.status.setText(self.last.strip().splitlines()[-1][:75])
    def failed(self,e):
        if e==QProcess.FailedToStart:self.lock(False);self.warn(self.worker.errorString())
    def done(self,code,*_):
        self.progress();self.lock(False)
        if code:return self.warn(self.last[-650:])
        if self.action=='analyze':
            data=read(self.out/'分析.json')
            self.restore(data);self.persist()
            self.files_view.setCurrentRow(data[0]['id']-1)
            if (self.out/'分析错误.txt').read_text(encoding='utf-8-sig').strip():self.warn('有素材未完成，请在打开结果中查看分析错误.txt')
        else:reveal(self.latest)
    def reject(self):
        if self.busy:return self.warn('请等待当前批次处理完成')
        self.persist();self.player.stop();super().reject()
