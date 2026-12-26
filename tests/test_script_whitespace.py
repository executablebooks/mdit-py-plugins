"""Verify that subscript and superscript accept only escaped ASCII spaces."""

from collections.abc import Callable

from markdown_it import MarkdownIt
import pytest

from mdit_py_plugins.subscript import sub_plugin
from mdit_py_plugins.superscript import superscript_plugin


@pytest.mark.parametrize(
    ("plugin", "marker", "tag"),
    [(sub_plugin, "~", "sub"), (superscript_plugin, "^", "sup")],
)
@pytest.mark.parametrize("whitespace", ["\n", "\t", "\u00a0"])
def test_script_rejects_escaped_non_space(
    plugin: Callable[[MarkdownIt], None], marker: str, tag: str, whitespace: str
) -> None:
    md = MarkdownIt("commonmark").use(plugin)
    assert f"<{tag}>" not in md.render(f"2{marker}a\\{whitespace}b{marker}")


@pytest.mark.parametrize(
    ("plugin", "marker", "tag"),
    [(sub_plugin, "~", "sub"), (superscript_plugin, "^", "sup")],
)
def test_script_preserves_escaped_spaces(
    plugin: Callable[[MarkdownIt], None], marker: str, tag: str
) -> None:
    md = MarkdownIt("commonmark").use(plugin)
    assert md.render(f"2{marker}a\\ b{marker}") == f"<p>2<{tag}>a b</{tag}></p>\n"
    assert f"<{tag}>" not in md.render(f"2{marker}a b{marker}")
    assert f"<{tag}>" not in md.render(f"2{marker}a\\\\ b{marker}")
