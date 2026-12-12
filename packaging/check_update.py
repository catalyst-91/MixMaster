"""Verify a downloaded MixMaster package against a trusted release key."""
import argparse
import subprocess
from pathlib import Path


def verify(package: Path, signature: Path, trusted_key: Path):
    for path in (package, signature, trusted_key):
        if not path.is_file():
            raise FileNotFoundError(path)
    check = subprocess.run(
        ['openssl', 'dgst', '-sha256', '-verify', str(trusted_key.resolve()),
         '-signature', str(signature.resolve()), str(package.resolve())],
        capture_output=True,
    )
    if check.returncode:
        raise ValueError('The package signature could not be verified.')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('package', type=Path)
    cli.add_argument('signature', type=Path)
    cli.add_argument('trusted_key', type=Path)
    arguments = cli.parse_args()
    try:
        verify(arguments.package, arguments.signature, arguments.trusted_key)
    except (OSError, ValueError) as error:
        cli.exit(1, f'{error}\n')
    print('Package signature verified.')
