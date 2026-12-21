"""Short Japanese dictation clips. Audio stays in memory."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import urllib.request
import zipfile

from fastapi import HTTPException

NAME = 'vosk-model-small-ja-0.22'
SHA = 'efa092d280153a77615e9e0c7d7283e93e600de3d19d3bec686c57ef19d52eac'
ROOT = Path(os.environ['KIKU_DATA']) / 'models' if 'KIKU_DATA' in os.environ else Path('/opt/models')
MODEL = Path('/opt/models') / NAME if (Path('/opt/models') / NAME).is_dir() else ROOT / NAME
lock = threading.Lock()
model = None


def install(archive=None):
    if MODEL.is_dir():
        return
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=MODEL.parent) as tmp:
        path = Path(archive) if archive else Path(tmp) / 'model.zip'
        if not archive:
            urllib.request.urlretrieve(f'https://alphacephei.com/vosk/models/{NAME}.zip', path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
            raise ValueError('Invalid speech model checksum')
        with zipfile.ZipFile(path) as z:
            z.extractall(tmp)
        (Path(tmp) / NAME).rename(MODEL)


def transcribe(audio):
    global model
    if not lock.acquire(blocking=False):
        raise HTTPException(429, 'Đang xử lý bản ghi khác. Hãy thử lại.')
    try:
        from vosk import KaldiRecognizer, Model
        if not MODEL.is_dir():
            install()
        if model is None:
            model = Model(str(MODEL))
        pcm = subprocess.run([
            'ffmpeg', '-loglevel', 'error', '-protocol_whitelist', 'pipe',
            '-format_whitelist', 'matroska,webm,ogg,mov,mp4,m4a,3gp,3g2,mj2,wav',
            '-i', 'pipe:0', '-t', '31', '-vn', '-ac', '1', '-ar', '16000',
            '-f', 's16le', 'pipe:1'
        ], input=audio, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=12, check=True).stdout
        rec = KaldiRecognizer(model, 16000)
        rec.AcceptWaveform(pcm)
        return {'text': json.loads(rec.FinalResult())['text'].replace(' ', '')}
    except subprocess.SubprocessError:
        raise HTTPException(422, 'Không đọc được bản ghi. Hãy thử lại.')
    except (ImportError, OSError, ValueError, RuntimeError, zipfile.BadZipFile):
        raise HTTPException(503, 'Chưa mở được mô hình tiếng Nhật hoặc FFmpeg trên máy chủ.')
    finally:
        lock.release()


if __name__ == '__main__':
    import sys
    install(*sys.argv[1:])
