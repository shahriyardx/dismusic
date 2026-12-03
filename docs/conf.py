import json
from pathlib import Path

from dismusic import PRESETS, __version__
from dismusic.playback.filters import combine

# Generate the presets table from code so the docs can't drift from it.
_rows = [
    f"| `{f.name}` | {f.description} | `{json.dumps(combine([f]), separators=(',', ':'))}` |"
    for f in PRESETS.values()
]
_generated = Path(__file__).parent / "_generated"
_generated.mkdir(exist_ok=True)
(_generated / "presets.md").write_text(
    "| Preset | Effect | Lavalink payload |\n|---|---|---|\n" + "\n".join(_rows) + "\n"
)

project = "dismusic"
author = "Md Shahriyar Alam"
copyright = f"2022, {author}"
release = __version__

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.intersphinx",
    "sphinx.ext.napoleon",
    "sphinx_copybutton",
]

myst_enable_extensions = ["colon_fence", "deflist"]
myst_heading_anchors = 3
autodoc_member_order = "bysource"
autodoc_typehints = "description"
intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "discord": ("https://discordpy.readthedocs.io/en/stable", None),
}

html_theme = "furo"  # light/dark follows the OS, with a toggle in the header
html_title = f"dismusic {release}"
html_static_path: list[str] = []
html_extra_path = ["_extra"]  # llms.txt, served at the site root
exclude_patterns = ["_build", "_generated", "_extra"]
html_theme_options = {
    "source_repository": "https://github.com/shahriyardx/dismusic",
    "source_branch": "main",
    "source_directory": "docs/",
    "light_css_variables": {"color-brand-primary": "#5865F2", "color-brand-content": "#5865F2"},
    "dark_css_variables": {"color-brand-primary": "#8B95F7", "color-brand-content": "#8B95F7"},
}
