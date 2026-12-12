"""Launch a workstation or a headless MixMaster service."""
import argparse
import os
import shutil
import sys
from pathlib import Path
import threading
import urllib.request
import webbrowser

import uvicorn


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', default=8765, type=int)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--headless', action='store_true')
    mode.add_argument('--tray', action='store_true')
    options = parser.parse_args()
    if getattr(sys, 'frozen', False):
        bundled = str(Path(sys._MEIPASS))
        os.environ['PATH'] = bundled + os.pathsep + os.environ.get('PATH', '')
    if options.host not in {'127.0.0.1', '::1', 'localhost'} and not os.getenv('MIXMASTER_TOKEN'):
        parser.error('Set MIXMASTER_TOKEN for LAN operation.')
    if not shutil.which('ffmpeg'):
        parser.error('Install FFmpeg and put it on PATH.')
    from app import app
    if not options.headless:
        address = '[::1]' if options.host == '::1' else '127.0.0.1'
        url = f'http://{address}:{options.port}'
        if options.tray:
            from tray import run_tray
            config = uvicorn.Config(app, host=options.host, port=options.port, proxy_headers=False)
            run_tray(uvicorn.Server(config), url)
            return

        def open_when_ready():
            for _ in range(60):
                try:
                    with urllib.request.urlopen(url + '/health', timeout=.5):
                        webbrowser.open(url)
                    return
                except OSError:
                    threading.Event().wait(.25)
        threading.Thread(target=open_when_ready, daemon=True).start()
    uvicorn.run(app, host=options.host, port=options.port, proxy_headers=False)


if __name__ == '__main__':
    main()
