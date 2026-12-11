# Source and asset licensing / 许可状态

SkyDesk’s own source code, documentation and original project assets are released under the [MIT License](../LICENSE). This does not relicense any third-party material. Preserve the separate notices listed below.

| Item | Origin and treatment |
| --- | --- |
| Project C, MicroPython and documentation | Project implementation. MIT for original project material. |
| Product SVG, browser walkthrough, presentation storyboard | Original project-release illustrations generated for this documentation; no borrowed photo, music, character or personal data. The GIF and stills are reproducible via `tools/render_showcase.py` with Pillow. |
| Public firmware resource generator and outputs | See [asset manifest](../assets/README.md). The output replaces private art and audio, not the archived accepted-device media. |
| Historical accepted images, serial logs and presentation package | Private reference only. Do not upload or include in a public archive, even if ignored by Git. |
| Legacy ST SPL and ARM CMSIS / vendor startup assets | Obtain/import independently from an authorized source as described in [build](build.md); preserve vendor notices. Unverified redistribution rights are not assumed. |
| Keil / Arm compiler and MicroPython tools | Install separately under their own license terms; not redistributed here. |

Before upload, inspect the contents of a clean staged export, not a ZIP of the local working tree. Review image pixels and metadata, archives, generated binaries, credentials, Git history and author email settings. Work with a new history if needed; do not publish local raw materials.


The public repository is source-only. No historical or candidate firmware image, signed-off bench claim for v1.1.0, vendor SDK, or original private media is included.
