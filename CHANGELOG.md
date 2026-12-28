# Changelog

## 1.7.0 - 2026-12-28

Port to Blender 5.2. Requires Blender 5.2 or newer (tested on 5.2.6 LTS, Windows).

### Added
- **DN** (denoise) option in the Baking panel: Off, OpenImageDenoise or OptiX (UDIM aware).
- Save Texture now saves the image through a file browser.

### Changed
- UV tools use the Blender 5.x UV selection system and work with UV Sync Selection on or off.
- Baking ported to the 5.2 shader, color attribute and compositing APIs.
- Mesh UV tools ported to the 5.2 Geometry Nodes modifier inputs.

### Fixed
- UV mode bake produced a black image.
- Coat and Sheen leaked into channel bakes.
- Post-processing of packed UDIM bakes had no effect.
- Relax crashed with a removed BMesh error.
- Zero selection missed collapsed UVs.
- Rectify also moved unselected faces.
- Edge Peel failed because a mesh operator was renamed.
- Debug indices toggle raised an AttributeError.
- Color ID, Checker Map, Texel Density, texture selection and Trim compatibility with 5.2.
