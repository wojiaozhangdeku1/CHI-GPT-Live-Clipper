"""Install the verified SenseVoice model and notices for CHI-GPT-Live-Clipper."""
from pathlib import Path
import hashlib
import shutil
import tarfile
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
NAME = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/" + NAME + ".tar.bz2"
ARCHIVE_SHA = "f6b2a72ebcb1ac7a764d4cfccd886e6bcb2a95c4657c2199d0ba95ed4b9ea71a"
FILES = {
    "model.int8.onnx": "c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51",
    "tokens.txt": "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc",
}

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def install(archive, dest):
    if digest(archive) != ARCHIVE_SHA:
        raise ValueError("Archive SHA-256 mismatch")
    dest.mkdir(exist_ok=True)
    with tarfile.open(archive, "r|bz2") as tf:
        for member in tf:
            name = member.name.split("/")[-1]
            if name not in (*FILES, "LICENSE", "README.md") or member.name != NAME + "/" + name or not member.isfile():
                continue
            tmp = dest / (name + ".tmp")
            with tf.extractfile(member) as src, tmp.open("wb") as out:
                shutil.copyfileobj(src, out)
            if name in FILES and digest(tmp) != FILES[name]:
                raise ValueError("Model file SHA-256 mismatch")
            tmp.replace(dest / name)
    if not all((dest / n).exists() and digest(dest / n)==v for n,v in FILES.items()):
        raise ValueError("Missing model data")

if __name__ == "__main__":
    dest = ROOT / "model"
    if not all((dest/n).is_file() and digest(dest/n)==v for n,v in FILES.items()):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "model.tar.bz2"
            print("Downloading SenseVoice (about 1 GB)...",flush=True)
            with urlopen(URL,timeout=120) as src, path.open("wb") as out:
                shutil.copyfileobj(src,out)
            install(path,dest)
    for tool in ("ffmpeg","ffprobe"):
        if not (ROOT/"tools"/"bin"/(tool+".exe")).is_file() and not shutil.which(tool):
            raise SystemExit("Missing "+tool+". See README.md.")
