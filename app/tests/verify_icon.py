"""Validate the icon resources of a signed macOS Headroom bundle."""
import json
import plistlib
import subprocess
import sys
from pathlib import Path

bundle = Path(sys.argv[1])
root = Path(__file__).resolve().parents[1]
manifest = json.loads((root / 'mygo.json').read_text())
info = plistlib.loads((bundle / 'Contents/Info.plist').read_bytes())
resources = bundle / 'Contents/Resources'
catalog = resources / 'Assets.car'


def require(condition, message):
    if not condition:
        raise SystemExit(message)


require(info['CFBundleShortVersionString'] == manifest['version'], 'Incorrect bundle version')
require(info['CFBundleIconName'] == 'AppIcon', 'Missing app icon reference')
fallback = resources / Path(info['CFBundleIconFile']).with_suffix('.icns')
require(fallback.read_bytes().startswith(b'icns'), 'Invalid legacy icon')
require(catalog.read_bytes() == (root / manifest['macos']['icon']).read_bytes(), 'Catalog mismatch')
assets = json.loads(subprocess.check_output(['assetutil', '-I', str(catalog)]))
for appearance, expected in [('NSAppearanceNameAqua', 'Light'), ('NSAppearanceNameDarkAqua', 'Dark')]:
    groups = [a for a in assets if a.get('AssetType') == 'IconGroup' and a.get('Appearance') == appearance]
    visible = [layer for group in groups for layer in group['Layers'] if layer['LayerOpacity'] > 0]
    require(visible and visible[-1]['Name'] == 'AppIcon_Assets/' + expected, appearance + ' incorrect')
    require(visible[-1]['Opaque'] and visible[-1]['LayerOpacity'] == 1, 'Unexpected blend')
    print(appearance, expected)
subprocess.run(['codesign', '--verify', '--deep', '--strict', str(bundle)], check=True)
