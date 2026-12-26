#!/usr/bin/env python3
"""Build the repository's ZIP files and feeds.

    python3 tools/build.py            write the feeds from the ZIP files in zips/
    python3 tools/build.py ID [ID…]   pack addons/ID first, then write the feeds
    python3 tools/build.py --check    change nothing, report what is not in order

The feeds are made from the ZIP files alone, so they always describe exactly
what Kodi downloads. A published version is never packed again: raise the
version in addon.xml first. The newest two versions of an add-on are kept.
"""
import argparse
import hashlib
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES, ZIPS = ROOT / 'addons', ROOT / 'zips'
KEEP = 2
LEAVE_OUT = {'__pycache__', 'tests', '.git', '.gitignore', '.DS_Store', 'Thumbs.db', '@eaDir'}
IMAGE_FILES = {}        # images from the ZIP files, which Kodi loads one by one
IMAGES = ('icon', 'fanart', 'banner', 'clearlogo', 'thumb', 'screenshot')


def versionKey(version):
    """Order versions as Kodi does for the ones used here: number by number."""
    return [(1, int(part), '') if part.isdigit() else (0, 0, part)
            for part in re.split(r'[.+~-]', version)]


def published(addonId):
    """The add-on's ZIP files as [(version, path)], newest first."""
    found = [(path.name[len(addonId) + 1:-4], path) for path in (ZIPS / addonId).glob(addonId + '-*.zip')]
    return sorted(found, key=lambda entry: versionKey(entry[0]), reverse=True)


def sourceFiles(folder):
    return sorted(path for path in folder.rglob('*') if path.is_file() and path.suffix not in ('.pyc', '.zip') and
                  not LEAVE_OUT.intersection(path.relative_to(folder).parts))


def contents(archive):
    with zipfile.ZipFile(archive) as handle:
        return dict((name, handle.read(name)) for name in handle.namelist() if not name.endswith('/'))


def pack(addonId):
    folder = SOURCES / addonId
    manifest = ET.parse(folder / 'addon.xml').getroot()
    version = manifest.get('version')
    if manifest.get('id') != addonId:
        sys.exit('%s: addon.xml names the id %s' % (addonId, manifest.get('id')))
    files = dict(('%s/%s' % (addonId, path.relative_to(folder).as_posix()), path) for path in sourceFiles(folder))
    target = ZIPS / addonId / ('%s-%s.zip' % (addonId, version))
    if target.exists():
        if contents(target) != dict((name, path.read_bytes()) for name, path in files.items()):
            sys.exit('%s %s is already published with other contents: raise the version' % (addonId, version))
        return print('%s %s is up to date' % (addonId, version))
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as handle:
        for name, path in files.items():
            handle.write(path, name)
    print('packed %s %s (%d files)' % (addonId, version, len(files)))
    for _, old in published(addonId)[KEEP:]:
        old.unlink()
        print('removed %s' % old.name)


def metadata(manifest):
    return next(part for part in manifest.findall('extension') if part.get('point') == 'xbmc.addon.metadata')


def images(manifest):
    listed = [element.text.strip() for element in metadata(manifest).iter() if element.tag in IMAGES and element.text]
    return listed or ['icon.png', 'fanart.jpg']


def entries():
    """[(manifest text, ZIP path or None)]; without a ZIP the add-on is hosted in GitHub Releases."""
    for folder in sorted(path for path in ZIPS.iterdir() if path.is_dir()):
        versions = published(folder.name)
        if versions:
            files = contents(versions[0][1])
            text = files[folder.name + '/addon.xml'].decode('utf-8-sig')
            for image in images(ET.fromstring(text)):
                data = files.get('%s/%s' % (folder.name, image))
                if data is not None:
                    IMAGE_FILES[folder / image] = data
            yield text, versions[0][1]
        else:
            yield (folder / 'addon.xml').read_text('utf-8-sig'), None




def feed(manifests):
    parts = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', '<addons>']
    for text in manifests:
        text = re.sub(r'^\s*<\?xml.*?\?>', '', text, flags=re.S).strip().replace('\r\n', '\n')
        ET.fromstring(text)
        parts.append(text)
    return ('\n'.join(parts + ['</addons>']) + '\n').encode('utf-8')


def withPath(text, path):
    """Name the ZIP's place for clients whose feed lies in the repository's root."""
    return re.sub(r'(<extension\b[^>]*\bpoint="xbmc\.addon\.metadata"[^>]*>)',
                  lambda match: '%s\n\t\t<path>%s</path>' % (match[1], path.relative_to(ROOT).as_posix()), text, count=1)


def feeds():
    listed = list(entries())
    here = [(text, path) for text, path in listed if path]
    releases = feed(text for text, path in listed if not path)
    return {ZIPS / 'addons.xml': feed(text for text, _ in here),
            ZIPS / 'addons-releases.xml': releases,
            # Repository add-on 1.0.x reads its feeds from the root.
            ROOT / 'addons.xml': feed(withPath(text, path) for text, path in here),
            ROOT / 'addons-releases.xml': releases}


def outputs():
    files = {}
    for path, data in feeds().items():
        files[path] = data
        files[path.with_name(path.name + '.md5')] = hashlib.md5(data).hexdigest().encode()
    files.update(IMAGE_FILES)
    installer = published('repository.kodiallen')[0][1]
    files[ROOT / installer.name] = installer.read_bytes()
    return files


def check(files):
    problems = ['%s is out of date' % path.relative_to(ROOT) for path, data in files.items()
                if not path.exists() or path.read_bytes() != data]
    for folder in sorted(SOURCES.iterdir()):
        version = ET.parse(folder / 'addon.xml').getroot().get('version')
        target = ZIPS / folder.name / ('%s-%s.zip' % (folder.name, version))
        if not target.exists():
            problems.append('%s %s is not packed' % (folder.name, version))
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('ids', nargs='*', metavar='ID')
    parser.add_argument('--check', action='store_true')
    options = parser.parse_args()
    if options.check:
        problems = check(outputs())
        print('\n'.join(problems) or 'everything is in order')
        return 1 if problems else 0
    for addonId in options.ids:
        pack(addonId)
    files = outputs()
    for old in ROOT.glob('repository.kodiallen-*.zip'):
        if old not in files:
            old.unlink()
    for path, data in files.items():
        if not path.exists() or path.read_bytes() != data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            print('wrote %s' % path.relative_to(ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main())
