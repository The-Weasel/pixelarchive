"""No unaudited branch builds or older releases may replace latest."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from release_policy import version_key, may_promote

assert version_key('v3.6') == (3, 6, 0)
assert version_key('v3.6.3') == (3, 6, 3)
assert version_key('v3.6.10') > version_key('v3.6.3')
assert version_key('v3.6.4-beta') is None
assert version_key('main') is None
refs = '\n'.join('abcdef\trefs/tags/' + tag for tag in ('v3.6','v3.6.2','v3.6.3','v3.6.4-beta'))
assert may_promote('v3.6.3', refs)
assert not may_promote('v3.6.2', refs)
assert not may_promote('v3.6.3', refs + '\nabcdef\trefs/tags/v3.6.10')
for invalid in ('v3.6.4-beta','main','v3.6.10'):
    try:
        may_promote(invalid, refs)
    except ValueError:
        pass
    else:
        raise AssertionError('Unverified release must not be promoted')
candidate = ET.parse(ROOT / 'tests/fixtures/pixelarchive-3.6.3.xml.txt').getroot()
previous = ET.parse(ROOT / 'tests/fixtures/pixelarchive-3.6.2.xml.txt').getroot()
assert candidate.findtext('Repository').endswith(':latest')
assert candidate.find('Beta') is None
assert candidate.findtext('WebUI') == previous.findtext('WebUI')
assert candidate.findtext('ExtraParams') == previous.findtext('ExtraParams')
assert candidate.findtext('Name') == previous.findtext('Name')
assert [e.attrib for e in candidate.findall('Config')] == [e.attrib for e in previous.findall('Config')]
print('Release policy, stable CA template, unchanged WebUI, config and permissions passed.')
