"""Fetch pinned model files with SHA-256 verification. No pickle loading."""
import hashlib
from pathlib import Path
import shutil
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent / 'models'
ASR = {
    'model.bin': '62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a',
    'config.json': '666a9605530ac1f61fa8177f3702b4dacec9966749e42610839fcc32661d5fae',
    'tokenizer.json': '929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df',
    'vocabulary.txt': 'ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf',
}
MT = {
    'model/config.json': '3a8660f12559a223969532ff191e5e6f50d4ff24164517edbd6a5090dc5144c6',
    'model/model.bin': '1a039114d9456b6528fabb65b455b6f156319634a0f984b1f6018f7737d67598',
    'model/shared_vocabulary.json': 'c0b6e24705ec0489d5b810de365959c1013aecd644cfeca161b54ea1df6a7dc0',
    'sentencepiece.model': '872224b85a11edc9d769a94949fd387b67ea85b50708db9f91f32f5b497a9af3',
}
PACKAGE = '433e7c4f034d87fbe2353161e05f18646d7999452f801a4e1f0378522b9850ab'


def valid(path, digest):
    if not path.is_file():
        return False
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest() == digest


def fetch(urls, target, digest):
    if valid(target, digest):
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        local = Path(tmp)/'download'
        for url in urls:
            print('Downloading', url, flush=True)
            try:
                with urlopen(url, timeout=90) as src, local.open('wb') as out:
                    shutil.copyfileobj(src, out, 1024*1024)
                if valid(local, digest):
                    local.replace(target)
                    return
                print('SHA-256 mismatch')
            except OSError as exc:
                print(exc)
    raise RuntimeError(f'Cannot download or verify {target.name}. Please retry.')


def setup(root=ROOT):
    for name, digest in ASR.items():
        fetch([f'https://www.modelscope.cn/models/Systran/faster-whisper-small.en/resolve/master/{name}',
               f'https://huggingface.co/Systran/faster-whisper-small.en/resolve/main/{name}'],
              root/'asr'/name, digest)
    mt = root / 'mt'
    if not all(valid(mt/n, h) for n,h in MT.items()):
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            archive = Path(tmp)/'model.zip'
            fetch(['https://argos-net.com/v1/translate-en_zh-1_9.argosmodel'], archive, PACKAGE)
            with ZipFile(archive) as z:
                for name in [*MT, 'README.md']:
                    target = mt/name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(z.read('translate-en_zh-1_9/'+name))
        if not all(valid(mt/n, h) for n,h in MT.items()):
            raise RuntimeError('Translation model checksum mismatch')
    print('Verified:', root)


if __name__ == '__main__':
    setup()
