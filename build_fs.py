"""Build script for the project executables.

Builds two standalone executables with PyInstaller:

* ``fs``       - desktop runtime: unified CLI + PySide6 GUI.
* ``fs-tools`` - build-time tooling CLI + GUI (catalog/template database tools).
"""

import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Upper bound for each smoke-test run of a built executable.
SMOKE_TEST_TIMEOUT_SECONDS = 120


def get_fs_hidden_imports() -> list[str]:
    """Get the hidden imports of other packages for the ``fs`` runtime build.

    The modules of this project are all collected from its packages.

    Returns:
        list[str]: Module names to force-include in the build.
    """
    return [
        # Core dependencies
        "numpy",
        "numpy.lib.format",
        "pydantic",
        "pydantic.json_schema",
        "pydantic_settings",
        "httpx",
        "PIL",
        "PIL.ImageGrab",
        # External Rust engines
        "fs_ocr",
        "fs_sav",
        # Item icons of the stockpile images
        "fs_assets",
        "fs_assets._fs_assets",
        # Screenshot capture (window detection + global hotkey)
        "pynput",
        "pynput.keyboard",
        "pywinctl",
        # Google Sheets output handler
        "google.oauth2.credentials",
        "google.auth.transport.requests",
        "google_auth_oauthlib.flow",
        "googleapiclient.discovery",
        "googleapiclient.errors",
        # PySide6 dependencies (for GUI)
        "PySide6",
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
    ]


def get_fs_tools_hidden_imports() -> list[str]:
    """Get the hidden imports of other packages for the ``fs-tools`` tooling build.

    The modules of this project are all collected from its packages.

    Returns:
        list[str]: Module names to force-include in the build.
    """
    return [
        # Core dependencies
        "numpy",
        "numpy.lib.format",
        "pydantic",
        "pydantic.json_schema",
        "pydantic_settings",
        "PIL",
        "typer",
        # PySide6 dependencies (for the tooling GUI)
        "PySide6",
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
        # Rust engine for the catalog and the template database
        "fs_assets",
        "fs_assets._fs_assets",
    ]


def get_unused_qt_modules() -> list[str]:
    """Get PySide6 Qt modules to exclude from every build.

    The GUIs use only ``QtCore``/``QtGui``/``QtWidgets``. These modules are
    never imported and are not transitive dependencies of Widgets, so excluding
    them is safe; it only saves space if PyInstaller's PySide6 hook would
    otherwise over-collect them. Modules that Widgets/Gui *can* pull in
    transitively (Svg, OpenGL, PrintSupport, Network, DBus, Xml) are
    deliberately left in.

    Returns:
        list[str]: ``PySide6.*`` module names to pass to ``--exclude-module``.
    """
    return [
        # Web engine (the 194 MB monster) and friends.
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick",
        "PySide6.QtWebView",
        "PySide6.QtWebChannel",
        "PySide6.QtWebSockets",
        # QML / Quick stack (we are a Widgets app).
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuick3D",
        "PySide6.QtQuickControls2",
        "PySide6.QtQuickWidgets",
        "PySide6.QtQuickTest",
        # 3D.
        "PySide6.Qt3DCore",
        "PySide6.Qt3DAnimation",
        "PySide6.Qt3DExtras",
        "PySide6.Qt3DInput",
        "PySide6.Qt3DLogic",
        "PySide6.Qt3DRender",
        # Multimedia (pulls in libavcodec).
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.QtSpatialAudio",
        # Charts / data visualization / graphs.
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtGraphs",
        "PySide6.QtGraphsWidgets",
        # PDF, designer, help, test tooling.
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtDesigner",
        "PySide6.QtUiTools",
        "PySide6.QtHelp",
        "PySide6.QtTest",
        # Connectivity / sensors / location.
        "PySide6.QtBluetooth",
        "PySide6.QtNfc",
        "PySide6.QtSerialPort",
        "PySide6.QtSerialBus",
        "PySide6.QtPositioning",
        "PySide6.QtSensors",
        "PySide6.QtLocation",
        # Misc unused subsystems.
        "PySide6.QtSql",
        "PySide6.QtScxml",
        "PySide6.QtStateMachine",
        "PySide6.QtRemoteObjects",
        "PySide6.QtTextToSpeech",
        "PySide6.QtHttpServer",
        "PySide6.QtNetworkAuth",
    ]


