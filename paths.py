"""Separate writable application state from installed program files."""
import os
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
def user_data():
    if not getattr(sys, 'frozen', False) and (SOURCE / 'library.db').is_file():
        return SOURCE
    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Application Support' / 'MixMaster'
    if sys.platform == 'win32':
        return Path(os.environ['LOCALAPPDATA']) / 'MixMaster' / 'Data'
    return Path(os.getenv('XDG_DATA_HOME', Path.home() / '.local' / 'share')) / 'mixmaster'


DATA = Path(os.environ.get('MIXMASTER_DATA_DIR') or user_data()).expanduser().resolve()
DATA.mkdir(parents=True, exist_ok=True)
