"""Prepare the dedicated Docker appdata mount, then run as an unprivileged user.

Only the mount and its immediate data directory may have their ownership repaired
at startup. Never recursively chown files supplied by the host. Existing
databases are copied by SQLite's backup API after privileges have been dropped.
"""
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
from pathlib import Path
from contextlib import closing

UID = GID = 10001
ROOT = Path('/data')
DATABASE = 'pixelarchive.sqlite3'
MARKER = '.pixelarchive-migrated-from-root'


def present(path):
    return os.path.lexists(path)


def ensure_directory(path):
    path.mkdir(mode=0o700, exist_ok=True)
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise RuntimeError(f'{path} must be a real directory, not a symlink or file.')


def require_regular(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise RuntimeError(f'{path} must be a regular file, not a symlink.')


def repair_directory(path):
    """Repair only a known directory, using a no-follow file descriptor."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if (info.st_uid, info.st_gid) != (UID, GID):
            os.fchown(fd, UID, GID)
        if stat.S_IMODE(info.st_mode) != 0o700:
            os.fchmod(fd, 0o700)
    finally:
        os.close(fd)


def drop_privileges():
    os.setgroups([])
    os.setgid(GID)
    os.setuid(UID)
    if os.getuid() != UID or os.geteuid() != UID or os.getgid() != GID or os.getegid() != GID or os.getgroups():
        raise RuntimeError('Could not drop startup privileges; refusing to run the web server.')


def check_database_files(directory):
    for suffix in ('', '-wal', '-shm', '-journal'):
        item = directory / (DATABASE + suffix)
        if present(item):
            require_regular(item)
            if not os.access(item, os.R_OK | os.W_OK):
                raise PermissionError(f'{item} is not writable by the application user.')


def check_tls(directory):
    tls = directory / 'tls'
    if present(tls):
        if not stat.S_ISDIR(tls.lstat().st_mode):
            raise RuntimeError(f'{tls} must be a real directory.')
        for name in ('server.crt', 'server.key'):
            item = tls / name
            if present(item):
                require_regular(item)


def migrate(root, target):
    """Make an atomic new layout, keeping the complete old layout as backup."""
    stage = Path(tempfile.mkdtemp(prefix='.pixelarchive-migrate-', dir=root))
    try:
        check_database_files(root)
        check_tls(root)
        source = root / DATABASE
        dest = stage / DATABASE
        with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True, timeout=15)) as old, closing(sqlite3.connect(dest)) as new:
            if old.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
                raise RuntimeError('Legacy database failed SQLite quick_check; original data was not changed.')
            old.backup(new)
            if new.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
                raise RuntimeError('Migrated database failed SQLite quick_check.')
        os.chmod(dest, 0o600)
        legacy_tls = root / 'tls'
        if present(legacy_tls):
            tls = stage / 'tls'
            tls.mkdir(mode=0o700)
            for name in ('server.crt', 'server.key'):
                source = legacy_tls / name
                if present(source):
                    shutil.copyfile(source, tls / name)
                    os.chmod(tls / name, 0o600 if name.endswith('.key') else 0o644)
        (stage / MARKER).write_text('PixelArchive 3.6.2: migrated from the appdata root.\n', encoding='utf-8')
        # Rename is atomic within this mount. It may replace an empty target,
        # but never overwrite an existing nonempty directory.
        if present(target) and any(target.iterdir()):
            raise RuntimeError('Both old and new storage exist. Refusing to overwrite either collection.')
        os.rename(stage, target)
        print(f'Migrated collection to {target}; original database and TLS files retained in {root} as a pre-update backup.', flush=True)
    finally:
        # Only clean up the temporary directory created by this invocation.
        if present(stage):
            shutil.rmtree(stage)


def prepare_data(root):
    root = Path(root).absolute()
    ensure_directory(root)
    target = root / 'data'
    if present(target):
        ensure_directory(target)
    if not os.access(root, os.W_OK | os.X_OK):
        raise PermissionError(f'{root} is not writable by UID {os.geteuid()}. Check the dedicated Appdata mount and startup permissions.')

    old = root / DATABASE
    new = target / DATABASE
    marker = target / MARKER
    if present(old):
        require_regular(old)
    if present(marker):
        require_regular(marker)
        if not present(new):
            raise RuntimeError('Migration marker exists but the migrated database is missing. Restore your backup; no new collection was created.')
    if present(old) and not present(marker):
        if present(target) and any(target.iterdir()):
            raise RuntimeError('Both legacy and new Appdata contain files. Stop and choose the correct database; neither was overwritten.')
        migrate(root, target)
    else:
        ensure_directory(target)
    if not os.access(target, os.W_OK | os.X_OK):
        raise PermissionError(f'{target} is not writable by UID {os.geteuid()}.')
    check_database_files(target)
    check_tls(target)
    return target


def main():
    requested = Path(os.environ.get('DATA_DIR', '/data/data'))
    os.umask(0o077)
    try:
        if os.geteuid() == 0:
            # The CA template explicitly grants these limited startup
            # privileges. Never perform root setup on a custom DATA_DIR.
            if requested != ROOT / 'data':
                raise RuntimeError('Root initialization requires DATA_DIR=/data/data. Use a non-root user for custom DATA_DIR.')
            ensure_directory(ROOT)
            repair_directory(ROOT)
            target = ROOT / 'data'
            if present(target):
                ensure_directory(target)
                repair_directory(target)
            drop_privileges()
        if requested == ROOT / 'data':
            data = prepare_data(ROOT)
        else:
            # Existing advanced, explicitly configured non-Docker layouts.
            data = requested
            data.mkdir(parents=True, exist_ok=True)
            if not os.access(data, os.W_OK | os.X_OK):
                raise PermissionError(f'{data} is not writable.')
        os.environ['DATA_DIR'] = str(data)
        print(f'PixelArchive storage: {data} (UID {os.geteuid()}, GID {os.getegid()})', flush=True)
        args = sys.argv[1:] or ['python', 'app.py']
        os.execvp(args[0], args)
    except Exception as exc:
        print(f'PixelArchive startup failed: {exc}', file=sys.stderr, flush=True)
        print('Check the dedicated writable Appdata mapping and the release template. Do not delete the database. See README.', file=sys.stderr, flush=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())
