from collections.abc import Callable
import gc
from pathlib import Path
import sys
import time

from markdown_it import MarkdownIt
from markdown_it import __version__ as mdit_version
from markdown_it.utils import read_fixture_file
import pytest

from mdit_py_plugins.attrs import attrs_block_plugin, attrs_plugin
from mdit_py_plugins.attrs.parse import ParseError, parse

FIXTURE_PATH = Path(__file__).parent.joinpath("fixtures")


@pytest.mark.parametrize(
    "line,title,input,expected", read_fixture_file(FIXTURE_PATH / "attrs.md")
)
def test_attrs(line, title, input, expected):
    md = MarkdownIt("commonmark").use(attrs_plugin, spans=True).use(attrs_block_plugin)
    if "DISABLE-CODEBLOCKS" in title:
        md.disable("code")
    md.options["xhtmlOut"] = False
    text = md.render(input)
    print(text)
    assert text.rstrip() == expected.rstrip()


def test_attrs_allowed(data_regression):
    allowed = ["safe"]
    md = (
        MarkdownIt("commonmark")
        .use(attrs_plugin, allowed=allowed)
        .use(attrs_block_plugin, allowed=allowed)
    )
    tokens = md.parse("""
{danger1=a safe=b}
{danger2=c safe=d}
# header

`inline`{safe=a danger=b}
    """)
    data_regression.check([t.as_dict() for t in tokens])


@pytest.mark.parametrize(
    "src,leaked",
    [
        ('[x]{onclick="alert(1)"}', "onclick"),
        ('[x]{OnClick="alert(1)"}', "onclick"),  # case-insensitive
        ('![a](i.png){onerror="alert(1)"}', "onerror"),
    ],
)
def test_event_handler_stripped_by_default(src, leaked):
    """With no ``allowed`` list, on* attributes are removed (XSS)."""
    md = MarkdownIt("commonmark").use(attrs_plugin, spans=True).use(attrs_block_plugin)
    text = md.render(src)
    assert leaked.lower() not in text.lower()


def test_block_event_handler_stripped_by_default():
    md = MarkdownIt("commonmark").use(attrs_plugin).use(attrs_block_plugin)
    text = md.render('{onmouseover="alert(1)"}\nparagraph\n')
    assert "onmouseover" not in text


def test_event_handler_moved_to_meta():
    """A removed on* attribute is kept in ``token.meta["insecure_attrs"]``."""
    md = MarkdownIt("commonmark").use(attrs_block_plugin)
    tokens = md.parse("{#a onclick=x}\nparagraph\n")
    assert tokens[0].type == "paragraph_open"
    assert tokens[0].attrs == {"id": "a"}
    assert tokens[0].meta == {"insecure_attrs": {"onclick": "x"}}


@pytest.mark.parametrize(
    "src,token_type,expected",
    [
        pytest.param(
            "{style=lower-alpha}\n1. a\n",
            "ordered_list_open",
            "lower-alpha",
            id="block-list",
        ),
        pytest.param('[x]{style="color:red"}', "span_open", "color:red", id="span"),
        pytest.param(
            '![a](i.png){style="width:1em"}', "image", "width:1em", id="image"
        ),
    ],
)
def test_style_kept_by_default(src, token_type, expected):
    """With no ``allowed`` list, ``style`` is kept (it does not run script).

    MyST-Parser reads ``{style=lower-alpha}`` on an ordered list
    to choose its numbering, so dropping it would break documents.
    """
    md = MarkdownIt("commonmark").use(attrs_plugin, spans=True).use(attrs_block_plugin)
    tokens = md.parse(src)
    found = [t for t in tokens if t.type == token_type]
    found += [c for t in tokens for c in (t.children or []) if c.type == token_type]
    assert len(found) == 1
    assert found[0].attrs.get("style") == expected
    assert "insecure_attrs" not in found[0].meta
    assert f'style="{expected}"' in md.render(src)


def test_benign_attrs_preserved_by_default():
    """The default baseline only strips on*, not benign attrs."""
    md = MarkdownIt("commonmark").use(attrs_plugin, spans=True)
    text = md.render("[x]{#a .b width=100 data-y=z}")
    assert 'id="a"' in text
    assert 'width="100"' in text
    assert 'data-y="z"' in text


