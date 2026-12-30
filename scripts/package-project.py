"""Create a source-only handoff ZIP using Python's standard library.

Run from any directory in the qiyu Conda environment. Runtime data and secrets
are deliberately outside the input allowlist. No service is stopped or exported.
"""
import argparse
import hashlib
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_ROOT = 'qiyu-beauty'
DIRECTORIES = ('apps', 'acceptance', 'contracts', 'devhub', 'docs', 'public', 'scripts')
ROOT_FILES = ('.gitignore', 'AGENTS.md', 'README.md', 'PROJECT_STATE.md',
              'environment.yml', 'compose.yaml', '新会话启动提示词.txt')
EXCLUDED = {'.git', '.codex', '.pytest_cache', '__pycache__', 'node_modules', 'dist',
            'runtime', 'delivery', '.venv', 'venv', '.idea', '.vscode'}
PRIVATE_SUFFIXES = {'.pyc', '.pyo', '.pem', '.p12', '.pfx', '.key', '.db', '.sqlite', '.sqlite3', '.dump'}
SECRET_PATTERNS = (re.compile(rb'sk-[A-Za-z0-9_-]{20,}'),
                   re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'))


def excluded(path):
    return (any(part in EXCLUDED or part.endswith('.egg-info') for part in path.parts)
            or path.suffix.lower() in PRIVATE_SUFFIXES
            or path.name.endswith('.local')
            or path.name.startswith('.env') and path.name != '.env.example')


def source_files():
    for name in ROOT_FILES:
        path = ROOT / name
        if not path.is_file():
            raise ValueError('Missing required file: ' + name)
        yield path
    for name in DIRECTORIES:
        folder = ROOT / name
        if not folder.is_dir():
            raise ValueError('Missing required directory: ' + name)
        for path in sorted(folder.rglob('*')):
            relative = path.relative_to(ROOT)
            if excluded(relative):
                continue
            if path.is_symlink() or path.is_junction():
                raise ValueError('Links are not packaged: ' + relative.as_posix())
            if path.is_file():
                yield path


def verify(path):
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError('ZIP CRC check failed')
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError('Duplicate archive entries')
        manifest_path = ARCHIVE_ROOT + '/HANDOFF_MANIFEST.json'
        manifest = json.loads(archive.read(manifest_path))
        expected = {manifest_path}
        for item in manifest['files']:
            relative = PurePosixPath(item['path'])
            if relative.is_absolute() or '..' in relative.parts or excluded(relative):
                raise ValueError('Invalid packaged path')
            name = ARCHIVE_ROOT + '/' + relative.as_posix()
            data = archive.read(name)
            if len(data) != item['size'] or hashlib.sha256(data).hexdigest() != item['sha256']:
                raise ValueError('File differs from manifest: ' + item['path'])
            expected.add(name)
        if set(names) != expected:
            raise ValueError('Unlisted archive entry')
        required = {'apps/api/requirements.lock', 'apps/web/package-lock.json',
                    'apps/api/.env.example', 'docs/05-工程实施.md',
                    'devhub/项目规范.md', 'devhub/流程契约.md',
                    'AGENTS.md', 'PROJECT_STATE.md', '新会话启动提示词.txt'}
        if not required.issubset({item['path'] for item in manifest['files']}):
            raise ValueError('Handoff essentials missing')
        return len(manifest['files'])


def package():
    now = datetime.now(timezone.utc)
    output = ROOT / 'delivery' / ('qiyu-beauty-handoff-' + now.strftime('%Y%m%d-%H%M%S-%f') + '.zip')
    output.parent.mkdir(exist_ok=True)
    pending = output.with_suffix('.zip.partial')
    rows = []
    with zipfile.ZipFile(pending, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in source_files():
            relative = path.relative_to(ROOT).as_posix()
            data = path.read_bytes()
            if any(pattern.search(data) for pattern in SECRET_PATTERNS):
                raise ValueError('Potential credential; review locally before packaging: ' + relative)
            rows.append({'path': relative, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
            archive.writestr(ARCHIVE_ROOT + '/' + relative, data)
        manifest = {'createdAt': now.isoformat(), 'type': 'source-only', 'databaseSnapshot': False,
                    'runtimeIncluded': False, 'files': rows}
        archive.writestr(ARCHIVE_ROOT + '/HANDOFF_MANIFEST.json', json.dumps(manifest, ensure_ascii=False, indent=2))
    count = verify(pending)
    pending.rename(output)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix('.zip.sha256').write_text(digest + '  ' + output.name + '\n', encoding='utf-8')
    print(json.dumps({'archive': output.relative_to(ROOT).as_posix(), 'files': count,
                      'bytes': output.stat().st_size, 'verified': True}, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', type=Path, help='Verify an existing handoff ZIP against its manifest')
    args = parser.parse_args()
    if args.verify:
        print(json.dumps({'verified': True, 'files': verify(args.verify)}))
    else:
        package()
