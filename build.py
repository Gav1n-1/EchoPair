"""Build the Windows x64 portable directory using a dedicated venv."""
from importlib import metadata
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig

import setup_models

ROOT = Path(__file__).resolve().parent


def build():
    setup_models.setup()
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--windowed', '--onedir', '--noupx',
                    '--name', 'EchoPair', '--collect-data', 'faster_whisper', '--collect-binaries',
                    'ctranslate2', '--collect-all', '_sounddevice_data', '--hidden-import',
                    '_cffi_backend', 'app.py'], cwd=ROOT, check=True)
    dest = ROOT/'dist/EchoPair'
    libs = Path(sysconfig.get_path('purelib'))/'sentencepiece.libs'
    if libs.is_dir():
        shutil.copytree(libs, dest/'_internal/sentencepiece.libs', dirs_exist_ok=True)
    shutil.copytree(ROOT/'models', dest/'models')
    for name in ('LICENSE', 'NOTICE.md', '使用说明.txt'):
        shutil.copy2(ROOT/name, dest/name)
    for dist in metadata.distributions():
        for item in dist.files or ():
            if '.dist-info' in str(item) and item.name.lower().startswith(('license', 'copying', 'notice')):
                target = dest/'licenses'/dist.name/item.name
                target.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(dist.locate_file(item), target)
    print('Ready:', dest)


if __name__ == '__main__':
    build()