def test_span_respects_allowed_list():
    """Spans now honour an explicit allow-list (previously bypassed entirely)."""
    md = MarkdownIt("commonmark").use(attrs_plugin, spans=True, allowed=["id", "class"])
    text = md.render("[x]{#a .b width=100 onclick=e}")
    assert 'id="a"' in text
    assert "width" not in text
    assert "onclick" not in text


@pytest.mark.parametrize(
    "src,expected,removed",
    [
        pytest.param(
            '[a](https://x){href="javascript:alert(1)"}',
            '<p><a href="https://x">a</a></p>\n',
            {"href": "javascript:alert(1)"},
            id="link-href",
        ),
        pytest.param(
            '[a](https://x){HREF="JavaScript:alert(1)"}',
            '<p><a href="https://x">a</a></p>\n',
            {"HREF": "JavaScript:alert(1)"},
            id="link-href-case",
        ),
        pytest.param(
            '[a](https://x){href="java\tscript:alert(1)"}',
            '<p><a href="https://x">a</a></p>\n',
            {"href": "java\tscript:alert(1)"},
            id="link-href-tab",
        ),
        pytest.param(
            '[a](https://x){href="\x01 javascript:alert(1)"}',
            '<p><a href="https://x">a</a></p>\n',
            {"href": "\x01 javascript:alert(1)"},
            id="link-href-leading-control",
        ),
        pytest.param(
            '![i](x.png){src="javascript:alert(1)"}',
            '<p><img src="x.png" alt="i" /></p>\n',
            {"src": "javascript:alert(1)"},
            id="image-src",
        ),
        pytest.param(
            '[x]{href="vbscript:x"}',
            "<p><span>x</span></p>\n",
            {"href": "vbscript:x"},
            id="span-href",
        ),
        pytest.param(
            '{formaction="javascript:x"}\npara\n',
            "<p>para</p>\n",
            {"formaction": "javascript:x"},
            id="block-formaction",
        ),
        pytest.param(
            '{action="data:text/html,x"}\npara\n',
            "<p>para</p>\n",
            {"action": "data:text/html,x"},
            id="block-action",
        ),
        pytest.param(
            '{xlink:href="javascript:x"}\npara\n',
            "<p>para</p>\n",
            {"xlink:href": "javascript:x"},
            id="block-xlink-href",
        ),
    ],
)
def test_url_attrs_validated(src, expected, removed):
    """URL-valued attributes go through ``md.validateLink``, like link destinations.

    Otherwise ``{href="javascript:..."}`` would bypass the check markdown-it
    applies to ``[a](javascript:...)``, even with ``html=False``.
    """
    md = (
        MarkdownIt("commonmark", {"html": False})
        .use(attrs_plugin, spans=True)
        .use(attrs_block_plugin)
    )
    assert md.render(src) == expected
    tokens = md.parse(src)
    metas = [t.meta for t in tokens] + [
        c.meta for t in tokens for c in (t.children or [])
    ]
    assert {"insecure_attrs": removed} in metas


@pytest.mark.parametrize(
    "src,expected",
    [
        pytest.param(
            '[a](https://x){href="https://ok"}',
            '<p><a href="https://ok">a</a></p>\n',
            id="link-https",
        ),
        pytest.param(
            '[a](https://x){href="#frag"}',
            '<p><a href="#frag">a</a></p>\n',
            id="link-fragment",
        ),
        pytest.param(
            '![i](x.png){src="data:image/png;base64,AAA"}',
            '<p><img src="data:image/png;base64,AAA" alt="i" /></p>\n',
            id="image-data-png",
        ),
        pytest.param(
            '{href="https://ok"}\npara\n',
            '<p href="https://ok">para</p>\n',
            id="block-https",
        ),
    ],
)
def test_url_attrs_valid_kept(src, expected):
    """URLs that ``md.validateLink`` accepts are kept as written."""
    md = (
        MarkdownIt("commonmark", {"html": False})
        .use(attrs_plugin, spans=True)
        .use(attrs_block_plugin)
    )
    assert md.render(src) == expected


def test_url_attrs_validated_when_allowed():
    """An explicit ``allowed`` list does not skip the URL check."""
    md = MarkdownIt("commonmark", {"html": False}).use(attrs_plugin, allowed=["href"])
    src = '[a](https://x){href="javascript:alert(1)"}'
    assert md.render(src) == '<p><a href="https://x">a</a></p>\n'
    link_open = md.parse(src)[1].children[0]
    assert link_open.meta == {"insecure_attrs": {"href": "javascript:alert(1)"}}


