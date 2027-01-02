"""Local folder workflow. Media and ASR stay on this computer."""
import sys
import csv
import re
from pathlib import Path
from datetime import datetime
from uuid import uuid4
from PySide6.QtWidgets import (QDialog,QLabel,QVBoxLayout,QHBoxLayout,QListWidget,QListWidgetItem,QPushButton,
 QCheckBox,QComboBox,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QLineEdit,QSplitter,QWidget,
 QInputDialog,QFileDialog,QProgressBar,QAbstractItemView)
from PySide6.QtCore import Qt,QUrl,QProcess
from PySide6.QtGui import QDesktopServices,QColor
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from engine import APP,cache,read,save
from batch25 import video_list,project_for,checked_cuts,summary,review_text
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
        self.setWindowTitle('CHI 2.5.1  ·  文件夹口播   /   '+self.folder.name)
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
        self.pending_job=self.home/'待续分析.json'
        self.dual=QComboBox()
        self.dual.addItem('单模型',False)
        if all((PARA/n).is_file() for n in ('model.int8.onnx','tokens.txt')):
            self.dual.addItem('按需复核','smart')
            self.dual.addItem('全量复核',True)
            self.dual.setCurrentIndex(2)
            pref=self.home/'识别模式.json'
            if pref.exists():
                try:
                    index=self.dual.findData(read(pref))
                    if index>=0:self.dual.setCurrentIndex(index)
                except (ValueError,OSError):pass
        self.dual.setToolTip('全量保留原双模型效果。按需只复核数字、部分材质、疑似重复等片段，可能漏掉异文。')
        self.pause_btn=btn('暂停分析',self.pause_analysis)
        self.pause_btn.setEnabled(False)
        self.continue_btn=btn('继续未完成',self.resume_analysis)
        self.continue_btn.setEnabled(self.pending_job.exists())
        self.cache_btn=btn('缓存管理',self.manage_cache)
        self.quick=btn('精简复核',self.review_brief)
        self.quick.setToolTip('只列已保留句和原行号，? 标记异文或待检查。不会自动发送。')
        self.status=QLabel('先勾原片再分析。双击修改秒数和文字，用 | 指定断句。鼠标悬停查看原文。')
        self.scan=btn('① 分析勾选原片',self.analyze,True)
        self.lex=btn('导入词库',self.import_words)
        line(QLabel(f'{len(self.files)} 条素材'),btn('全选',lambda:self.all(True)),btn('清空',lambda:self.all(False)),
             self.dual,self.scan,btn('选片页',lambda:self.open_file('口播选片.html')),
             btn('精简选句',self.brief),self.lex,btn('查看词库',lambda:reveal(LEX)),None)
        line(self.pause_btn,self.continue_btn,self.quick,btn('运行统计',lambda:self.open_file('运行统计.txt')),
             self.cache_btn,None,QLabel('本地分析 · 不调用 GPT'))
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
        self.points=QCheckBox('顶部卖点')
        self.points.setToolTip('默认关闭。勾选后在画面上方额外显示商品关键词，不影响底部口播字幕。')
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
        self.worker.finished.connect(self.worker_done)
        self.worker.errorOccurred.connect(self.failed)
        if self.saved.exists():
            self.restore(read(self.saved),True)
        if self.files:self.files_view.setCurrentRow(next(iter(self.items),0))
        else:self.status.setText('此文件夹中没有支持的视频')
    def warn(self,text):
        QMessageBox.information(self,'CHI 2.5.1',str(text))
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
    def review_brief(self):
        chosen=[self.items[i] for i in self.selected() if i in self.items]
        text=review_text(chosen)
        if not text:return self.warn('请先勾选原片并保留需要复核的句子')
        (self.out/'精简复核.txt').write_text(text,encoding='utf-8-sig')
        self.status.setText(f'精简复核 · {len(text)} 字符 · ? 表示异文或待检查 · 尚未发送')
        self.open_file('精简复核.txt')
    def manage_cache(self):
        from speech25 import disposable_files
        try:
            entries=list(disposable_files(APP/'cache'))
            size=sum(p.stat().st_size for p in entries)
            if not entries:return self.warn('没有可清理的语音识别缓存。')
            title=f'语音缓存 · {size/1024/1024:.2f} MB'
            msg='清理所有项目的语音识别缓存？下次分析会重新识别。\n保留原片、词库、已复核记录、导出结果和剪映草稿。'
            if QMessageBox.question(self,title,msg,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
            for path in entries:path.unlink(missing_ok=True)
            self.status.setText(f'已清理语音缓存 {size/1024/1024:.2f} MB')
        except OSError as e:self.warn(e)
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
        mode={True:'全量',False:'单模型','smart':'按需'}.get(self.active.get('dual'),'')
        self.stats.setText(f"{mode} · 已选 {secs:.1f} 秒 · 缓存 {self.active['hits']}/{self.active['blocks']}")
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
        if self.pending_job.exists():
            if QMessageBox.question(self,'还有未完成的任务','开始新批次会替换待续列表。已完成的识别缓存会保留。继续吗？')!=QMessageBox.Yes:return
        if any(i in self.items for i in ids):
            if QMessageBox.question(self,'重新分析','重建所选条目的自动选句，原复核记录另存备份。继续吗？')!=QMessageBox.Yes:return
            save(self.home/('备份'+datetime.now().strftime('%Y%m%d%H%M%S%f')+'.json'),list(self.items.values()))
        self.start_analysis([[i+1,str(self.files[i])] for i in ids],self.dual.currentData())
    def start_analysis(self,sources,mode):
        (self.out/'暂停分析.flag').unlink(missing_ok=True)
        save(self.home/'识别模式.json',mode)
        self.job=uuid4().hex
        req=dict(action='analyze',sources=sources,dual=mode,out=str(self.out),receipt=self.job)
        save(self.pending_job,req)
        self.run(req)
    def pause_analysis(self):
        if not self.busy or self.action!='analyze':return
        (self.out/'暂停分析.flag').touch()
        self.pause_btn.setEnabled(False)
        self.status.setText('完成当前 120 秒以内的识别块后暂停…')
    def resume_analysis(self):
        if self.busy or not self.pending_job.exists():return
        job=read(self.pending_job)
        lookup={str(v):i for i,v in enumerate(self.files)}
        if any(path not in lookup for _,path in job['sources']):
            return self.warn('待续原片已移动，请重新勾选分析。相同音频可复用缓存。')
        ids=[lookup[path] for _,path in job['sources']]
        if any(i in self.items for i in ids):
            if QMessageBox.question(self,'继续未完成','续跑会重建待续原片的自动选句，当前复核另存备份。继续吗？')!=QMessageBox.Yes:return
            save(self.home/('备份'+datetime.now().strftime('%Y%m%d%H%M%S%f')+'.json'),list(self.items.values()))
        for i in ids:self.files_view.item(i).setCheckState(Qt.Checked)
        index=self.dual.findData(job['dual'])
        if index<0:return self.warn('原复核模式不可用，请检查第二模型，或重新选择单模型分析。')
        self.dual.setCurrentIndex(index)
        self.start_analysis([[i+1,str(self.files[i])] for i in ids],job['dual'])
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
        for w in (self.scan,self.go,self.files_view,self.table,self.lex,self.stylebox,self.points,self.dual,self.name,self.quick,self.cache_btn):w.setEnabled(not b)
        self.pause_btn.setEnabled(b and self.action=='analyze')
        self.continue_btn.setEnabled(not b and self.pending_job.exists())
        self.bar.setRange(0,0 if b else 100);self.bar.setValue(0 if b else 100)
    def progress(self):
        self.last=(self.last+bytes(self.worker.readAllStandardOutput()).decode('utf8','replace'))[-4096:]
        if self.last.strip():
            line=self.last.strip().splitlines()[-1]
            self.status.setText(line[:75])
            match=re.match(r'进度 (\d+)%',line)
            if match:
                self.bar.setRange(0,100);self.bar.setValue(int(match[1]))
    def failed(self,e):
        if e==QProcess.FailedToStart:self.lock(False);self.warn(self.worker.errorString())
    def worker_done(self,code,*_):
        self.progress();self.lock(False)
        if code:return self.warn(self.last[-650:])
        if self.action=='analyze':
            report=read(self.out/'本次分析.json')
            req=read(self.pending_job)
            if report['job']!=self.job or req['receipt']!=self.job:
                return self.warn('检测到同一目录有其他分析任务，未替换当前复核。')
            data=read(self.out/'分析.json') if report['sources'] else []
            if [item['source'] for item in data]!=report['sources']:
                return self.warn('分析结果与本次任务不符，已保留复核记录。')
            self.restore(data);self.persist()
            if data:self.files_view.setCurrentRow(data[0]['id']-1)
            completed={item['source'] for item in data}
            req['sources']=[pair for pair in req['sources'] if pair[1] not in completed]
            if req['sources']:save(self.pending_job,req)
            else:self.pending_job.unlink(missing_ok=True)
            self.continue_btn.setEnabled(bool(req['sources']))
            if report['paused']:self.bar.setValue(0)
            if (self.out/'分析错误.txt').read_text(encoding='utf-8-sig').strip():self.warn('有素材未完成，请在打开结果中查看分析错误.txt')
        else:reveal(self.latest)
    def reject(self):
        if self.busy:return self.warn('请等待当前批次处理完成')
        self.persist();self.player.stop();super().reject()
