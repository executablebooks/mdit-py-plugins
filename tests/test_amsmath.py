from collections.abc import Callable
import gc
from pathlib import Path
import sys
from textwrap import dedent
import time

from markdown_it import MarkdownIt
from markdown_it.utils import read_fixture_file
import pytest

from mdit_py_plugins.amsmath import ENVIRONMENTS, amsmath_plugin
from mdit_py_plugins.container import container_plugin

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


@pytest.mark.parametrize(
    "block",
    [
        r"\begin{equation}x=1\end{equation}",
        "\\begin{align*}\nx &= 1\n\\end{align*}",
    ],
)
def test_source_map_includes_closing_line(block: str) -> None:
    """Slicing the source by the token map should recover the full environment."""
    source = f"before\n{block}\nafter"
    tokens = MarkdownIt().use(amsmath_plugin).parse(source)
    token = next(t for t in tokens if t.type == "amsmath")
    assert token.map is not None
    start, end = token.map
    assert source.splitlines()[start:end] == block.splitlines()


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


def _render_seconds(md: MarkdownIt, source: str) -> float:
    """The duration of one render, with the garbage collector paused.

    Use CPU time to exclude other processes, except on Windows where the
    clock can report zero for a short render.
    """
    gc_was_enabled = gc.isenabled()
    gc.disable()
    try:
        clock = time.perf_counter if sys.platform == "win32" else time.process_time
        start = clock()
        md.render(source)
        return clock() - start
    finally:
        if gc_was_enabled:
            gc.enable()


def _best_times(
    first: tuple[MarkdownIt, str],
    second: tuple[MarkdownIt, str],
    holds: Callable[[float, float], bool],
) -> tuple[float, float]:
    """The fastest of several renders of each ``(md, source)`` pair.

    The two are timed in alternation, keeping the fastest of each and stopping
    once ``holds(best_first, best_second)``, so that a single slow sample
    does not fail the test, while a quadratic parse is slow on every sample.
    At least two rounds are taken, so that neither best time is a first,
    cold render (PyPy's JIT warms up on it), which could make a check pass.
    Retries also stop once the renders have taken 20 seconds in all,
    so a regression fails on the assertion rather than the timeout.
    """
    best_first = best_second = float("inf")
    spent = 0.0
    for attempt in range(10):
        sample_first = _render_seconds(*first)
        sample_second = _render_seconds(*second)
        best_first = min(best_first, sample_first)
        best_second = min(best_second, sample_second)
        spent += sample_first + sample_second
        if (attempt and holds(best_first, best_second)) or spent > 20:
            break
    return best_first, best_second


@pytest.mark.timeout(60)
@pytest.mark.parametrize(
    "line",
    ["\\begin{equation}", "- \\begin{equation}", "> \\begin{align}", "\\begin{align*}"],
)
def test_many_unclosed_environments_linear_time(line):
    """Each unclosed environment used to re-scan the rest of the block.

    The guard compares two document sizes instead of asserting a time budget,
    so it does not depend on how fast the machine is (or on coverage tracing):
    four times as many lines take about 4x as long when parsing is linear,
    and about 16x when it is quadratic.
    """
    md = MarkdownIt().use(amsmath_plugin)
    small, large = f"{line}\n" * 2_000, f"{line}\n" * 8_000
    best_small, best_large = _best_times(
        (md, small), (md, large), lambda s, b: b < 8 * s
    )
    assert best_large < 8 * best_small


@pytest.mark.timeout(60)
def test_unclosed_environments_in_nested_containers_linear_time():
    """Each nesting level has its own block end, so a search per block end still
    re-scans the rest of the document once per level and closing tag.

    The "default" preset allows 100 nesting levels ("commonmark" only 20).
    That cost is bounded by the nesting limit, and nested containers grow
    faster than linearly in core markdown-it-py too, so comparing two document
    sizes cannot tell it apart.
    Instead the render is compared with the same source parsed without amsmath
    (but still with the container plugin): about 1x now, and 10-30x before.
    """
    depth, filler = 100, 2_000
    lines = []
    for level in range(depth):
        # outer containers use longer fences, so each one nests in the previous
        lines.append(":" * (3 + depth - level) + " x")
        lines += [
            f"\\begin{{{env}{star}}}" for env in ENVIRONMENTS for star in ("", "*")
        ]
    lines += ["a"] * filler
    lines += [":" * (4 + level) for level in range(depth)]
    source = "\n".join(lines) + "\n"
    with_amsmath = MarkdownIt("default").use(amsmath_plugin).use(container_plugin, "x")
    without = MarkdownIt("default").use(container_plugin, "x")
    best_with, best_without = _best_times(
        (with_amsmath, source), (without, source), lambda w, wo: w < 4 * wo
    )
    assert best_with < 4 * best_without


@pytest.mark.parametrize(
    "source,expected",
    [
        pytest.param(
            # the closing tag after the end of the blockquote does not close it
            "> \\begin{equation}\n\n\\end{equation}\n",
            "<blockquote>\n<p>\\begin{equation}</p>\n</blockquote>\n"
            "<p>\\end{equation}</p>\n",
            id="closing-after-block-end",
        ),
        pytest.param(
            # an opening line indented less than the list item is lazy paragraph text
            "- a\n\\begin{align}\nx\n\\end{align}\n",
            "<ul>\n<li>a\n\\begin{align}\nx\n\\end{align}</li>\n</ul>\n",
            id="negative-indent-opening",
        ),
        pytest.param(
            # trailing whitespace after the closing tag
            "\\begin{equation}\na\n\\end{equation}  \n",
            '<div class="math amsmath">\n\\begin{equation}\na\n\\end{equation}  \n'
            "</div>\n",
            id="closing-trailing-space",
        ),
    ],
)
def test_closing_tag_bounds(source, expected):
    """The closing tag is searched for only inside the block, from a line that
    is not indented less than the block, and may be followed by whitespace."""
    assert MarkdownIt().use(amsmath_plugin).render(source) == expected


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
