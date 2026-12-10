from pathlib import Path
from textwrap import dedent
import time

from markdown_it import MarkdownIt
from markdown_it.utils import read_fixture_file
import pytest

from mdit_py_plugins.amsmath import amsmath_plugin

FIXTURE_PATH = Path(__file__).parent


def test_plugin_parse(data_regression):
    md = MarkdownIt().use(amsmath_plugin)
    tokens = md.parse(
        dedent(
            """\
    a
    \\begin{equation}
    b=1
    c=2
    \\end{equation}
    d
    """
        )
    )
    data_regression.check([t.as_dict() for t in tokens])


def test_custom_renderer(data_regression):
    md = MarkdownIt().use(amsmath_plugin, renderer=lambda x: x + "!")
    output = md.render("\\begin{equation}\na\n\\end{equation}")
    assert (
        output.strip()
        == dedent(
            """\
        <div class="math amsmath">
        \\begin{equation}
        a
        \\end{equation}!
        </div>
        """
        ).strip()
    )


@pytest.mark.parametrize(
    "line,title,input,expected",
    read_fixture_file(FIXTURE_PATH.joinpath("fixtures", "amsmath.md")),
)
def test_fixtures(line, title, input, expected):
    md = MarkdownIt("commonmark").use(amsmath_plugin)
    if "DISABLE-CODEBLOCKS" in title:
        md.disable("code")
    md.options["xhtmlOut"] = False
    text = md.render(input)
    print(text)
    assert text.rstrip() == expected.rstrip()


@pytest.mark.timeout(10)
@pytest.mark.parametrize(
    "line",
    ["\\begin{equation}", "- \\begin{equation}", "> \\begin{align}", "\\begin{align*}"],
)
def test_many_unclosed_environments_linear_time(line):
    """Each unclosed environment used to re-scan the rest of the block."""
    md = MarkdownIt().use(amsmath_plugin)
    source = f"{line}\n" * 8_000
    start = time.perf_counter()
    md.render(source)
    assert time.perf_counter() - start < 2.0


def test_unclosed_environment_before_closed_one():
    """A failed search for one environment does not hide a later closed one."""
    md = MarkdownIt().use(amsmath_plugin)
    tokens = md.parse(
        "\\begin{equation}\n\\begin{align}\n\\begin{equation}\na\n\\end{align}\n"
    )
    assert [t.type for t in tokens] == [
        "paragraph_open",
        "inline",
        "paragraph_close",
        "amsmath",
    ]
    assert tokens[3].content == "\\begin{align}\n\\begin{equation}\na\n\\end{align}"
