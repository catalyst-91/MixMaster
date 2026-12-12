"""Download and stage releases described by a signed HTTPS manifest."""
from hashlib import file_digest, sha256
import json
from pathlib import Path
import platform
import re
import subprocess
import tempfile
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download(url, destination, limit):
    opener = build_opener(NoRedirect)
    digest = sha256()
    size = 0
    with opener.open(url, timeout=30) as response, destination.open('wb') as output:
        while chunk := response.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise ValueError('Release download exceeded its size limit')
            digest.update(chunk)
            output.write(chunk)
    return size, digest.hexdigest()


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', value):
        raise ValueError('Invalid release version')
    return tuple(map(int, value.split('.')))


def stage_release(manifest_url, trusted_key, current, directory):
    origin = urlsplit(manifest_url)
    if origin.scheme != 'https' or not origin.hostname or origin.username or origin.query or origin.fragment:
        raise ValueError('Use a direct HTTPS release manifest URL')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        tmp = Path(tmp)
        manifest, signature = tmp / 'manifest.json', tmp / 'manifest.sig'
        download(manifest_url, manifest, 1024 * 1024)
        download(manifest_url + '.sig', signature, 64 * 1024)
        checked = subprocess.run(
            ['openssl', 'dgst', '-sha256', '-verify', str(Path(trusted_key).resolve()),
             '-signature', str(signature), str(manifest)],
            capture_output=True,
        )
        if checked.returncode:
            raise ValueError('Release manifest signature is invalid')
        release = json.loads(manifest.read_text(encoding='utf-8'))
        if version(release['version']) <= version(current):
            return None
        target = f'{platform.system().lower()}-{platform.machine().lower()}'
        item = release['artifacts'].get(target)
        if item is None:
            return None
        filename = item['file']
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,160}', filename):
            raise ValueError('Invalid release filename')
        size = item['size']
        checksum = item['sha256']
        if type(size) is not int or not 0 < size <= 2 * 1024**3 or not re.fullmatch(r'[0-9a-f]{64}', checksum):
            raise ValueError('Invalid release artifact metadata')
        destination = directory / release['version'] / filename
        destination.parent.mkdir(exist_ok=True)
        if destination.is_file():
            with destination.open('rb') as existing:
                if destination.stat().st_size == size and file_digest(existing, 'sha256').hexdigest() == checksum:
                    return destination
        output = tmp / filename
        if download(urljoin(manifest_url, filename), output, size) != (size, checksum):
            raise ValueError('Release artifact does not match the signed manifest')
        output.replace(destination)
        return destination
