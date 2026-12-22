# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for RespectASO native macOS app.

Build with:
    pyinstaller desktop/RespectASO.spec --noconfirm
"""

import os
from pathlib import Path
from PyInstaller.utils.hooks import copy_metadata

block_cipher = None

BASE_DIR = Path(os.getcwd())

# Read VERSION from core/settings.py so Info.plist stays in sync
import re
_settings_text = (BASE_DIR / "core" / "settings.py").read_text()
_version_match = re.search(r'^VERSION\s*=\s*["\']([^"\']+)["\']', _settings_text, re.MULTILINE)
VERSION = _version_match.group(1) if _version_match else "0.0.0"

# The open-source edition has no aso_pro, licensing or MCP server: its build
# leaves their files out. Pro's build still stops on any missing file.
PRO = (BASE_DIR / "aso_pro" / "__init__.py").exists()

# Packages only Pro installs: the AI providers' SDKs and the MCP server.
PRO_IMPORTS = ["openai", "anthropic", "google.genai", "httpx2", "fastmcp", "mcp"]

shared_datas = [
    # Django templates
    (str(BASE_DIR / "aso" / "templates"), "aso/templates"),
    # Static assets
    (str(BASE_DIR / "static"), "static"),
    (str(BASE_DIR / "staticfiles"), "staticfiles"),
    # Django template tags
    (str(BASE_DIR / "aso" / "templatetags"), "aso/templatetags"),
    # Django migrations
    (str(BASE_DIR / "aso" / "migrations"), "aso/migrations"),
    # Core files
    (str(BASE_DIR / "core"), "core"),
]
if PRO:
    shared_datas += [
        (str(BASE_DIR / "aso_pro" / "templates"), "aso_pro/templates"),
        (str(BASE_DIR / "aso_pro" / "migrations"), "aso_pro/migrations"),
        # Licensing — Ed25519 public key must be alongside validator.py
        (str(BASE_DIR / "licensing" / "public_key.pem"), "licensing"),
    ] + copy_metadata("fastmcp")

# Our own packages go in whole, found by walking their files rather than
# listed by hand. Django reaches some modules only through dotted strings in
# settings and urls (handler404, CSRF_FAILURE_VIEW, middleware, context
# processors), which PyInstaller cannot follow, and a hand list misses every
# new file: the first 2.28.0 build left out aso.error_views, so every 404
# crashed. (PyInstaller's collect_submodules cannot import our packages from
# here and quietly returns nothing, so the walk is ours.) Tests stay out;
# migrations ship as source files through shared_datas. After analysis the
# build stops if any of these modules did not make it into the bundle.
# desktop is ours too, but only the Mac app's window process uses it: it
# goes into the GUI analysis alone (GUI_ONLY_MODULES), never the MCP binary.
FIRST_PARTY = ["core", "aso", "aso_pro", "licensing", "llm_providers", "desktop"]


def _is_shipped(name):
    parts = name.split(".")
    return not any(
        part in ("tests", "migrations") or part.startswith("test_") for part in parts
    )


def _own_modules(package):
    # The public repo has no aso_pro, licensing or llm_providers.
    root = BASE_DIR / package
    if not (root / "__init__.py").exists():
        return []
    modules = []
    for path in sorted(root.rglob("*.py")):
        if not (path.parent / "__init__.py").exists():
            continue
        parts = path.relative_to(BASE_DIR).with_suffix("").parts
        if parts[-1] == "__init__":
            parts = parts[:-1]
        name = ".".join(parts)
        if _is_shipped(name):
            modules.append(name)
    return modules


OWN_MODULES = [
    module for package in FIRST_PARTY if package != "desktop" for module in _own_modules(package)
]


def _require_modules(analysis, names, what):
    bundled = {name for name, *_ in analysis.pure}
    missing = sorted(set(names) - bundled)
    if missing:
        raise SystemExit(f"{what} missing from the bundle: " + ", ".join(missing))


def _require_own_modules(analysis):
    _require_modules(analysis, OWN_MODULES, "Modules of ours")


# The Mac app's native side and the macOS frameworks it imports lazily
# (desktop/mac_integration.py): the menu bar, the login item, notifications.
# GUI only: the MCP binary never shows a window. desktop/main.py imports
# mac_integration inside main(), so it is listed here and checked after
# analysis like our own modules.
GUI_ONLY_MODULES = [
    "desktop",
    "desktop.mac_integration",
    "desktop.native_chrome",
    "Quartz",
    "ServiceManagement",
    "UserNotifications",
]


shared_hiddenimports = [
        # Django core
        "django",
        "django.contrib.admin",
        "django.contrib.auth",
        "django.contrib.contenttypes",
        "django.contrib.sessions",
        "django.contrib.messages",
        "django.contrib.staticfiles",
        "django.template.backends.django",
        "whitenoise",
        "whitenoise.middleware",
        "dotenv",
        "certifi",
        "jwt",
        "cryptography",
        "cryptography.hazmat.primitives.asymmetric.ed25519",
        "cryptography.hazmat.primitives.serialization",
    ] + (PRO_IMPORTS if PRO else []) + OWN_MODULES

a = Analysis(
    [str(BASE_DIR / "desktop" / "main.py")],
    pathex=[str(BASE_DIR)],
    binaries=[],
    datas=shared_datas,
    hiddenimports=shared_hiddenimports + GUI_ONLY_MODULES,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

_require_own_modules(a)
_require_modules(a, GUI_ONLY_MODULES, "Mac app modules")

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RespectASO",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=str(BASE_DIR / "desktop" / "entitlements.plist"),
)

# --- MCP CLI binary (no GUI, stdio transport) ---
# The MCP server is Pro: the open-source edition has no desktop/mcp_entry.py
# (scripts/sync_to_public.py leaves it out), so its build makes the app alone.
HAS_MCP = (BASE_DIR / "desktop" / "mcp_entry.py").is_file()

if HAS_MCP:
    mcp_a = Analysis(
        [str(BASE_DIR / "desktop" / "mcp_entry.py")],
        pathex=[str(BASE_DIR)],
        binaries=[],
        datas=shared_datas,
        hiddenimports=shared_hiddenimports,
        hookspath=[],
        hooksconfig={},
        runtime_hooks=[],
        excludes=["pywebview"],     # MCP binary does not need the GUI toolkit
        win_no_prefer_redirects=False,
        win_private_assemblies=False,
        cipher=block_cipher,
        noarchive=False,
    )

    _require_own_modules(mcp_a)

    # De-duplicate shared binaries/datas between GUI and MCP analyses
    for d in a.datas:
        if d not in mcp_a.datas:
            mcp_a.datas.append(d)
    MERGE((a, "RespectASO", "RespectASO"), (mcp_a, "respectaso-mcp", "respectaso-mcp"))

    mcp_pyz = PYZ(mcp_a.pure, mcp_a.zipped_data, cipher=block_cipher)

    mcp_exe = EXE(
        mcp_pyz,
        mcp_a.scripts,
        [],
        exclude_binaries=True,
        name="respectaso-mcp",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=True,
        console=True,                # CLI binary — needs console for stdio
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=str(BASE_DIR / "desktop" / "entitlements.plist"),
    )

collected = [exe, a.binaries, a.zipfiles, a.datas]
if HAS_MCP:
    collected = [exe, mcp_exe, a.binaries, mcp_a.binaries, a.zipfiles, mcp_a.zipfiles, a.datas, mcp_a.datas]

coll = COLLECT(
    *collected,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="RespectASO",
)

app = BUNDLE(
    coll,
    name="RespectASO.app",
    icon=str(BASE_DIR / "desktop" / "assets" / "RespectASO.icns"),
    bundle_identifier="com.respectlytics.respectaso",
    info_plist={
        "CFBundleName": "RespectASO",
        "CFBundleDisplayName": "RespectASO",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "CFBundleIdentifier": "com.respectlytics.respectaso",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "12.0",
        "NSAppTransportSecurity": {
            "NSAllowsLocalNetworking": True,
        },
    },
)
