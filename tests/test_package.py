import configparser
import hashlib
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

from mira_cursor import __version__
from mira_cursor.presets import SLOTS
from tools.build import FILES, MODULE, PUBLIC, ROOT, build, check_paths, public_bytes, write_package


class PackageTests(unittest.TestCase):
    def test_release_contents_and_checksums(self):
        """ES: Verifica las tres descargas y sus sumas en una ruta con espacios y tildes.
        EN: Verify all three downloads and checksums in a path with spaces and accents.
        """
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "Versión pública"
            installer = build(target, release=True)
            expected = {
                installer.stem + suffix for suffix in (".zip", "-manual.zip", "-source.zip")
            }
            self.assertEqual(
                {p.name for p in target.iterdir()}, expected | {p + ".sha256" for p in expected}
            )
            for name in expected:
                path = target / name
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertEqual(
                    (target / (name + ".sha256")).read_bytes(),
                    f"{digest}  {name}\n".encode("ascii"),
                )
                with ZipFile(path) as archive:
                    self.assertIsNone(archive.testzip())
                    for entry in archive.infolist():
                        self.assertNotIn("\\", entry.filename)
                        self.assertEqual(
                            entry.external_attr >> 16, 0o40755 if entry.is_dir() else 0o100644
                        )
                        self.assertNotIn(
                            Path(entry.filename).suffix.lower(),
                            {".exe", ".dll", ".dylib", ".so", ".pyc", ".pyd"},
                        )

    def test_manual_layout_on_desktop_platforms(self):
        """ES: Simula las tres carpetas de recursos y verifica los atajos y los datos previos.
        EN: Simulate all three resource folders and check shortcuts and existing data.
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            installer = build(root, release=True)
            manual = root / (installer.stem + "-manual.zip")
            with ZipFile(installer) as automatic:
                expected = {
                    ("actions/" if name.endswith(".action") else "pykrita/") + name: automatic.read(
                        name
                    )
                    for name in automatic.namelist()
                    if not name.endswith("/")
                }
            with ZipFile(manual) as archive:
                self.assertEqual(
                    {i.filename for i in archive.infolist() if not i.is_dir()}, set(expected)
                )
                self.assertIn("actions/mira_cursor.action", expected)
                self.assertIn("pykrita/mira_cursor.desktop", expected)
                self.assertIn("pykrita/mira_cursor/__init__.py", expected)
                for profile in (
                    "AppData/Roaming/krita",
                    ".local/share/krita",
                    "Library/Application Support/Krita",
                ):
                    with self.subTest(profile=profile):
                        resources = root / profile
                        private = resources / "mira_cursor_data/config.json"
                        private.parent.mkdir(parents=True)
                        private.write_bytes(b"keep")
                        archive.extractall(resources)
                        self.assertEqual(private.read_bytes(), b"keep")
                        for name, data in expected.items():
                            self.assertEqual((resources / name).read_bytes(), data)

    def test_portable_paths(self):
        """ES: Rechaza rutas que fallan o se superponen en sistemas con reglas diferentes.
        EN: Reject paths that fail or overlap on filesystems with different rules.
        """
        for names in (
            ["../outside"],
            ["/root"],
            ["C:/test.py"],
            ["a\\b.py"],
            ["aux.txt"],
            ["lpt1"],
            ["a//b"],
            ["dir./x"],
            ["FILE.py", "file.py"],
            ["A/b.py", "a/c.py"],
            ["a", "a/b.py"],
        ):
            with self.subTest(names=names), self.assertRaises(ValueError):
                check_paths(names)

    def test_cross_platform_line_endings(self):
        """ES: Obtiene el mismo ZIP con saltos de línea de Windows y Unix sin tocar los PNG.
        EN: Produce the same ZIP for Windows and Unix line endings while leaving PNGs intact.
        """
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            script = folder / "example.py"
            image = folder / "cursor.png"
            image.write_bytes(b"\x89PNG\r\n\x1a\n")
            target = folder / "test.zip"
            sources = {script.name: script, image.name: image}
            script.write_bytes(b"x=1\r\n")
            write_package(target, sources)
            first = target.read_bytes()
            script.write_bytes(b"x=1\n")
            write_package(target, sources)
            self.assertEqual(first, target.read_bytes())
            with ZipFile(target) as archive:
                self.assertEqual(archive.read(image.name), image.read_bytes())

    def test_public_files_agree_with_gitignore(self):
        """ES: Verifica que Git y el ZIP permitan exactamente las mismas rutas públicas.
        EN: Verify that Git and the ZIP allow the exact same public paths.
        """
        rules = [
            line
            for line in (ROOT / ".gitignore").read_text("utf8").splitlines()
            if line and not line.startswith("#")
        ]
        self.assertEqual(rules[0], "*")
        expected = {"!/" + name for name in PUBLIC}
        for name in PUBLIC:
            for parent in Path(name).parents:
                if parent != Path("."):
                    expected.add("!/" + parent.as_posix() + "/")
        self.assertCountEqual(rules[1:], expected)

    def test_public_archive_and_readme_links(self):
        """ES: Limita los Markdown a las dos guías y comprueba sus enlaces en el ZIP.
        EN: Limit Markdown to the two guides and check their links in the ZIP.
        """
        with tempfile.TemporaryDirectory() as tmp:
            installer = build(Path(tmp), include_source=True)
            source = installer.with_name(installer.stem + "-source.zip")
            with ZipFile(source) as archive:
                self.assertIsNone(archive.testzip())
                self.assertCountEqual(archive.namelist(), PUBLIC)
                guides = {p for p in archive.namelist() if p.lower().endswith(".md")}
                self.assertEqual(guides, {"README.md", "README.en.md"})
                for guide in guides:
                    body = archive.read(guide).decode()
                    self.assertIn(installer.name, body)
                    anchors = re.findall(r'<a id="([^"]+)"', body)
                    self.assertEqual(len(anchors), len(set(anchors)))
                    links = re.findall(r"\]\(([^)]+)\)", body)
                    links.extend(re.findall(r'(?:src|href)="([^"]+)"', body))
                    for link in links:
                        if link.startswith("#"):
                            self.assertIn(link[1:], anchors)
                        elif not link.startswith("https://"):
                            self.assertIn(link.split("#")[0], archive.namelist())

    def test_release_identity(self):
        """ES: Verifica el nombre público y conserva los identificadores de los atajos.
        EN: Check the display name and preserve keyboard shortcut identifiers.
        """
        with tempfile.TemporaryDirectory() as tmp:
            archive = build(Path(tmp), release=True)
            self.assertEqual(archive.name, f"MiraInk-{__version__}.zip")
            with ZipFile(archive) as package:
                entry = configparser.ConfigParser()
                entry.read_string(package.read("mira_cursor.desktop").decode())
                self.assertEqual(entry["Desktop Entry"]["Name"], "MiraInk")
                self.assertEqual(entry["Desktop Entry"]["X-KDE-Library"], "mira_cursor")
                manual = package.read("mira_cursor/Manual.html").decode()
                self.assertIn(f"MiraInk {__version__}", manual)
                xml = ET.fromstring(package.read("mira_cursor.action"))
                for caption in xml.iter("text"):
                    self.assertTrue(caption.text.startswith("MiraInk"))
                commands = {
                    "settings",
                    "toggle",
                    "next",
                    "preset_next",
                    "preset_previous",
                    "preset_auto",
                }
                commands.update(f"slot_{slot}" for slot in SLOTS)
                self.assertSetEqual(
                    {action.attrib["name"] for action in xml.iter("Action")},
                    {"mira_cursor_" + command for command in commands},
                )

    def test_public_guides(self):
        """ES: Evita publicar rutas locales, correos, perfiles o imágenes remotas en las guías.
        EN: Keep local paths, emails, profile links and remote images out of the guides.
        """
        for guide in ("README.md", "README.en.md"):
            body = (ROOT / guide).read_text(encoding="utf-8")
            self.assertNotRegex(body, r"(?i)(?:\b[a-z]:[\\/]|/Users/|/home/|file://|\S+@\S+\.\w+)")
            self.assertNotRegex(body, r"(?i)https?://(?:www\.)?github\.com/[^/]+/")
            self.assertNotRegex(body, r'(?i)(?:!\[[^\]]*\]\(|<img[^>]*src=")(?:https?:)?//')

    def test_demo_cannot_be_replaced_with_private_data(self):
        """ES: Impide incluir una copia de seguridad que use el nombre de la demostración.
        EN: Prevent including a personal backup under the demo filename.
        """
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "MiraInk-demo.mira"
            path.write_bytes(b'{"type":"backup"}')
            with self.assertRaises(ValueError):
                public_bytes(path)

    def test_import_layout_and_reproducibility(self):
        """ES: Compara dos compilaciones y valida el registro del complemento, el manual y los atajos.
        EN: Compare two builds and verify plugin registration, the manual and shortcuts.
        """
        with tempfile.TemporaryDirectory() as tmp:
            archive = build(Path(tmp))
            original = archive.read_bytes()
            self.assertEqual(build(Path(tmp)).read_bytes(), original)
            with ZipFile(archive) as z:
                self.assertIsNone(z.testzip())
                ini = configparser.ConfigParser()
                ini.read_string(z.read(MODULE + ".desktop").decode())
                section = ini["Desktop Entry"]
                self.assertEqual(section["X-KDE-Library"], MODULE)
                self.assertTrue(z.getinfo(MODULE + "/").is_dir())
                for path in ("__init__.py", section["X-Krita-Manual"], "LICENSE"):
                    self.assertIn(MODULE + "/" + path, z.namelist())
                self.assertEqual(len(z.namelist()), len(FILES) + 4)
                xml = ET.fromstring(z.read(MODULE + ".action"))
                actions = [a.attrib["name"] for a in xml.iter("Action")]
                self.assertEqual(len(actions), len(set(actions)))
                slots = {f"mira_cursor_slot_{i}" for i in SLOTS}
                self.assertTrue(slots.issubset(actions))
                self.assertEqual(len(actions), 6 + len(SLOTS))
                source = (ROOT / MODULE / "extension.py").read_text("utf8")
                for name in set(actions) - slots:
                    self.assertIn('"' + name + '"', source)
