"""Fresh layout, legacy SQLite/TLS migration and fail-closed storage tests."""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import container_start as boot


def create_legacy(root, value='original'):
    db = root / boot.DATABASE
    with sqlite3.connect(db) as con:
        con.execute('CREATE TABLE saved (value TEXT)')
        con.execute('INSERT INTO saved VALUES (?)', (value,))
    tls = root / 'tls'
    tls.mkdir()
    (tls / 'server.crt').write_bytes(b'test-certificate')
    (tls / 'server.key').write_bytes(b'test-private-key')
    return db


def value(path):
    with sqlite3.connect(path) as con:
        return con.execute('SELECT value FROM saved').fetchone()[0]


def rejects(root, message):
    try:
        boot.prepare_data(root)
    except (RuntimeError, PermissionError) as exc:
        assert message.lower() in str(exc).lower(), str(exc)
    else:
        raise AssertionError('Expected storage initialization to fail safely')


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    root = base / 'fresh'
    target = boot.prepare_data(root)
    assert target == root / 'data'
    assert target.is_dir()
    assert boot.prepare_data(root) == target

    root = base / 'legacy'
    root.mkdir()
    original = create_legacy(root)
    root.joinpath('data').mkdir()  # previously created empty subdir
    # Keep a committed WAL transaction alive to verify SQLite backup includes it.
    with sqlite3.connect(original) as con:
        con.execute('PRAGMA journal_mode=WAL')
        con.execute("UPDATE saved SET value='latest'")
        con.commit()
        target = boot.prepare_data(root)
        assert value(target / boot.DATABASE) == 'latest'
    assert value(original) == 'latest'
    assert (target / 'tls/server.crt').read_bytes() == b'test-certificate'
    assert (target / 'tls/server.key').read_bytes() == b'test-private-key'
    assert (target / 'tls/server.key').stat().st_mode & 0o777 == 0o600
    assert (target / boot.MARKER).is_file()
    with sqlite3.connect(target / boot.DATABASE) as con:
        con.execute("UPDATE saved SET value='after upgrade'")
    assert boot.prepare_data(root) == target
    assert value(target / boot.DATABASE) == 'after upgrade'
    assert value(original) == 'latest'

    root = base / 'conflict'
    root.mkdir()
    old = create_legacy(root)
    (root / 'data').mkdir()
    new = create_legacy(root / 'data', 'different')
    rejects(root, 'both')
    assert value(old) == 'original' and value(new) == 'different'

    root = base / 'missing'
    root.mkdir()
    create_legacy(root)
    (root / 'data').mkdir()
    (root / 'data' / boot.MARKER).touch()
    rejects(root, 'missing')

    root = base / 'symlink'
    root.mkdir()
    (root / 'data').symlink_to(base / 'fresh', target_is_directory=True)
    rejects(root, 'symlink')
    assert not (base / 'fresh' / boot.DATABASE).exists()

    root = base / 'corrupt'
    root.mkdir()
    (root / boot.DATABASE).write_bytes(b'Not a database')
    try:
        boot.prepare_data(root)
    except sqlite3.DatabaseError:
        pass
    else:
        raise AssertionError('Corrupt legacy database must not be replaced.')
    assert (root / boot.DATABASE).read_bytes() == b'Not a database'
    assert not (root / 'data').exists()

    root = base / 'sidecar'
    root.mkdir()
    old = create_legacy(root)
    (root / (boot.DATABASE + '-wal')).symlink_to(old)
    rejects(root, 'symlink')

template = ET.parse(Path(__file__).resolve().parents[1] / 'tests/fixtures/pixelarchive-3.6.3.xml.txt').getroot()
configs = template.findall('Config')
assert [c.attrib['Target'] for c in configs if c.attrib['Type'] == 'Port'] == ['8443']
assert [c.attrib['Target'] for c in configs if c.attrib['Type'] == 'Path'] == ['/data']
assert not {'TLS_PORT', 'TLS_ENABLED', 'HTTP_REDIRECT_PORT', 'PIXELARCHIVE_DATA_PATH'} & {c.attrib['Target'] for c in configs}
assert template.findtext('WebUI') == 'https://[IP]:[PORT:8443]'
assert template.findtext('Repository') == 'ghcr.io/the-weasel/pixelarchive:latest'
assert template.find('Beta') is None
assert '--user=0:0' in template.findtext('ExtraParams')
assert '--cap-drop=ALL' in template.findtext('ExtraParams')
print('Container storage and Unraid template tests passed.')
