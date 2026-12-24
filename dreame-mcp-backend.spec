# -*- mode: python ; coding: utf-8 -*-
# Backend of the Windows app. Run scripts/stage_tasshack.py first; native/build.ps1 does.
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata

if not Path('mcpb/tasshack_ref/LICENSE').is_file():
    raise SystemExit('mcpb/tasshack_ref is missing: run scripts/stage_tasshack.py')

datas = [
    ('src/dreame_mcp/skills', 'dreame_mcp/skills'),
    # Loaded from files at runtime, so PyInstaller does not see its imports.
    ('mcpb/tasshack_ref', 'dreame_mcp/tasshack_ref'),
    ('LICENSE', '.'),
]
binaries = []
hiddenimports = [
    '_datetime',
    '_strptime',
    'cachetools',
    'joserfc',
    'joserfc.jwk',
    'joserfc.jwt',
    # Imported only by the Tasshack files
    'locale',
    'queue',
    'random',
    'textwrap',
    'paho.mqtt.client',
    'Crypto.Cipher.ARC4',
    'miio.miioprotocol',
    'cryptography.hazmat.backends',
    'cryptography.hazmat.primitives.asymmetric.rsa',
    'cryptography.hazmat.primitives.asymmetric.padding',
    'cryptography.hazmat.primitives.ciphers',
    'cryptography.hazmat.primitives.padding',
    'cryptography.hazmat.primitives.serialization',
    'cryptography.hazmat.primitives.hashes',
    'PIL.Image',
    'PIL.ImageDraw',
    'PIL.ImageFont',
    'PIL.ImageOps',
    'PIL.ImageFilter',
    'PIL.ImageEnhance',
    'PIL.PngImagePlugin',
]
hiddenimports += collect_submodules('uvicorn') + collect_submodules('dreame_mcp')
datas += collect_data_files('ezdxf')
for package in ('py_mini_racer', 'prefab_ui'):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h
# Versions are read from the package metadata at runtime.
for package in ('dreame-mcp', 'fastmcp', 'mcp', 'prefab-ui', 'python-miio', 'opentelemetry-api', 'email-validator'):
    datas += copy_metadata(package)

a = Analysis(
    ['run_server.py'],
    pathex=['src'],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    excludes=['tkinter', 'pytest', 'matplotlib', 'PyQt5', 'PyQt6', 'PySide6'],
    noarchive=True,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name='dreame-mcp-backend',
    debug=False,
    strip=False,
    upx=False,
    # A console program, so that stdio works for MCP clients. The app starts it without a window.
    console=True,
)
