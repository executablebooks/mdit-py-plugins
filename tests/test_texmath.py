import gc
from pathlib import Path
import re
from textwrap import dedent
import time

from markdown_it import MarkdownIt
from markdown_it import __version__ as mdit_version
from markdown_it.rules_block import StateBlock
from markdown_it.rules_inline import StateInline
from markdown_it.utils import read_fixture_file
from packaging.version import Version
import pytest

from mdit_py_plugins.texmath import index as main
from mdit_py_plugins.texmath import texmath_plugin

FIXTURE_PATH = Path(__file__).parent.joinpath("fixtures")


def test_inline_func():
    inline_func = main.make_inline_func(main.rules["dollars"]["inline"][0])

    md = MarkdownIt()
    src = r"$a=1$ $b=2$"
    tokens = []
    state = StateInline(src, md, {}, tokens)
    inline_func(state, False)
    assert tokens[0].as_dict() == {
        "type": "math_inline",
        "tag": "math",
        "nesting": 0,
        "attrs": None,
        "map": None,
        "level": 0,
        "children": None,
        "content": "a=1",
        "markup": "$",
        "info": "",
        "meta": {},
        "block": False,
        "hidden": False,
    }
    assert state.pos == 5


def test_block_func():
    block_func = main.make_block_func(main.rules["dollars"]["block"][0])
    md = MarkdownIt()
    src = r"$$\na=1\n\nc\nb=2$$ (abc)"
    tokens = []
    state = StateBlock(src, md, {}, tokens)
    block_func(state, 0, 10, False)
    assert tokens[0].as_dict() == {
        "type": "math_block_eqno",
        "tag": "math",
        "nesting": 0,
        "attrs": None,
        "map": None,
        "level": 0,
        "children": None,
        "content": "\\na=1\\n\\nc\\nb=2",
        "markup": "$$",
        "info": "abc",
        "meta": {},
        "block": True,
        "hidden": False,
    }


def test_plugin_parse(data_regression):
    md = MarkdownIt().use(texmath_plugin)
    tokens = md.parse(
        dedent(
            """\
    $$
    a=1
    b=2
    $$ (abc)

    - ab $c=1$ d
    """
        )
    )
    data_regression.check([t.as_dict() for t in tokens])


@pytest.mark.parametrize(
    "delimiters,opening,closing",
    [
        ("brackets", "\\[", "\\]"),
        ("dollars", "$$", "$$"),
        ("kramdown", "$$", "$$"),
        ("gitlab", "```math", "```"),
        ("julia", "```math", "```"),
    ],
)
def test_block_closed_outside_blockquote(delimiters, opening, closing):
    """A math block opened inside a blockquote cannot close after it."""
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters=delimiters)
    tokens = md.parse(f"> {opening} a=1\n\n{closing}\n")
    assert not [t for t in tokens if t.type.startswith("math_block")]


@pytest.mark.parametrize(
    "delimiters,opening,closing",
    [
        ("brackets", "\\[", "\\]"),
        ("dollars", "$$", "$$"),
        ("kramdown", "$$", "$$"),
        ("gitlab", "```math", "```"),
        ("julia", "```math", "```"),
    ],
)
@pytest.mark.parametrize("prefix", ["> ", "> > "])
@pytest.mark.parametrize("eqno", ["", " (1)"])
def test_block_in_blockquote_omits_prefixes(delimiters, opening, closing, prefix, eqno):
    """A multi-line math block in a blockquote does not keep each line's ``>``."""
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters=delimiters)
    source = f"{opening}\na = 1\nb = 2\n{closing}{eqno}\n"
    quoted = "".join(f"{prefix}{line}\n" for line in source.splitlines())

    def math(src):
        tokens = md.parse(src)
        return [(t.type, t.content) for t in tokens if t.type.startswith("math")]

    assert len(math(source)) == 1
    assert math(quoted) == math(source)