def test_url_attrs_use_custom_validate_link():
    """A ``validateLink`` override on the instance is honoured."""
    md = MarkdownIt("commonmark", {"html": False}).use(attrs_block_plugin)
    md.validateLink = lambda url: not url.startswith("https://blocked")  # type: ignore[method-assign]
    assert md.render('{href="https://blocked/x"}\npara\n') == "<p>para</p>\n"
    assert (
        md.render('{href="https://fine/x"}\npara\n')
        == '<p href="https://fine/x">para</p>\n'
    )


@pytest.mark.parametrize(
    "allowed,expected",
    [
        pytest.param(
            None,
            [
                '<p><span class="a b" style="s">x</span></p>\n',
                '<p><a href="https://x" class="a b">a</a></p>\n',
                '<p class="a b">para</p>\n',
            ],
            id="default",
        ),
        pytest.param(
            ("id", "class"),
            [
                '<p><span class="a b">x</span></p>\n',
                '<p><a href="https://x" class="a b">a</a></p>\n',
                '<p class="a b">para</p>\n',
            ],
            id="allowed-class",
        ),
        pytest.param(
            ("id",),
            [
                "<p><span>x</span></p>\n",
                '<p><a href="https://x">a</a></p>\n',
                "<p>para</p>\n",
            ],
            id="allowed-no-class",
        ),
    ],
)
def test_class_accumulation_is_filtered(allowed, expected):
    """Classes accumulated across attribute groups still go through the filters.

    Inline groups after a closing token (``span_close``, ``link_close``)
    are merged onto its opening token, appending to the class already there,
    and stacked block attributes are merged before they reach the block.
    Neither merge may carry an ``on*`` attribute, a rejected URL,
    or (with ``allowed``) a disallowed name onto the token.
    """
    md = (
        MarkdownIt("commonmark", {"html": False})
        .use(attrs_plugin, spans=True, allowed=allowed)
        .use(attrs_block_plugin, allowed=allowed)
    )
    sources = [
        "[x]{.a onclick=e}{.b style=s}",
        '[a](https://x){.a}{.b href="javascript:alert(1)"}',
        '{.a onclick=e}\n{.b href="javascript:x"}\npara\n',
    ]
    assert [md.render(src) for src in sources] == expected


class _ScanCountingStr(str):
    """A string that counts the characters its scanning methods could visit.

    Slicing counts the length of the slice;
    ``find`` counts the characters from where it starts to the end of its match,
    or to where it stops;
    the other substring and search methods count the whole string (an upper bound).
    """

    scanned = 0

    def __getitem__(self, key):
        result = super().__getitem__(key)
        _ScanCountingStr.scanned += len(result)
        return result

    def __contains__(self, key):
        _ScanCountingStr.scanned += len(self)
        return super().__contains__(key)

    def find(self, sub, start=None, end=None):
        result = super().find(sub, start, end)
        start, end, _ = slice(start, end).indices(len(self))
        _ScanCountingStr.scanned += (result + len(sub) if result >= 0 else end) - start
        return result

    def rfind(self, *args):
        _ScanCountingStr.scanned += len(self)
        return super().rfind(*args)

    def index(self, *args):
        _ScanCountingStr.scanned += len(self)
        return super().index(*args)

    def rindex(self, *args):
        _ScanCountingStr.scanned += len(self)
        return super().rindex(*args)

    def count(self, *args):
        _ScanCountingStr.scanned += len(self)
        return super().count(*args)


@pytest.mark.parametrize("n", [1_000, 4_000])
@pytest.mark.parametrize(
    "tail,accepted",
    [
        pytest.param("%", False, id="unterminated"),
        pytest.param("%}", True, id="terminated"),
    ],
)
def test_comment_brace_scan_is_linear(n, tail, accepted):
    """A `}` inside a comment must not rescan the rest of the string.

    Whether a `}` ends a comment depends on whether a `%` follows it.
    Searching the rest of the string at every `}` is quadratic,
    which an input such as `{%` + `}` * n + `%` turns into a hang.
    Count the characters scanned, rather than timing, so the test is deterministic:
    a linear parse scans a small multiple of the length at any n.
    """
    text = _ScanCountingStr("{%" + "}" * n + tail)
    _ScanCountingStr.scanned = 0
    if accepted:
        assert parse(text) == (len(text) - 1, {})
    else:
        with pytest.raises(ParseError, match="not terminated"):
            parse(text)
    assert _ScanCountingStr.scanned <= 10 * len(text)


