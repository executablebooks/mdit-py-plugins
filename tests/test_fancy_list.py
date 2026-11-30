from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.utils import read_fixture_file
import pytest

from mdit_py_plugins.fancy_list import fancy_list_plugin


@pytest.mark.parametrize(
    "line,title,markdown,expected",
    read_fixture_file(Path(__file__).parent / "fixtures" / "fancy_list.md"),
)
def test_render(line, title, markdown, expected):
    assert MarkdownIt().use(fancy_list_plugin).render(markdown) == expected


@pytest.mark.parametrize(
    "markdown",
    [
        "text\n1.",
        "1. foo\n2.\n3. bar",
        "1.\nfoo\n\n2.\nbar",
        "0003) **one**\n\n4)   two\n     continued",
        "> - one\n>   1. two\n\n    5. code",
        "-\titem\n*     code\n+ last",
    ],
)
def test_commonmark_tokens(markdown):
    expected = [token.as_dict() for token in MarkdownIt().parse(markdown)]
    tokens = MarkdownIt().use(fancy_list_plugin).parse(markdown)
    assert [token.as_dict() for token in tokens] == expected


@pytest.mark.parametrize("indicator", ["º", "°", "˚", "ᵒ"])
def test_ordinal(indicator):
    source = f"iv{indicator}) four\n#{indicator}) five"
    assert MarkdownIt().use(fancy_list_plugin).parse(source)[0].type == "paragraph_open"
    tokens = MarkdownIt().use(fancy_list_plugin, allow_ordinal=True).parse(source)
    assert tokens[0].attrs == {"type": "i", "start": 4, "class": "ordinal"}
    assert [t.markup for t in tokens if t.type == "list_item_open"] == [")", ")"]


@pytest.mark.parametrize(
    "marker,start,style",
    [("AA", 27, "A"), ("zzz", 18278, "a"), ("IV", 4, "I")],
)
def test_multi_letter(marker, start, style):
    source = f"{marker}) item"
    md = MarkdownIt().use(fancy_list_plugin, allow_multi_letter=True)
    assert md.parse(source)[0].attrs == {"type": style, "start": start}
    assert md.parse("Ab) text\nABCD) text")[0].type == "paragraph_open"
    assert (
        MarkdownIt().use(fancy_list_plugin).parse("AA) text")[0].type
        == "paragraph_open"
    )


def test_marker_at_eof_and_list_maps():
    md = MarkdownIt().use(fancy_list_plugin)
    tokens = md.parse("C.  first\nD.  second\nE)")
    assert [
        (t.markup, t.info, t.map) for t in tokens if t.type == "list_item_open"
    ] == [(".", "C", [0, 1]), (".", "D", [1, 2]), (")", "E", [2, 3])]
    assert [t.map for t in tokens if t.type == "ordered_list_open"] == [[0, 2], [2, 3]]
    assert md.render("a)") == '<ol type="a">\n<li></li>\n</ol>\n'


@pytest.mark.parametrize("padding", ["     ", "\t   ", "\t\t"])
def test_capital_period_padding(padding):
    md = MarkdownIt().use(fancy_list_plugin)
    assert md.render(f"A.{padding}entry") == '<ol type="A">\n<li>entry</li>\n</ol>\n'


def test_disable_list_rule():
    md = MarkdownIt().use(fancy_list_plugin).disable("list")
    assert md.render("1. one\na) two") == "<p>1. one\na) two</p>\n"


def test_gfm_task_list():
    pytest.importorskip("markdown_it", minversion="4.1.0")
    md = MarkdownIt()
    md.options["tasklists"] = True
    plain = "1. [x] done\n2. [ ] pending\n3.     [x] code"
    expected = md.render(plain)
    md.use(fancy_list_plugin)
    assert md.render(plain) == expected
    fancy = "a) [x] done\nb) [ ] pending\nc)     [x] code"
    assert md.render(fancy) == expected.replace("<ol ", '<ol type="a" ')
