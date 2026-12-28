"""Protect the moving latest tag from older tagged workflow reruns."""
import re
import sys

VERSION_TAG = re.compile(r'^v(0|[1-9]\d*)\.(0|[1-9]\d*)(?:\.(0|[1-9]\d*))?$')


def version_key(tag):
    match = VERSION_TAG.fullmatch(tag)
    if not match:
        return None
    return tuple(int(part or '0') for part in match.groups())


def may_promote(current, remote_refs):
    """Only promote the latest numeric release tag actually present on origin."""
    tag_names = []
    for line in remote_refs.splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1].startswith('refs/tags/'):
            tag = fields[1][len('refs/tags/'):]
            if version_key(tag) is not None:
                tag_names.append(tag)
    key = version_key(current)
    if key is None or current not in tag_names:
        raise ValueError(f'Cannot verify release tag {current!r} on origin.')
    return key == max(version_key(tag) for tag in tag_names)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: git ls-remote --refs --tags origin | python3 tools/release_policy.py RELEASE_TAG')
    print('true' if may_promote(sys.argv[1], sys.stdin.read()) else 'false')
