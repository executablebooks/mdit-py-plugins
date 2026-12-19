"""Block rules must not read past the end of the source.

An empty quoted line (``>``) at the very end of the source has its content start
at ``len(src)``. A rule that reads the first character of such a line without
checking the line end raised ``IndexError``: as a terminator checked by a list
inside a blockquote, or while searching for a closing marker.
"""

from collections.abc import Callable
from functools import partial
from itertools import product

from markdown_it import MarkdownIt
import pytest

from mdit_py_plugins.admon import admon_plugin
from mdit_py_plugins.amsmath import amsmath_plugin
from mdit_py_plugins.attrs import attrs_block_plugin
from mdit_py_plugins.colon_fence import colon_fence_plugin
from mdit_py_plugins.container import container_plugin
from mdit_py_plugins.deflist import deflist_plugin
from mdit_py_plugins.dollarmath import dollarmath_plugin
from mdit_py_plugins.fancy_list import fancy_list_plugin
from mdit_py_plugins.field_list import fieldlist_plugin
from mdit_py_plugins.footnote import footnote_plugin
from mdit_py_plugins.front_matter import front_matter_plugin
from mdit_py_plugins.myst_blocks import myst_block_plugin
from mdit_py_plugins.substitution import substitution_plugin
from mdit_py_plugins.texmath import texmath_plugin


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


# Every block plugin, with openers for its own syntax.
# A list or table right before the empty last line also makes the core rules
# check each plugin's opening rule, as a terminator, on that line.
TERMINATOR_OPENERS = ("-", "1.", "| a |\n| - |")
BLOCK_PLUGINS: dict[str, tuple[Callable[[MarkdownIt], None], tuple[str, ...]]] = {
    "admon": (admon_plugin, ("!!! note", "??? note")),
    "amsmath": (amsmath_plugin, ("\\begin{equation}", "\\begin{align}\na")),
    "attrs_block": (attrs_block_plugin, ("{#a}", "{.a}")),
    "colon_fence": (colon_fence_plugin, (":::name", "::: name", "::::name\n:::")),
    "container": (_container, ("::: name", ":::: name\na")),
    "deflist": (deflist_plugin, ("Term\n: def", "Term\n:")),
    "dollarmath": (dollarmath_plugin, ("$$", "$$ a", "$$\na")),
    "fancy_list": (fancy_list_plugin, ("a)", "A.  item", "iv.")),
    "field_list": (fieldlist_plugin, (":a: b", ":a:")),
    "footnote": (footnote_plugin, ("[^1]: a", "[^1]:")),
    "front_matter": (front_matter_plugin, ("---", "---\na: b")),
    "myst_block": (myst_block_plugin, ("% a", "%", "+++", "+++ a", "(a)=")),
    "substitution": (substitution_plugin, ("{{ a }}",)),
    "texmath_dollars": (partial(texmath_plugin, delimiters="dollars"), ("$$", "$$ a")),
    "texmath_brackets": (
        partial(texmath_plugin, delimiters="brackets"),
        ("\\[", "\\[ a"),
    ),
    "texmath_gitlab": (partial(texmath_plugin, delimiters="gitlab"), ("```math",)),
    "texmath_julia": (partial(texmath_plugin, delimiters="julia"), ("```math",)),
    "texmath_kramdown": (partial(texmath_plugin, delimiters="kramdown"), ("$$",)),
}
# the containers the empty last line closes
PREFIXES = ("> ", "> > ", "> - ", "> 1. ", "- > ", "> > - ")


def _all_plugins(md: MarkdownIt) -> None:
    for name, (plugin, _) in BLOCK_PLUGINS.items():
        if not name.startswith("texmath_") or name == "texmath_dollars":
            plugin(md)


def _documents(openers: tuple[str, ...]) -> list[str]:
    """Each opener inside each container, followed by an empty last line."""
    documents = []
    for prefix, opener in product(PREFIXES, (*openers, *TERMINATOR_OPENERS)):
        # later lines stay inside the same containers
        continuation = prefix.replace("-", " ").replace("1.", "  ")
        quote = continuation.rstrip()
        indent = continuation[: continuation.index(">")]
        first, *rest = opener.split("\n")
        lines = [prefix + first] + [continuation + line for line in rest]
        tails = {indent + ">", indent + "> ", indent + ">\n" + indent + ">", quote}
        documents.extend("\n".join(lines) + "\n" + tail for tail in sorted(tails))
    return documents


def _index_error(md: MarkdownIt, text: str) -> str | None:
    try:
        md.render(text)
    except IndexError as exc:
        try:
            # markdown-it-py 3.0.0 itself crashes on a table here
            MarkdownIt("commonmark").enable("table").render(text)
        except IndexError:
            return None
        return f"{text!r}: {exc!r}"
    return None


@pytest.mark.parametrize("name", [*BLOCK_PLUGINS, "all"])
def test_block_opened_before_empty_last_line(name: str) -> None:
    """No block rule reads past the end of the source at an empty last line.

    Only inputs that markdown-it-py renders without the plugin are checked.
    """
    if name == "all":
        plugin = _all_plugins
        openers = tuple(o for _, os in BLOCK_PLUGINS.values() for o in os)
    else:
        plugin, openers = BLOCK_PLUGINS[name]
    md = MarkdownIt("commonmark").enable("table").use(plugin)
    failures = [f for text in _documents(openers) if (f := _index_error(md, text))]
    assert not failures, "\n".join(failures)
