"""ES: Paquetes de MiraInk para Windows, Linux y macOS con la biblioteca estándar.
EN: Package MiraInk for Windows, Linux and macOS with the standard library.
"""

import argparse
import hashlib
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
MODULE = "mira_cursor"
FILES = (
    "__init__.py",
    "qt.py",
    "canvas.py",
    "dialog.py",
    "extension.py",
    "i18n.py",
    "images.py",
    "presets.py",
    "preset_panel.py",
    "brushes.py",
    "render.py",
    "settings.py",
    "storage.py",
    "transfer.py",
    "file_menu.py",
    "Manual.html",
    "examples/Aurora.png",
    "examples/Pixel.png",
)
PUBLIC = (
    ".gitignore",
    ".gitattributes",
    ".github/dependabot.yml",
    ".github/workflows/test.yml",
    "LICENSE",
    "README.md",
    "README.en.md",
    "requirements-dev.txt",
    "requirements-dev-qt6.txt",
    "pyproject.toml",
    "mira_cursor.action",
    "mira_cursor.desktop",
    *(MODULE + "/" + name for name in FILES),
    "docs/compact.png",
    "docs/compact-en.png",
    "docs/panel.png",
    "docs/panel-en.png",
    "docs/styles.png",
    "docs/MiraInk-demo.mira",
    "tests/__init__.py",
    "tests/test_canvas.py",
    "tests/test_customization.py",
    "tests/test_language.py",
    "tests/test_package.py",
    "tests/test_presets.py",
    "tests/test_render.py",
    "tests/test_responsive.py",
    "tests/test_settings.py",
    "tests/test_storage.py",
    "tests/test_transfer.py",
    "tools/build.py",
)
DEMO_SHA256 = "a3edb22a39aea621890b234144fc7bf0a4389519c07ad2ca4c687ae185507363"


def public_bytes(path):
    """ES: Rechaza archivos redirigidos y copias personales que reemplacen la demostración.
    EN: Reject redirected files and personal backups that replace the demo.
    """
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Expected a regular project file")
    data = path.read_bytes()
    if path.suffix == ".mira" and hashlib.sha256(data).hexdigest() != DEMO_SHA256:
        raise ValueError("The reviewed demo has changed. Check it for private data.")
    if path.suffix not in (".mira", ".png"):
        data = data.replace(b"\r\n", b"\n")
    return data


def check_paths(names):
    """ES: Rechaza rutas absolutas, ambiguas o incompatibles entre los tres sistemas.
    EN: Reject absolute, ambiguous or nonportable paths across the three systems.
    """
    spelling = {}
    for name in names:
        parts = name.removesuffix("/").split("/")
        for index, part in enumerate(parts):
            if (
                not re.fullmatch(r"[A-Za-z0-9_.-]+", part)
                or part.endswith(".")
                or re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])", part.split(".")[0])
            ):
                raise ValueError(f"Nonportable ZIP path: {name!r}")
            prefix = "/".join(parts[: index + 1])
            directory = index < len(parts) - 1 or name.endswith("/")
            if spelling.setdefault(prefix.casefold(), (prefix, directory)) != (prefix, directory):
                raise ValueError(f"Conflicting ZIP path: {name!r}")


def write_package(archive, files):
    """ES: Arma un ZIP reproducible y lo publica sólo si se validaron todos los archivos.
    EN: Build a reproducible ZIP and publish it only after validating every file.
    """
    check_paths(files)
    with TemporaryDirectory(dir=archive.parent) as work:
        temporary = Path(work) / archive.name
        with ZipFile(temporary, "w") as package:
            for name, path in files.items():
                info = ZipInfo(name)
                info.create_system = 3
                info.external_attr = (0o100644 << 16) if path else (0o40755 << 16) | 0x10
                data = public_bytes(path) if path else b""
                # ES: Evita diferencias entre versiones de zlib en distintos sistemas.
                # EN: Avoid differences between zlib versions on different systems.
                package.writestr(info, data, compress_type=ZIP_STORED)
        with ZipFile(temporary) as package:
            if package.testzip() is not None or package.namelist() != list(files):
                raise ValueError("Invalid ZIP contents")
        digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
        checksum = temporary.with_suffix(".zip.sha256")
        checksum.write_bytes(f"{digest}  {archive.name}\n".encode("ascii"))
        temporary.replace(archive)
        checksum.replace(archive.with_suffix(".zip.sha256"))


def manual_layout(files):
    """ES: Ordena los mismos archivos para copiarlos en la carpeta de recursos de Krita.
    EN: Arrange the same files for copying into Krita's resource folder.
    """
    result = {"actions/": None, "pykrita/": None}
    for name, path in files.items():
        folder = "actions" if name.endswith(".action") else "pykrita"
        result[folder + "/" + name] = path
    return result


def build(destination, *, include_source=False, release=False):
    """ES: Genera el ZIP universal y, para una publicación, la copia manual y las fuentes.
    EN: Build the universal ZIP and include manual installation and sources for a release.
    """
    source = ROOT / MODULE
    version = re.search(r'__version__ = "([0-9.]+)"', public_bytes(source / "__init__.py").decode())
    destination.mkdir(exist_ok=True, parents=True)
    archive = destination / f"MiraInk-{version[1]}.zip"
    files = {MODULE + ext: ROOT / (MODULE + ext) for ext in (".desktop", ".action")}
    # ES: El importador de Krita busca una entrada explícita para la carpeta del plugin.
    # EN: Krita's importer expects an explicit entry for the plugin directory.
    files[MODULE + "/"] = None
    files.update({MODULE + "/" + name: source / name for name in FILES})
    files[MODULE + "/LICENSE"] = ROOT / "LICENSE"
    if include_source or release:
        source_archive = archive.with_name(archive.stem + "-source.zip")
        write_package(source_archive, {name: ROOT / name for name in PUBLIC})
    if release:
        write_package(archive.with_name(archive.stem + "-manual.zip"), manual_layout(files))
    write_package(archive, files)
    return archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--source", action="store_true", help="Include a public source ZIP")
    parser.add_argument(
        "--release", action="store_true", help="Build all three ZIPs and their SHA-256 checksums"
    )
    options = parser.parse_args()
    installer = build(options.output, include_source=options.source, release=options.release)
    print("Windows / Linux / macOS:", installer)
    if options.release:
        print("Manual:", installer.with_name(installer.stem + "-manual.zip"))
    if options.source or options.release:
        print("Source:", installer.with_name(installer.stem + "-source.zip"))
