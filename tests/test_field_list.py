from pathlib import Path
from textwrap import dedent

from markdown_it import MarkdownIt
from markdown_it.utils import read_fixture_file
import pytest

from mdit_py_plugins.field_list import fieldlist_plugin

FIXTURE_PATH = Path(__file__).parent.joinpath("fixtures", "field_list.md")


def test_plugin_parse(data_regression):
    md = MarkdownIt().use(fieldlist_plugin)
    tokens = md.parse(
        dedent(
            """\
    :abc: Content
    :def: Content
    """
        )
    )
    data_regression.check([t.as_dict() for t in tokens])


fixtures = read_fixture_file(FIXTURE_PATH)


@pytest.mark.parametrize(
    "line,title,input,expected",
    fixtures,
    ids=[f"{f[0]}-{f[1].replace(' ', '_')}" for f in fixtures],
)
def test_all(line, title, input, expected):
    md = MarkdownIt("commonmark").use(fieldlist_plugin)
    if "DISABLE-CODEBLOCKS" in title:
        md.disable("code")
    md.options["xhtmlOut"] = False
    text = md.render(input)
    print(text)
    assert text.rstrip() == expected.rstrip()


@pytest.mark.parametrize(
    "name,sep",
    [
        ("a", "\t"),
        ("a", "\t\t"),
        ("a", "\t\t\t"),
        ("a", "\t\t\t\t\t\t"),
        ("a", " \t"),
        ("a", "\t "),
        ("longname", "\t"),
        ("longname", "\t\t"),
    ],
)
def test_tab_after_field_name(name, sep):
    """A tab after the field name must not shift the first body line off the line.

    The shift applied to that line counts columns, but it moves a character index,
    and a tab spans several columns, so the shift could reach back past the start of
    the line and rewrite the wrong characters: the field marker was then rendered as
    part of the body, and the body itself was lost.
    """
    md = MarkdownIt("commonmark").use(fieldlist_plugin)
    md.options["xhtmlOut"] = False
    expected = md.render(f":{name}: body\n continued\n")
    assert md.render(f":{name}:{sep}body\n continued\n") == expected
