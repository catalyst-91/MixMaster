"""Build a host-specific application bundle with Python and FFmpeg included."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def build():
    ffmpeg = shutil.which('ffmpeg')
    ffprobe = shutil.which('ffprobe')
    if not (ffmpeg and ffprobe):
        raise SystemExit('Put redistributable FFmpeg and FFprobe builds on PATH.')
    command = [
        sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onedir',
        '--name', 'MixMaster', '--distpath', str(ROOT / 'dist' / 'bundled'),
        '--collect-all', 'librosa', '--collect-data', 'soundfile',
        '--add-data', str(ROOT / 'static') + ':static',
        '--add-data', str(ROOT / 'index.html') + ':.',
        '--add-data', str(ROOT / 'guest.html') + ':.',
        '--add-binary', ffmpeg + ':.',
        '--add-binary', ffprobe + ':.',
    ]
    if sys.platform == 'darwin':
        command += ['--windowed', '--version', '1.1.0', '--osx-bundle-identifier', 'com.mixmaster.station']
        identity = os.environ.get('MIXMASTER_CODESIGN_IDENTITY')
        if identity:
            command += ['--codesign-identity', identity]
    subprocess.run([*command, str(ROOT / 'run.py')], cwd=ROOT, check=True)


if __name__ == '__main__':
    build()