@pytest.mark.parametrize(
    "delimiters,opening,closing",
    [
        ("brackets", "\\[", "\\]"),
        ("dollars", "$$", "$$"),
        ("kramdown", "$$", "$$"),
        ("gitlab", "```math", "```"),
        ("julia", "```math", "```"),
    ],
)
@pytest.mark.parametrize("body", ["a\n\n", "a  \n", "a\n\nb\n"])
@pytest.mark.parametrize("prefix", ["> ", "- > "])
def test_block_in_blockquote_whitespace(delimiters, opening, closing, body, prefix):
    """Blank lines and trailing spaces give the same math as outside a quote."""
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters=delimiters)
    source = f"{opening}\n{body}{closing}\n"
    first, *rest = source.splitlines()
    indent = "  > " if prefix == "- > " else prefix
    quoted = "".join([f"{prefix}{first}\n", *(f"{indent}{line}\n" for line in rest)])

    def math(src):
        tokens = md.parse(src)
        return [(t.type, t.content) for t in tokens if t.type.startswith("math")]

    assert len(math(source)) == 1
    assert math(quoted) == math(source)


@pytest.mark.parametrize("delimiters", ["gitlab", "julia"])
@pytest.mark.parametrize("tail", [">\n> ```", ">\t```"])
def test_fence_in_blockquote_trims_before_closer(delimiters, tail):
    """Nothing before a quoted closing fence ends up in the math."""
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters=delimiters)
    tokens = md.parse(f"> ```math\n> a\n{tail}\n")
    assert [t.content for t in tokens if t.type == "math_block"] == ["a"]


@pytest.mark.parametrize(
    "line,title,input,expected",
    read_fixture_file(FIXTURE_PATH.joinpath("texmath_dollar.md")),
)
def test_dollar_fixtures(line, title, input, expected):
    md = MarkdownIt("commonmark").use(texmath_plugin)
    if "DISABLE-CODEBLOCKS" in title:
        md.disable("code")
    md.options["xhtmlOut"] = False
    text = md.render(input)
    print(text)
    assert text.rstrip() == expected.rstrip()


@pytest.mark.parametrize(
    "line,title,input,expected",
    read_fixture_file(FIXTURE_PATH.joinpath("texmath_bracket.md")),
)
def test_bracket_fixtures(line, title, input, expected):
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters="brackets")
    if "DISABLE-CODEBLOCKS" in title:
        md.disable("code")
    md.options["xhtmlOut"] = False
    text = md.render(input)
    print(text)
    assert text.rstrip() == expected.rstrip()


@pytest.mark.parametrize("delimiters", ["dollars", "brackets", "gitlab", "julia"])
def test_math_content_is_html_escaped(delimiters):
    """Math content must be HTML-escaped so it cannot inject markup (XSS)."""
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters=delimiters)
    open_delim = {"dollars": "$", "brackets": r"\(", "gitlab": "$`", "julia": "``"}[
        delimiters
    ]
    close_delim = {"dollars": "$", "brackets": r"\)", "gitlab": "`$", "julia": "``"}[
        delimiters
    ]
    payload = "<img src=x onerror=alert(1)>"
    text = md.render(f"a {open_delim}{payload}{close_delim} b")
    assert "<img" not in text
    assert "&lt;img src=x onerror=alert(1)&gt;" in text


@pytest.mark.parametrize("delimiters", ["gitlab", "julia"])
def test_fenced_math_block(delimiters):
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters=delimiters)
    text = md.render("```math\n\\alpha = 1\n```\n")
    assert "<eqn>\\alpha = 1</eqn>" in text


@pytest.mark.parametrize("delimiters", ["gitlab", "julia"])
@pytest.mark.parametrize(
    "source,expected",
    [
        ("```math\n  a = 1\n  b = 2\n```\n", ("math_block", "  a = 1\n  b = 2")),
        ("```math\n  a = 1\n``` (1)\n", ("math_block_eqno", "  a = 1", "1")),
    ],
    ids=["math_block", "math_block_eqno"],
)
def test_fenced_math_block_keeps_indent(delimiters, source, expected):
    """The ReDoS fix must not change output: the first line keeps its indentation.

    One whitespace character (the newline after the opening fence) separates
    the fence from the body; a pattern that skips all leading whitespace
    would give the content ``a = 1`` instead.
    The tokens are checked rather than the HTML,
    because every math block renders with the same template.
    """
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters=delimiters)
    [token] = md.parse(source)
    assert (token.type, token.content, token.info)[: len(expected)] == expected


