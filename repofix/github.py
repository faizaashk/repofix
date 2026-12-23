"""Download a bounded source snapshot from a public GitHub repository."""
import json
import re
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from time import monotonic
from urllib.parse import quote, urlsplit

import httpx

from .retrieval import EXTENSIONS, IGNORED, tokens


def parse_repo(url):
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        raise ValueError('Enter a public GitHub URL like https://github.com/owner/repo') from None
    match = re.fullmatch(r'/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?', parsed.path)
    if (parsed.scheme != 'https' or parsed.netloc.lower() != 'github.com'
            or parsed.query or parsed.fragment or not match or match[2] in ('.', '..')):
        raise ValueError('Enter a public GitHub URL like https://github.com/owner/repo')
    return match.groups()


def source_path(path):
    parts = path.split('/')
    return (len(path) <= 240 and all(
        re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_. -]*', part)
        and not part.endswith(('.', ' ')) and part.lower() not in IGNORED
        and not PurePosixPath(part).is_reserved()
        and not re.search(r'secret|credential|private_key', part, re.I)
        for part in parts
    ))


@contextmanager
def github_snapshot(url, issue, scope=''):
    owner, name = parse_repo(url)
    scope = scope.strip().rstrip('/')
    if scope and not source_path(scope):
        raise ValueError('Enter a repository folder such as app or src/package')
    api = f'https://api.github.com/repos/{owner}/{name}'
    repo_url = f'https://github.com/{owner}/{name}'
    deadline = monotonic() + 35

    with httpx.Client(timeout=8, follow_redirects=False) as client:
        def download(url, limit):
            if monotonic() >= deadline:
                raise ValueError('GitHub download timed out. Try a smaller source folder.')
            with client.stream('GET', url) as response:
                if response.status_code in (403, 429):
                    raise ValueError('GitHub rate limit or access restriction. Try again later.')
                if response.status_code != 200:
                    raise ValueError(f'GitHub returned HTTP {response.status_code}. Check the public repository URL.')
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > limit:
                        raise ValueError('GitHub response exceeded the download limit.')
                    if monotonic() >= deadline:
                        raise ValueError('GitHub download timed out.')
                return bytes(data)

        metadata = json.loads(download(api, 100_000))
        branch = quote(metadata['default_branch'], safe='')
        revision = json.loads(download(f'{api}/commits/{branch}', 2_000_000))
        commit = revision['sha']
        if not re.fullmatch(r'[a-f0-9]{40}', commit):
            raise ValueError('GitHub did not provide a valid commit.')
        tree = json.loads(download(f'{api}/git/trees/{commit}?recursive=1', 5_000_000))
        if tree.get('truncated'):
            raise ValueError('GitHub truncated the source tree. Try a smaller repository.')
        files = [
            item['path'] for item in tree['tree']
            if item.get('type') == 'blob' and item.get('mode') in ('100644', '100755')
            and 0 < item.get('size', 0) <= 100_000 and source_path(item['path'])
            and Path(item['path']).suffix in EXTENSIONS
            and (not scope or item['path'].startswith(scope + '/'))
        ]
        query = set(tokens(issue))
        files.sort(key=lambda path: (-len(query.intersection(tokens(path))), Path(path).suffix != '.py', path))
        with TemporaryDirectory(prefix='repofix-github-') as folder:
            root = Path(folder)
            total_bytes = 0
            for path in files[:24]:
                encoded_path = quote(path, safe='/')
                data = download(f'https://raw.githubusercontent.com/{owner}/{name}/{commit}/{encoded_path}', 100_000)
                try:
                    content = data.decode('utf-8')
                except UnicodeDecodeError:
                    continue
                if b'\x00' in data:
                    continue
                total_bytes += len(data)
                if total_bytes > 800_000:
                    break
                destination = root / path
                if destination.exists():
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(content, encoding='utf-8', newline='')
            if not any(p.is_file() for p in root.rglob('*')):
                raise ValueError('No supported source files found in the selected repository or folder.')
            yield root, repo_url, commit
