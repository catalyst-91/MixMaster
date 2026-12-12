"""Install or remove MixMaster's per-user background service."""
import argparse
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile

from paths import DATA, SOURCE

LABEL = 'com.mixmaster.station'


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        output.write(content)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def run(*args, required=True):
    subprocess.run(args, check=required)


def service(action):
    ffmpeg = shutil.which('ffmpeg')
    if action == 'install' and not ffmpeg:
        raise SystemExit('Install FFmpeg and put it on PATH before enabling the service.')
    executable_path = os.pathsep.join(dict.fromkeys(
        ([str(Path(ffmpeg).parent)] if ffmpeg else []) + os.get_exec_path()
    ))
    variables = {'MIXMASTER_DATA_DIR': str(DATA), 'PATH': executable_path}
    command = [str(Path(sys.executable).absolute()), str(SOURCE / 'run.py'), '--headless']
    if sys.platform == 'darwin':
        domain = f'gui/{os.getuid()}'
        path = Path.home() / 'Library' / 'LaunchAgents' / (LABEL + '.plist')
        if action == 'status':
            run('launchctl', 'print', domain + '/' + LABEL)
        elif action == 'remove':
            run('launchctl', 'bootout', domain + '/' + LABEL, required=False)
            path.unlink(missing_ok=True)
        else:
            settings = {
                'Label': LABEL, 'ProgramArguments': command, 'EnvironmentVariables': variables,
                'RunAtLoad': True, 'KeepAlive': {'SuccessfulExit': False}, 'ThrottleInterval': 10,
                'StandardOutPath': str(DATA / 'service.log'),
                'StandardErrorPath': str(DATA / 'service-error.log'),
            }
            if path.exists():
                run('launchctl', 'bootout', domain + '/' + LABEL, required=False)
            atomic_write(path, plistlib.dumps(settings))
            run('launchctl', 'bootstrap', domain, str(path))
    elif sys.platform.startswith('linux'):
        unit = 'mixmaster.service'
        config = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
        path = config / 'systemd' / 'user' / unit
        if action == 'status':
            run('systemctl', '--user', 'status', unit)
        elif action == 'remove':
            run('systemctl', '--user', 'disable', '--now', unit, required=False)
            path.unlink(missing_ok=True)
            run('systemctl', '--user', 'daemon-reload')
        else:
            def quote(value):
                if '\n' in value or '\r' in value:
                    raise ValueError('Service paths must be on one line')
                return '"' + value.replace(chr(92), chr(92) * 2).replace('"', chr(92) + '"').replace('%', '%%') + '"'

            env = ' '.join(quote(key + '=' + value) for key, value in variables.items())
            launch = ' '.join(quote(arg.replace('$', '$$')) for arg in command)
            unit_text = (
                '[Unit]\nDescription=MixMaster station\n\n'
                f'[Service]\nEnvironment={env}\nExecStart={launch}\n'
                'Restart=on-failure\nRestartSec=10\n\n[Install]\nWantedBy=default.target\n'
            )
            atomic_write(path, unit_text.encode('utf-8'))
            run('systemctl', '--user', 'daemon-reload')
            run('systemctl', '--user', 'enable', unit)
            run('systemctl', '--user', 'restart', unit)
    else:
        raise SystemExit('Use enable-startup.bat on Windows.')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=('install', 'remove', 'status'))
    service(cli.parse_args().action)