@pytest.mark.parametrize("delimiters", ["gitlab", "julia"])
@pytest.mark.parametrize(
    "source,expected",
    [
        ("```math\n  \n```\n\nafter\n", ("math_block", " ")),
        ("```math\n  \n``` (1)\n\nafter\n", ("math_block_eqno", " ", "1")),
    ],
    ids=["math_block", "math_block_eqno"],
)
def test_fenced_math_block_whitespace_only(delimiters, source, expected):
    """A body that is only whitespace is still a math block, as it was before #143.

    As a code fence instead, the eqno form would run to the end of the document,
    because ``` ``` (1) ``` cannot close a code fence,
    so the paragraph after it would become code.
    """
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters=delimiters)
    tokens = md.parse(source)
    assert [t.type for t in tokens] == [
        expected[0],
        "paragraph_open",
        "inline",
        "paragraph_close",
    ]
    assert (tokens[0].type, tokens[0].content, tokens[0].info)[: len(expected)] == (
        expected
    )


@pytest.mark.parametrize("delimiters", ["gitlab", "julia"])
@pytest.mark.timeout(2)
def test_fenced_math_block_redos(delimiters):
    """An unclosed ``` ```math ``` fence must not trigger catastrophic backtracking."""
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters=delimiters)
    md.render("```math\n" + " " * 20000)


@pytest.mark.parametrize(
    ("delimiters", "source", "expected"),
    [
        ("brackets", "\\(a \\(b", []),
        ("brackets", "\\(a \\(b \\)", ["a \\(b "]),
        ("brackets", "\\(\\)", []),
        ("brackets", "\\(\\)\\)", ["\\)"]),
        ("brackets", "x \\(a\\) y \\(b", ["a"]),
        ("brackets", "\\(a\nb\\)", ["a\nb"]),
        ("brackets", "\\(a\\)\\(b", ["a"]),
        ("gitlab", "$`a $`b", []),
        ("gitlab", "$`a $`b `$", ["a $`b "]),
        ("gitlab", "$`a\n`$", []),
        ("gitlab", "$``$", []),
        ("gitlab", "$```$", ["`"]),
        ("gitlab", "x $`a`$ y $`b", ["a"]),
        ("gitlab", "$`a`$$`b`$", ["a", "b"]),
    ],
)
def test_inline_closing_delimiter(delimiters, source, expected):
    """Which opening tags close, and where, for the rules that look ahead for the closer.

    An opening tag with no closing delimiter after it is text,
    and one with several closes at the first that leaves at least one character of math;
    an inline ``gitlab`` math cannot span a line.
    These pin the output the linear-time lookahead must keep.
    """
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters=delimiters)
    [inline] = [t for t in md.parse(source) if t.type == "inline"]
    assert [t.content for t in inline.children if t.type == "math_inline"] == expected


def test_closer_search_is_per_source():
    """The memoised closer search answers only for the source it searched.

    A renderer is reused across documents, and a source rendered again is searched
    again from its start, so neither may reuse an answer it does not hold for.
    """
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters="brackets")
    assert "<eq>" not in md.render("\\(a")
    assert "<eq>a</eq>" in md.render("\\(a\\)")
    source = "\\(a\\)\\(b"
    assert md.render(source) == md.render(source) == "<p><eq>a</eq>(b</p>\n"


@pytest.mark.parametrize(
    "anchor",
    ["", "^", "\\A", "(?s)^"],
    ids=["plain", "caret", "backslash-A", "flags-caret"],
)
def test_custom_rule_pattern(anchor):
    """A custom rule matches at its opening tag, with or without a leading anchor.

    Rules were matched against a slice of the source starting at the opening tag,
    where a leading ``^`` or ``\\A`` always matched; they are now matched in place,
    so that anchor (after any inline flags) is dropped from a rule written for the slice.
    The block rule runs in a list item, where the opening tag is not at a line start.
    """
    inline_rule = {
        "name": "math_inline",
        "rex": re.compile(anchor + r"@@(.+?)@@"),
        "tmpl": "<eq>{0}</eq>",
        "tag": "@@",
    }
    block_rule = {
        "name": "math_block",
        "rex": re.compile(anchor + r"%%([\s\S]+?)%%", re.MULTILINE),
        "tmpl": "<section>{0}</section>",
        "tag": "%%",
    }
    md = MarkdownIt("commonmark")
    md.inline.ruler.before("escape", "at_math", main.make_inline_func(inline_rule))
    md.block.ruler.before("fence", "pct_math", main.make_block_func(block_rule))
    tokens = md.parse("x @@a@@ y\n\n- %%b%%\n")
    [inline] = [t for t in tokens if t.type == "inline"]
    assert [(t.type, t.content) for t in inline.children if "math" in t.type] == [
        ("math_inline", "a")
    ]
    assert [(t.type, t.content) for t in tokens if "math" in t.type] == [
        ("math_block", "b")
    ]


