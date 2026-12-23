<h1 align="center"><img src="mira_cursor/examples/Pixel.png" width="36" alt=""> MiraInk <sup>0.9</sup></h1>

<p align="center"><strong>Custom crosshairs and image cursors for Krita brushes</strong><br>
Krita 5.3 and 6 · Windows, Linux and macOS · English and Spanish</p>

<p align="center"><a href="README.md">Español</a> · <strong>English</strong></p>

![Eleven MiraInk reticles and the Pixel image cursor on light and dark backgrounds](docs/styles.png)

**MiraInk** marks the starting point of each stroke with a high-contrast reticle or a PNG image. Save multiple cursors, assign one to each brush and switch between them with the keyboard. Changing the cursor size leaves the brush size unchanged.

**Quick links**　 [Install](#install) · [Designs](#designs) · [PNG images](#images) · [Brushes](#brushes) · [Shortcuts](#shortcuts) · [Sharing and backups](#files) · [Help](#help)

---

<a id="install"></a>
## 📦 Installation

1. Download **`MiraInk-0.9.zip`** from **Releases** in this repository. The same ZIP works on all three platforms. Leave it compressed.
2. In Krita, choose **Tools → Scripts → Import Python Plugin…**, select the ZIP and restart Krita.
3. Open **Settings → Configure Krita → Python Plugin Manager**, enable **MiraInk** and restart Krita. On macOS, look for preferences in the **Krita** menu.
4. Open a document, press <kbd>B</kbd> and move the pointer over the canvas. To customize the cursor, open **Tools → Scripts → MiraInk…**.

MiraInk uses the Qt version bundled with Krita. You need a desktop installation with the Python Plugin Manager. If the ZIP is not available yet, you can [build it from source](#source).

> [!TIP]
> **Upgrading an existing installation?** [Create a backup](#files) first. Allow Krita to replace the plugin when importing the ZIP. MiraInk keeps the same configuration and shortcut identifiers and reads earlier `.mira` files.

<details>
<summary><b>Manual installation and resource folders</b></summary>

Use `MiraInk-0.9-manual.zip` if the importer fails or shortcuts are missing. Open **Settings → Manage Resources → Open Resource Folder**, then close Krita. Use the folder Krita opened if it differs from the usual locations below.

| System | Resource folder |
| --- | --- |
| Windows | `%APPDATA%\krita\` |
| Linux | `~/.local/share/krita/` |
| macOS | `~/Library/Application Support/Krita/` |

Extract the manual ZIP into a separate folder. Copy the three items below into the resource folder, keeping other files in `actions` and `pykrita` intact.

```text
actions/mira_cursor.action
pykrita/mira_cursor.desktop
pykrita/mira_cursor/
```

Reopen Krita and follow step 3. The internal `mira_cursor` names keep existing installations compatible.

[Krita's installation guide](https://docs.krita.org/en/user_manual/python_scripting/install_custom_python_plugin.html) · [Resource folders](https://docs.krita.org/en/reference_manual/resource_management.html)

</details>

---

<a id="designs"></a>
## 🎯 Designs and visibility

Pick a shape and hover over the preview to try it on light and dark backgrounds. Click **Save** to apply your changes. Each design remembers its settings. **Reset this design** affects only the selected shape.

![MiraInk showing the Details cursor, a yellow seven-pointed star](docs/panel-en.png)

| For this effect | Try these settings |
| --- | --- |
| A Counter-Strike-style crosshair | Choose **Cross**, set the color to `#9DFF27`, size to 41 px, thickness to 3 px and gap to 5 px. Turn off **Center dot** to leave the center clear. |
| More contrast on busy backgrounds | Turn on **Outline**. The border adjusts to the cursor color. |
| An open center for inking | Choose **Ring**, reduce the thickness and adjust **Segments** to create gaps between arcs. |

**Color and size.** Choose one of 36 swatches, open **Choose…** or paste a HEX or RGB value such as `#FF479B`, `0CF` or `rgb(157, 255, 39)`. The size ranges from 17 to 95 px in odd steps to keep the center on a single pixel.

<details>
<summary><b>Controls for each shape</b></summary>

| Design | Shape controls |
| --- | --- |
| Cross | Gap, round tips and the option to hide the top arm. |
| Ring | Segments, arc length and rotation when split into multiple arcs. |
| Target | Inner ring radius and the gap between the four marks. |
| Diamond | Width and rotation. At 100% width, rotate it 45° for a square. |
| Corners | Arm length and spacing. |
| Star | 3 to 12 points and inner radius. |
| Chevron | Angle and orientation. |
| Arrows | Width and distance from the center. |
| Rays | Number of arms and center gap. |
| Polygon | 3 to 12 sides. |
| Orbit | Number of dots and thickness. |

</details>

**Language.** In the upper right, choose **English**, **Español** or **Auto**. Auto uses Spanish when Qt is set to Spanish and English otherwise. Click **Save** to remember the choice on this computer.

---

<a id="images"></a>
## 🖼️ Multiple PNG cursors

1. Next to **Configuration**, choose **New from PNG…**. In narrow windows, look for **+ PNG…**.
2. Pick `Aurora.png`, `Pixel.png` or a static PNG up to **1024 × 1024 px and 2 MiB**. Name the cursor.
3. Adjust size and opacity. The white dot marks the painting point. Move it with **Tip X** and **Tip Y** to line it up with the tip of the image.
4. Click **Save**. To add another cursor later, repeat these steps. Both appear under **Configuration** with their own names, thumbnails and settings.

| Action | Result |
| --- | --- |
| **New from PNG…** | Creates a separate cursor and keeps the previous one. |
| **Replace PNG…** | Changes the image in the current configuration and centers the tip. |
| **Remove** | Clears the thumbnail from this configuration when you save. |

MiraInk stores a copy up to 128 × 128 px. You can move the original file after saving.

<details>
<summary><b>See the compact panel with an image cursor</b></summary>

![Compact panel showing Pixel, the + PNG button and the tip controls](docs/compact-en.png)

In narrow windows, **Design** lists all shapes. **Save as…** becomes **Copy…**, **More** contains rename and delete, and **File** opens the import and export menu.

</details>

---

<a id="brushes"></a>
## 🖌️ A cursor for each brush

**Configuration** selects the cursor to edit. **Current brush** selects the one to activate automatically whenever you use that brush.

1. Choose **Cross**, adjust the settings, click **Save as…** and name it *Sketch*.
2. Make the cross smaller and choose **Save as…** again. Name the new version *Ink*.
3. With the sketching brush active, select **Current brush → Always use · Sketch** and save.
4. Return to the canvas, select the inking brush and repeat the previous step with *Ink*.

Multiple brushes can share a configuration. Editing it updates all linked brushes. Renaming it preserves the assignments. Select **Unassigned** to return the brush to **General**.

<a id="shortcuts"></a>
## ⌨️ Keyboard shortcuts

| Key or action | Function |
| --- | --- |
| <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Page Down</kbd> | Next named configuration. |
| <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Page Up</kbd> | Previous named configuration. |
| **Slot 1** through **Slot 10** | Open a configuration with a shortcut you assign. |
| **Use brush assignment** | Restore the automatic brush assignment. |
| **Next style** | Cycle through General's designs. Skips Image when no PNG is loaded. |
| **Enable** | Switch between MiraInk and the regular Krita cursor. |

Search for **MiraInk** under **Configure Krita → Keyboard Shortcuts** to bind keys. A new configuration gets the first free slot. You can cycle through all named configurations in creation order, including those without a slot. A temporary selection lasts until you switch brushes or restore the automatic assignment.

On macOS, try <kbd>⌘</kbd> + <kbd>⌥</kbd> with <kbd>Page Down</kbd> or <kbd>Page Up</kbd>. You can choose different keys in Krita.

---

<a id="files"></a>
## 📁 Sharing and backups

Open **Import / export** or **File** in the compact panel. To try an import, download the [sample collection](docs/MiraInk-demo.mira) with *Kiwi*, *Laguna*, *Nova* and *Aurora*. Choose **Import file…**, review the cursors and click **Save**.

| Option | Contents of the `.mira` file |
| --- | --- |
| **Export current cursor…** | The visible design and its image, if applicable. |
| **Export all named cursors…** | The active design of every named configuration. |
| **Create backup…** | General, all configurations and thumbnails, brush assignments and numbered slots. |

Exports include pending edits and keep the names you chose. Importing shared cursors adds them to your collection and numbers duplicate names. Your assignments and slots stay in place.

> [!IMPORTANT]
> The `.mira` format is unencrypted. Review names and images before sharing an export. Keep full backups private because they can include brush details and hidden images.

### Moving to a new computer

Create a backup, install MiraInk and your brushes on the new computer, then choose **Import file…**. Confirming a restore replaces the entire draft, including pending edits. Review the result before clicking **Save**. Choose **Cancel** and discard the edits to abandon the restore.

Set your language and keyboard combinations on each computer. Each file and the resulting collection must fit within **32 MiB**.

---

<a id="help"></a>
## 🛠️ Troubleshooting

| Symptom | What to check |
| --- | --- |
| Missing panel or shortcuts | Enable MiraInk, restart Krita and check for `mira_cursor.action` under `actions/`. |
| Missing **Current brush** row | Open a document and choose a brush. If the brush name or filename changed, reassign it. |
| A second circle appears | Check the brush outline in Krita's cursor preferences. |
| The cursor disappears with Ctrl, Shift or Space | MiraInk pauses while you pick a color, resize the brush or pan the canvas. |
| A cross appears instead of the PNG | Crop transparent margins or increase the cursor size. |
| **Save** is disabled | Correct the HEX or RGB value and check for a read-only warning. |

<details>
<summary><b>Recovering settings and uninstalling</b></summary>

If saving fails, leave the panel open, check permissions and free disk space, then retry. If another instance has already changed the settings, note your pending edits and restart Krita.

Look for `mira_cursor_data` in the resource folder. Before changing these files, close Krita and copy the entire folder to a safe location.

- `config.json` holds your latest settings. `config.previous.json` holds the previous version.
- If the plugin recovered a previous version, review it before saving. The damaged original is preserved as `config.damaged-….json` if still present.
- In read-only mode, check permissions and the plugin version. Restore a valid copy as `config.json` if needed. If both copies are damaged, use an external backup.

To uninstall, disable MiraInk, close Krita and remove only the three items listed under manual installation. Your data folder remains available for future use.

</details>

When reporting a problem, include the Krita version, operating system, steps to reproduce and actual result. Leave out personal paths, backups and private artwork.

<a id="source"></a>
## 🧰 Packaging and tests

<details>
<summary><b>Build ZIPs and verify downloads</b></summary>

Open a terminal in the source folder. Packaging uses the Python 3.9 or later standard library.

| System | Build all three ZIPs | Verify the installer from `dist/` |
| --- | --- | --- |
| Windows · PowerShell | `python tools/build.py --release` | `Get-FileHash .\MiraInk-0.9.zip -Algorithm SHA256` |
| Linux | `python3 tools/build.py --release` | `sha256sum -c MiraInk-0.9.zip.sha256` |
| macOS | `python3 tools/build.py --release` | `shasum -a 256 -c MiraInk-0.9.zip.sha256` |

On Windows, compare the hash with the matching `.sha256` file. The `MiraInk-0.9-source.zip` package contains the source and tests.

</details>

<details>
<summary><b>Test PyQt5 and PyQt6 separately</b></summary>

Use one virtual environment per Qt version. Install the dependencies with `python -m pip install -r requirements-dev.txt` for PyQt5 and `python -m pip install -r requirements-dev-qt6.txt` for PyQt6. In each environment, run `python -X faulthandler -m unittest discover -v`.

GitHub Actions uses Python 3.13 on Windows, Linux and macOS with Intel and Apple Silicon. On Ubuntu 24.04, PyQt6 also needs `libegl1` and `libxkbcommon0`. After tests pass for a push or manual run, the workflow produces the **MiraInk-universal** artifact. Extract it to find the ZIP for Krita.

</details>

---

[GPL-3.0-or-later license](LICENSE) · [Español](README.md) · [Back to installation ↑](#install)
