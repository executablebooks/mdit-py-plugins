"""Block rules must not read past the end of the source.

An empty quoted line (``>``) at the very end of the source has its content start
at ``len(src)``. A rule that reads the first character of such a line without
checking the line end raised ``IndexError``: as a terminator checked by a list
inside a blockquote, or while searching for a closing marker.
"""

from collections.abc import Callable

from markdown_it import MarkdownIt
import pytest

from mdit_py_plugins.admon import admon_plugin
from mdit_py_plugins.container import container_plugin
from mdit_py_plugins.front_matter import front_matter_plugin
from mdit_py_plugins.myst_blocks import myst_block_plugin


def _container(md: MarkdownIt) -> None:
    container_plugin(md, "name")


def _myst_block_break_only(md: MarkdownIt) -> None:
    myst_block_plugin(md)
    md.disable("myst_line_comment")


PLUGINS = {
    "admon": admon_plugin,
    "container": _container,
    "myst_block": myst_block_plugin,
    "myst_block_break": _myst_block_break_only,
}


@pytest.mark.parametrize("plugin", PLUGINS.values(), ids=PLUGINS.keys())
@pytest.mark.parametrize(
    "text", [">-\n>\n>", "> -\n>\n> ", "> 1.\n>\n>", "> > -\n> >\n> >"]
)
def test_list_before_empty_last_line_in_blockquote(
    plugin: Callable[[MarkdownIt], None], text: str
) -> None:
    md = MarkdownIt("commonmark").use(plugin)
    assert md.render(text) == MarkdownIt("commonmark").render(text)


@pytest.mark.parametrize("text", ["- >---\n\t>", "- >---\n\t>\n"])
def test_front_matter_closing_search_reaches_empty_last_line(text: str) -> None:
    md = MarkdownIt("commonmark").use(front_matter_plugin)
    assert md.render(text) == MarkdownIt("commonmark").render(text)