def _render_seconds(md: MarkdownIt, source: str) -> float:
    """Time one render in CPU seconds, with the garbage collector paused.

    CPU time rather than wall time, so other processes on a busy machine do not count.
    """
    gc_was_enabled = gc.isenabled()
    gc.disable()
    try:
        start = time.process_time()
        md.render(source)
        return time.process_time() - start
    finally:
        if gc_was_enabled:
            gc.enable()


def _assert_linear(md: MarkdownIt, unit: str, tail: str, small_run: int) -> None:
    """Assert that ``unit * n + tail`` renders in time linear in ``n``.

    The check compares two sizes instead of asserting a time budget,
    so it does not depend on how fast the machine is:
    four times the input takes about 4x as long when parsing is linear,
    and about 16x when it is quadratic.
    The two sizes are timed in alternation and the fastest of each kept,
    stopping once the ratio holds or the renders have taken 15 seconds in all,
    so one slow sample (a busy machine) does not fail the test,
    while a quadratic parse is slow on every sample.
    The small input is rendered once untimed first,
    so a JIT's warm-up (PyPy) does not inflate its time and hide a quadratic.
    """
    small_source = unit * small_run + tail
    large_source = unit * 4 * small_run + tail
    md.render(small_source)
    small = large = float("inf")
    spent = 0.0
    for _ in range(20):
        small_sample = _render_seconds(md, small_source)
        large_sample = _render_seconds(md, large_source)
        small, large = min(small, small_sample), min(large, large_sample)
        spent += small_sample + large_sample
        if large < 8 * small or spent > 15:
            break
    assert large < 8 * small, (
        f"{small_run} x {unit!r}: {small:.4f}s, {4 * small_run} x: {large:.4f}s "
        f"({large / small:.1f}x); the math parse is super-linear"
    )


@pytest.mark.timeout(60)
@pytest.mark.parametrize(
    ("delimiters", "unit", "tail"),
    [
        pytest.param(
            "brackets",
            "\\(a ",
            "",
            id="brackets-unclosed",
            # each unclosed \( is an escape, and before 4.1.0 markdown-it-py itself
            # joined the resulting text in quadratic time, which this would measure
            marks=pytest.mark.skipif(
                Version(mdit_version) < Version("4.1.0"),
                reason="markdown-it-py < 4.1.0 joins escaped text in quadratic time",
            ),
        ),
        pytest.param("gitlab", "$`a ", "", id="gitlab-unclosed"),
        pytest.param("gitlab", "$`a ", "\n`$", id="gitlab-closed-on-next-line"),
    ],
)
def test_inline_unclosed_is_linear(delimiters, unit, tail):
    """Many inline opening tags that never close parse in linear time.

    Each opening tag searched the rest of the paragraph for its closing delimiter,
    so the parse was quadratic in their number (seconds at tens of kilobytes).
    A ``gitlab`` closer on a later line cannot close any of them,
    since inline math cannot span a line.
    """
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters=delimiters)
    _assert_linear(md, unit, tail, 8000)


@pytest.mark.timeout(60)
@pytest.mark.parametrize(
    "unit",
    [
        pytest.param("\\[ a\n\n", id="paragraphs"),
        pytest.param("- \\[ a\n\n", id="list-items"),
    ],
)
def test_block_unclosed_is_linear(unit):
    """Many ``\\[`` blocks that never close parse in linear time.

    Each block opening tag searched the rest of the document for ``\\]``,
    so the parse was quadratic in their number.
    """
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters="brackets")
    _assert_linear(md, unit, "", 4000)


@pytest.mark.timeout(60)
@pytest.mark.parametrize(
    ("unit", "tail"),
    [
        pytest.param("> \\[ a\n>\n", "\n\\]", id="blockquote"),
        pytest.param("- > \\[ a\n  >\n", "\n\\]", id="list-blockquote"),
    ],
)
def test_block_closed_outside_container_is_linear(unit, tail):
    """``\\[`` blocks whose only ``\\]`` lies past their container parse in linear time.

    Such a match is rejected, as it would end outside the container,
    but each block scanned to that ``\\]`` first, so the parse was quadratic.
    """
    md = MarkdownIt("commonmark").use(texmath_plugin, delimiters="brackets")
    _assert_linear(md, unit, tail, 2000)
