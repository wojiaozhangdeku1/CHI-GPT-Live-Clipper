"""Optional local second pass. Run once with project Python."""
import hashlib,sys,tarfile,tempfile,shutil
from pathlib import Path
from urllib.request import urlopen

NAME='sherpa-onnx-paraformer-zh-int8-2025-10-07'
URL='https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/'+NAME+'.tar.bz2'
DIGEST='a071ee5419e14adb34d7f970ab98105a45e6608018b168f023ca2e4810744abe'

def install(path,dest):
    with path.open('rb') as src:
        if hashlib.file_digest(src,'sha256').hexdigest()!=DIGEST:raise ValueError('模型校验失败')
    dest.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=dest) as stage,tarfile.open(path,'r|bz2') as tar:
        files=['model.int8.onnx','tokens.txt','README.md']
        for member in tar:
            name=member.name.split('/')[-1]
            if member.isfile() and name in files and member.name==NAME+'/'+name:
                with tar.extractfile(member) as src,(Path(stage)/name).open('wb') as out:
                    shutil.copyfileobj(src,out)
        for name in files:(Path(stage)/name).replace(dest/name)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'model.tar.bz2'
        if len(sys.argv)>1:p=Path(sys.argv[1])
        else:
            with urlopen(URL,timeout=180) as src,p.open('wb') as out:shutil.copyfileobj(src,out)
        install(p,Path(__file__).resolve().parent/'model'/'paraformer')