@pytest.mark.parametrize(
    "text,start,end,expected",
    [
        pytest.param(
            "ab{.a #b c=d}xy", 2, None, (12, {"id": "b", "c": "d", "class": "a"})
        ),
        pytest.param("{.a}{.b}", 4, None, (7, {"class": "b"})),
        pytest.param("x{.a}y}", 1, 5, (4, {"class": "a"})),
        # a `%` at or after `end` does not close the comment,
        # so its next `}` ends it, and the attributes
        pytest.param("x{%a}b%}", 1, 6, (4, {})),
        pytest.param("x{%a}b%}", 1, None, (7, {})),
        # a `%` found ahead of one `}` in a comment is looked up again
        # once it has been passed: here no `%` follows the second comment's `}`
        pytest.param("{%a}%%b}c}", 0, None, (7, {})),
    ],
)
def test_parse_at_offset(text, start, end, expected):
    """``start`` and ``end`` read the attributes in place, as from a slice."""
    assert parse(text, start=start, end=end) == expected
    end_pos, attrs = parse(text[start:end])
    assert (start + end_pos, attrs) == expected


@pytest.mark.parametrize(
    "text,start,end,pos",
    [
        pytest.param("ab{.a", 2, None, 5, id="unterminated"),
        pytest.param("ab{.a}", 2, 5, 5, id="end-before-close"),
        pytest.param("ab.a}", 2, None, 2, id="no-open"),
        pytest.param("ab{.a!}", 2, None, 5, id="bad-char"),
    ],
)
def test_parse_at_offset_error_position(text, start, end, pos):
    """A ``ParseError`` position is an index in the whole string."""
    with pytest.raises(ParseError) as exc_info:
        parse(text, start=start, end=end)
    assert exc_info.value.pos == pos


@pytest.mark.parametrize("start,end", [(-1, None), (0, -1)])
def test_parse_negative_offset(start, end):
    """Negative offsets are rejected, rather than wrapping around the string."""
    with pytest.raises(ValueError, match="must not be negative"):
        parse("ab}{.c", start=start, end=end)


def test_block_attrs_stop_at_line_end():
    """A block attribute line is parsed to its own end only.

    A comment left open on the line must not run on into the next lines,
    where a `%` would close it and the attributes after it would leak onto the block.
    """
    md = MarkdownIt("commonmark").use(attrs_block_plugin)
    assert md.render("{%a}\n% k=v}\np\n") == "<p>% k=v}\np</p>\n"


@pytest.mark.parametrize(
    "attrs", ["{.a %c%}", "{.a %c}%}", "{.a %c}}%}"], ids=["comment", "brace", "braces"]
)
@pytest.mark.parametrize(
    "rest",
    [
        pytest.param("x" * 10_000, id="text"),
        pytest.param("}" * 10_000, id="braces"),
        pytest.param("%" * 10_000, id="percents"),
    ],
)
def test_parse_at_offset_reads_in_place(attrs, rest):
    """Parsing at an offset reads only the attributes, not the rest of the string.

    Copying or searching the rest of the string at each call is quadratic
    for a caller that parses at many offsets of one long text.
    A `}` in a comment looks ahead only to the `%` that closes the comment.
    """
    text = _ScanCountingStr("ab" + attrs + rest)
    _ScanCountingStr.scanned = 0
    assert parse(text, start=2) == (len(attrs) + 1, {"class": "a"})
    assert _ScanCountingStr.scanned <= 2 * len(attrs)


def _render_seconds(render: Callable[[str], object], source: str) -> float:
    """Time one render in CPU seconds, with the garbage collector and tracer paused.

    CPU time rather than wall time, so other processes on a busy machine do not count;
    with no tracer (``pytest --cov`` sets one), so it does not inflate the times.
    """
    gc_was_enabled = gc.isenabled()
    gc.disable()
    tracer = sys.gettrace()
    sys.settrace(None)
    try:
        start = time.process_time()
        render(source)
        return time.process_time() - start
    finally:
        sys.settrace(tracer)
        if gc_was_enabled:
            gc.enable()