@dataclass(frozen=True)
class BuildSpec:
    """Definition of a single PyInstaller executable build.

    Attributes:
        name (str): Executable name (PyInstaller ``--name``).
        entry_script (str): Path to the entry script, relative to project root.
        collect_packages (list[str]): Packages to ``--collect-submodules``.
        hidden_imports (list[str]): Modules to force-include via ``--hidden-import``.
        exclude_modules (list[str]): Modules to drop via ``--exclude-module`` (on
            top of the shared dev-tool excludes).
        data_dirs (list[tuple[str, str]]): ``(source, dest)`` data directory pairs,
            with ``source`` relative to project root.
        test_args (list[list[str]]): Argument lists to smoke-test the built exe.
    """

    name: str
    entry_script: str
    collect_packages: list[str]
    hidden_imports: list[str]
    exclude_modules: list[str] = field(default_factory=list)
    data_dirs: list[tuple[str, str]] = field(default_factory=list)
    test_args: list[list[str]] = field(default_factory=list)


def render_spec(project_root: Path, spec: BuildSpec) -> str:
    """Render a PyInstaller ``.spec`` file for a build spec.

    A spec (rather than CLI flags) is required so we can filter the *binaries*
    PyInstaller bundles: ``--exclude-module`` only drops Python wrappers, leaving
    the Qt shared libraries (Qt6Qml/Quick/Pdf/ShaderTools, the QML plugin tree
    and Qt's own translations) that a QWidgets app never uses. Those are stripped
    here; platform/style/imageformat plugins and Qt6Core/Gui/Widgets are kept.

    Args:
        project_root (Path): Path to the project root directory.
        spec (BuildSpec): The executable build definition.

    Returns:
        str: The contents of the ``.spec`` file.
    """
    entry = (project_root / spec.entry_script).as_posix()
    datas = [((project_root / src).as_posix(), dst) for src, dst in spec.data_dirs]
    excludes = ["pytest", "mypy", "ruff", "pre_commit", *spec.exclude_modules]
    hidden = list(spec.hidden_imports)
    collect = list(spec.collect_packages)

    # chr(92) is a backslash; using it avoids backslash escaping inside this
    # template while still normalising Windows TOC paths to forward slashes.
    return f"""# -*- mode: python ; coding: utf-8 -*-
# Auto-generated by build_fs.py. Do not edit by hand; regenerate via build_fs.py.
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = {hidden!r}
for _pkg in {collect!r}:
    hiddenimports += collect_submodules(_pkg)

a = Analysis(
    [{entry!r}],
    pathex=[],
    binaries=[],
    datas={datas!r},
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes={excludes!r},
    noarchive=False,
)

# Strip Qt subsystems a QWidgets app never uses (QML/Quick/Pdf/ShaderTools
# shared libs, the QML plugin tree, the qmltooling plugins and Qt's bundled
# translations). PyInstaller's PySide6 hook collects these regardless.
_DROP_DLL = ("qt6qml", "qt6quick", "qt6pdf", "qt6shadertools")


def _keep(entry):
    dest = entry[0].lower().replace(chr(92), "/")
    base = dest.rsplit("/", 1)[-1]
    if base.startswith(_DROP_DLL):
        return False
    if "pyside6/qml/" in dest:
        return False
    if "plugins/qmltooling" in dest:
        return False
    if "pyside6/translations/" in dest:
        return False
    return True


a.binaries = [e for e in a.binaries if _keep(e)]
a.datas = [e for e in a.datas if _keep(e)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name={spec.name!r},
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
)
"""


def build_executable(project_root: Path, spec: BuildSpec) -> bool:
    """Build a standalone executable from a build spec.

    Args:
        project_root (Path): Path to the project root directory.
        spec (BuildSpec): The executable build definition.

    Returns:
        bool: True if the build succeeded and smoke tests passed, False otherwise.
    """
    print("=" * 50)
    print(f"Building Executable ({spec.name}.exe)")
    print("=" * 50)
    print()

    spec_path = project_root / f"{spec.name}.spec"
    spec_path.write_text(render_spec(project_root, spec), encoding="utf-8")
    print(f"Wrote {spec_path.name} ({len(spec.hidden_imports)} hidden imports)")

    # Build from the generated spec. --clean drops stale caches; --noconfirm
    # overwrites dist/ without prompting.
    cmd = ["pyinstaller", "--noconfirm", "--clean", str(spec_path)]

    try:
        subprocess.run(cmd, cwd=project_root, check=True)
    except subprocess.CalledProcessError as e:
        print(f"[FAIL] Build failed: {e}")
        return False

    exe_path = project_root / "dist" / f"{spec.name}.exe"
    if not exe_path.exists():
        print("[FAIL] Executable not found after build")
        return False

    size_mb = exe_path.stat().st_size / (1024 * 1024)
    print("\n[OK] Build successful!")
    print(f"  Executable: {exe_path}")
    print(f"  Size: {size_mb:.1f} MB")

    # Smoke-test the executable.
    print("\n  Testing executable...")
    return all(smoke_test(exe_path=exe_path, args=args) for args in spec.test_args)


