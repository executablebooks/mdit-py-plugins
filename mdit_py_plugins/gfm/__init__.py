"""Composite GFM (GitHub Flavored Markdown) plugin.

Enables a set of plugins that together approximate GitHub's Markdown rendering:

- Tables (built-in)
- Strikethrough with single and double tildes (built-in)
- Autolinks (gfm_autolink plugin)
- Task lists (built-in, markdown-it-py >= 4.1.0)
- Alerts (built-in, markdown-it-py >= 4.1.0)
- Footnotes (``[^label]`` references and definitions)
- Tag filtering (disallowed raw HTML)

Optional extras:

- Dollar math (``$...$`` / ``$$...$$``)
- Front matter (YAML)

.. seealso::
   - `GitHub Flavored Markdown Spec <https://github.github.com/gfm/>`__
   - `GitHub basic formatting syntax
     <https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax>`__

.. versionadded:: 0.5.0

Requires markdown-it-py >= 4.1.0.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
import re
from typing import TYPE_CHECKING

from markdown_it import MarkdownIt
from markdown_it import __version__ as _mdit_version

from mdit_py_plugins.dollarmath import dollarmath_plugin
from mdit_py_plugins.footnote import footnote_plugin
from mdit_py_plugins.front_matter import front_matter_plugin
from mdit_py_plugins.gfm_autolink import gfm_autolink_plugin

if TYPE_CHECKING:
    from markdown_it.renderer import RendererProtocol
    from markdown_it.token import Token
    from markdown_it.utils import EnvType, OptionsDict

__all__ = ("gfm_plugin",)

_MIN_VERSION = (4, 1, 0)

# The tags of the GFM "disallowed raw HTML" extension,
# https://github.github.com/gfm/#disallowed-raw-html-extension-.
# Each of them changes how the markup that follows it is read
# (they open a raw-text, escapable-raw-text or "parse error" element),
# so GitHub renders them as text rather than passing them through.
_TAGFILTER_TAGS = (
    "title",
    "textarea",
    "style",
    "xmp",
    "iframe",
    "noembed",
    "noframes",
    "script",
    "plaintext",
)

# The ``<`` of an opening or closing tag named above, where the name is
# followed by what ends a tag name: ASCII whitespace, ``>`` or ``/>``.
# Matching is ASCII case-insensitive, as in cmark-gfm, so that a non-ASCII
# character that casefolds onto one of these names (U+017F onto ``s``,
# say) is not taken for part of a tag name.
_TAGFILTER_RE = re.compile(
    r"<(?=/?(?:" + "|".join(_TAGFILTER_TAGS) + r")(?:[ \t\n\v\f\r>]|/>))",
    re.IGNORECASE | re.ASCII,
)


def _render_filtered_html(
    self: RendererProtocol,
    tokens: Sequence[Token],
    idx: int,
    options: OptionsDict,
    env: EnvType,
) -> str:
    """Render raw HTML with the disallowed tags escaped, as GitHub does.

    Replaces the leading ``<`` of each disallowed tag with ``&lt;``,
    which leaves the tag as visible text; every other byte is passed
    through, as the unfiltered renderers do.
    """
    return _TAGFILTER_RE.sub("&lt;", tokens[idx].content)


@lru_cache(maxsize=8)
def _parse_version(v: str) -> tuple[int, ...]:
    """Parse a version string like '4.1.0' into a tuple of ints."""
    return tuple(int(x) for x in v.split(".")[:3])


def gfm_plugin(
    md: MarkdownIt,
    *,
    dollarmath: bool = False,
    front_matter: bool = False,
    tasklists_editable: bool = False,
) -> None:
    """Enable GFM-like rendering.

    Starts from the current parser configuration and enables the GFM
    components on top.

    :param dollarmath: Enable dollar-delimited math (``$...$``, ``$$...$$``).
    :param front_matter: Enable YAML front matter (``---``).
    :param tasklists_editable: If True, rendered task list checkboxes are not
        disabled (i.e. they are interactive).
    """
    if _parse_version(_mdit_version) < _MIN_VERSION:
        raise RuntimeError(
            f"gfm_plugin requires markdown-it-py >= {'.'.join(str(x) for x in _MIN_VERSION)} "
            f"(installed: {_mdit_version})"
        )

    # Enable table and strikethrough rules (built into markdown-it-py)
    md.enable("table")
    md.enable("strikethrough")

    # GFM options available in markdown-it-py >= 4.1.0
    md.options["tasklists"] = True
    md.options["tasklists_editable"] = tasklists_editable
    md.options["alerts"] = True
    md.options["strikethrough_single_tilde"] = True
    # GFM autolinks
    md.use(gfm_autolink_plugin)

    # Footnotes (inline footnotes ^[...] are not part of GFM)
    md.use(footnote_plugin, inline=False)

    # Dollar math (inline $...$ and block $$...$$)
    if dollarmath:
        md.use(dollarmath_plugin, allow_blank_lines=False)

    # Tag filter: raw HTML is only emitted at all with ``html=True``,
    # where these rules replace the default pass-through ones.
    md.add_render_rule("html_block", _render_filtered_html)
    md.add_render_rule("html_inline", _render_filtered_html)

    # Optional plugins
    if front_matter:
        md.use(front_matter_plugin)