def _assert_linear(
    render: Callable[[str], object], make: Callable[[int], str], n: int
) -> None:
    """Assert that rendering ``make(4 * n)`` takes less than 8 times ``make(n)``.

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
    small_source, large_source = make(n), make(4 * n)
    render(small_source)
    small = large = float("inf")
    spent = 0.0
    for _ in range(20):
        small_sample = _render_seconds(render, small_source)
        large_sample = _render_seconds(render, large_source)
        small, large = min(small, small_sample), min(large, large_sample)
        spent += small_sample + large_sample
        if large < 8 * small or spent > 15:
            break
    assert large < 8 * small, (
        f"{len(small_source)} -> {len(large_source)} characters: "
        f"{small:.4f}s -> {large:.4f}s ({large / small:.1f}x); "
        "the attributes parse is super-linear"
    )


@pytest.mark.timeout(60)
@pytest.mark.parametrize(
    "make",
    [
        pytest.param(lambda n: "[x]{.c}" * n, id="spans"),
        pytest.param(
            lambda n: "[x] " * n,
            id="span-labels",
            # every `[x]` is left as text, which markdown-it-py itself
            # accumulated in quadratic time before 4.3.0
            marks=pytest.mark.skipif(
                tuple(int(part) for part in mdit_version.split(".")[:2]) < (4, 3),
                reason="markdown-it-py < 4.3.0 is quadratic on this input",
            ),
        ),
        pytest.param(lambda n: "[x]{.c " * n, id="spans-unclosed"),
        pytest.param(lambda n: "[a](b){.c}" * n, id="links"),
        pytest.param(lambda n: "![a](b){" * n, id="images-open-brace"),
        pytest.param(lambda n: "`a`{.c}" * n, id="code"),
        pytest.param(lambda n: "[x]{.a}" + "{#b}" * n, id="groups"),
    ],
)
def test_inline_attrs_parse_is_linear(make):
    """Many inline attribute groups (or candidates) in a paragraph parse in linear time.

    Each one copied the rest of the paragraph to parse it,
    so a paragraph of them parsed in quadratic time (seconds at hundreds of kilobytes).
    """
    md = MarkdownIt("commonmark").use(attrs_plugin, spans=True)
    _assert_linear(md.render, make, 8_000)


@pytest.mark.timeout(60)
@pytest.mark.parametrize(
    "make",
    [
        pytest.param(lambda n: "[" + "*a* " * n + "](u)" + "{#b}" * n, id="link"),
        pytest.param(lambda n: "[" + "*a* " * n + "]{.a}" + "{#b}" * n, id="span"),
    ],
)
def test_attrs_groups_after_long_element_is_linear(make):
    """Many attribute groups after an element with many tokens parse in linear time.

    Each group walked back over the element's tokens to find its opening token,
    so the parse was quadratic (seconds at tens of kilobytes).
    """
    md = MarkdownIt("commonmark").use(attrs_plugin, spans=True)
    _assert_linear(md.render, make, 1_000)


def test_attrs_groups_after_element_merge():
    """Successive groups after the same element all apply to its opening token."""
    md = MarkdownIt("commonmark").use(attrs_plugin, spans=True)
    assert md.render("[*a* b](u){#x}{.c}{#y}{.d} [e](v){.f}") == (
        '<p><a href="u" id="y" class="c d"><em>a</em> b</a> '
        '<a href="v" class="f">e</a></p>\n'
    )


def test_stacked_block_attrs_merge():
    """Stacked attribute blocks merge into the block below them.

    Classes accumulate from the top, ending with the block's own class;
    for other names the lowest block wins,
    and names are ordered as in the lowest block, then those new in each block above it.
    Blocks before a closing token are dropped.
    """

    def own_class(state):
        for token in state.tokens:
            if token.type == "heading_open":
                token.attrs["class"] = "own"

    md = MarkdownIt("commonmark").use(attrs_block_plugin)
    md.core.ruler.after("block", "own_class", own_class)
    src = (
        "{#a .a z=1 c=1}\n{c=2 y=2}\n{#b .b x=3}\n# h\n\n{.d onclick=e}\n{.e}\n> {.f}\n"
    )
    tokens = md.parse(src)
    assert tokens[0].attrs == {
        "class": "a b own",
        "id": "b",
        "x": "3",
        "c": "2",
        "y": "2",
        "z": "1",
    }
    assert list(tokens[0].attrs) == ["class", "id", "x", "c", "y", "z"]
    assert md.render(src) == (
        '<h1 class="a b own" id="b" x="3" c="2" y="2" z="1">h</h1>\n'
        '<blockquote class="d e"></blockquote>\n'
    )
    assert tokens[3].meta == {"insecure_attrs": {"onclick": "e"}}


@pytest.mark.timeout(60)
@pytest.mark.parametrize(
    "make,n",
    [
        pytest.param(lambda n: "{#a}\n" * n + "p\n", 64_000, id="ids"),
        pytest.param(lambda n: "> {#a}\n" * n, 64_000, id="ids-in-quote"),
        pytest.param(lambda n: "{.a}\n" * n + "p\n", 64_000, id="classes"),
        pytest.param(
            lambda n: "".join(f"{{k{i}=v}}\n" for i in range(n)) + "p\n",
            1_000,
            id="names",
        ),
    ],
)
def test_block_attrs_resolve_is_linear(make, n):
    """Many attribute blocks resolve in linear time.

    Each block was removed from the token list in turn,
    and each block of a stack merged into the next one,
    carrying all the names and classes above it,
    so many blocks resolved in quadratic time.
    """
    md = MarkdownIt("commonmark").use(attrs_block_plugin)
    _assert_linear(md.render, make, n)


@pytest.mark.parametrize(
    "name",
    [
        "poster",
        "background",
        "cite",
        "data",
        "longdesc",
        "dynsrc",
        "lowsrc",
        "manifest",
        "codebase",
        "classid",
        "code",
        "object",
        "usemap",
        "profile",
        "list",
    ],
)
def test_attrs_sibling_url_attributes_are_validated(name):
    """Sibling URL attributes follow the same policy as href/src."""
    md = MarkdownIt("commonmark").use(attrs_plugin, spans=True)
    html = md.render(f'[x]{{{name}="javascript:alert(1)"}}')
    assert name not in html
    assert "javascript:" not in html


@pytest.mark.parametrize(
    "src",
    [
        '[x]{background="data:image/svg+xml;base64,PHN2Zz4="}',
        '[x]{poster="vbscript:msgbox(1)"}',
        '[x]{cite="data:text/html;base64,PHNjcmlwdD4="}',
    ],
)
def test_attrs_sibling_url_data_and_script_schemes_rejected(src):
    md = MarkdownIt("commonmark").use(attrs_plugin, spans=True)
    html = md.render(src)
    assert html == "<p><span>x</span></p>\n"


@pytest.mark.parametrize(
    "src",
    [
        '[x]{ping="https://example.com javascript:alert(1)"}',
        '[x]{ping="javascript:alert(1) https://example.com"}',
        '[x]{archive="a.jar javascript:alert(1)"}',
        '[x]{srcset="a.png 1x, javascript:alert(1) 2x"}',
        '[x]{srcset="javascript:alert(1), a.png 2x"}',
        '[x]{imagesrcset="a.png 1x, data:image/svg+xml;base64,PHN2Zz4= 2x"}',
    ],
)
def test_attrs_every_url_candidate_is_validated(src):
    """One rejected URL removes ping/archive/srcset/imagesrcset."""
    md = MarkdownIt("commonmark").use(attrs_plugin, spans=True)
    html = md.render(src)
    assert html == "<p><span>x</span></p>\n"


@pytest.mark.parametrize(
    "src,expected",
    [
        (
            '[x]{poster="poster.png" cite="https://example.com"}',
            'poster="poster.png"',
        ),
        (
            '[x]{ping="https://example.com https://example.org"}',
            'ping="https://example.com https://example.org"',
        ),
        (
            '[x]{archive="a.jar b.jar"}',
            'archive="a.jar b.jar"',
        ),
        (
            '[x]{srcset="a.png 1x, b.png 2x"}',
            'srcset="a.png 1x, b.png 2x"',
        ),
        (
            '[x]{srcset="data:image/png;base64,iVBOR 1x, b.png 2x"}',
            "data:image/png;base64,iVBOR",
        ),
        (
            '[x]{imagesrcset="a.png 480w, b.png 800w"}',
            'imagesrcset="a.png 480w, b.png 800w"',
        ),
        ('[x]{usemap="#map" list="choices"}', 'usemap="#map"'),
    ],
)
def test_attrs_sibling_url_attributes_allow_valid_urls(src, expected):
    md = MarkdownIt("commonmark").use(attrs_plugin, spans=True)
    assert expected in md.render(src)