def smoke_test(exe_path: Path, args: list[str]) -> bool:
    """Run the built executable once and check that it exits cleanly.

    A windowed executable that crashes on startup shows a blocking error
    dialog instead of exiting, so the run is bounded by a timeout.

    Args:
        exe_path (Path): Path to the built executable.
        args (list[str]): Arguments to pass to the executable.

    Returns:
        bool: True if the executable exited with code 0 within the timeout.
    """
    label = " ".join(args) or "(no args)"
    print(f"  Running '{label}'...", flush=True)
    try:
        result = subprocess.run(
            [str(exe_path), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=SMOKE_TEST_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        print(
            f"  [FAIL] '{label}' did not exit within {SMOKE_TEST_TIMEOUT_SECONDS}s "
            "(likely a startup crash blocked on an error dialog)",
            flush=True,
        )
        return False

    if result.returncode == 0:
        print(f"  [OK] '{label}' works", flush=True)
        return True

    print(f"  [FAIL] '{label}' failed with exit code {result.returncode}")
    print(f"  stdout:\n{result.stdout}")
    print(f"  stderr:\n{result.stderr}", flush=True)
    return False


def get_build_specs() -> list[BuildSpec]:
    """Get the build specs for every executable produced by this script.

    Returns:
        list[BuildSpec]: The ``fs`` and ``fs-tools`` executable build specs.
    """
    return [
        BuildSpec(
            name="fs",
            entry_script="foxhole_stockpiles/__main__.py",
            collect_packages=["foxhole_stockpiles"],
            hidden_imports=get_fs_hidden_imports(),
            exclude_modules=get_unused_qt_modules(),
            data_dirs=[
                (
                    os.path.join("foxhole_stockpiles", "i18n", "translations"),
                    os.path.join("foxhole_stockpiles", "i18n", "translations"),
                ),
            ],
            test_args=[["--help"], ["scan", "--help"]],
        ),
        BuildSpec(
            name="fs-tools",
            # fs_tools/cli.py runs main() under `if __name__ == "__main__"`.
            entry_script=os.path.join("fs_tools", "cli.py"),
            collect_packages=["fs_tools", "foxhole_stockpiles"],
            hidden_imports=get_fs_tools_hidden_imports(),
            # The tooling reuses foxhole_stockpiles' settings/i18n/models, but
            # --collect-submodules also drags in the runtime-only handlers and
            # services (Google Sheets, screenshot capture). The tooling never
            # imports those, so drop their heavy dependencies. fs_sav stays:
            # core.utils and models.stockpile import it, and the tooling uses both.
            # fs_tools.tests lives inside the package, so collect-submodules
            # would bundle the test suite too.
            exclude_modules=[
                "fs_tools.tests",
                "google",
                "google_auth_oauthlib",
                "googleapiclient",
                "pywinctl",
                "pynput",
                "httpx",
                "pytesseract",
                *get_unused_qt_modules(),
            ],
            data_dirs=[
                (
                    os.path.join("fs_tools", "i18n", "translations"),
                    os.path.join("fs_tools", "i18n", "translations"),
                ),
            ],
            test_args=[["--help"], ["visualize", "--help"]],
        ),
    ]


def main() -> None:
    """Build every project executable and print a summary."""
    project_root = Path(__file__).parent

    print("Building Foxhole Stockpiles Executables")
    print("=" * 50)
    print()

    specs = get_build_specs()
    results: dict[str, bool] = {}

    try:
        for spec in specs:
            results[spec.name] = build_executable(project_root, spec)
            print()
    except FileNotFoundError:
        print("[FAIL] PyInstaller not found. Install with: pip install pyinstaller")
        sys.exit(1)

    print("=" * 50)
    print("Build Summary")
    print("=" * 50)
    for name, success in results.items():
        print(f"{name}.exe: {'[OK] Success' if success else '[FAIL] Failed'}")

    if all(results.values()):
        print("\nBuild completed successfully!")
        print("\nExecutables in dist/:")
        print("  - fs.exe:       Unified CLI/GUI runtime")
        print("                  Run without args for GUI, with command for CLI")
        print("  - fs-tools.exe: Catalog/template database tooling")
        print("                  Run without args for GUI, with command for CLI")
    else:
        print("\nBuild failed. Check output above for details.")
        sys.exit(1)


if __name__ == "__main__":
    main()
