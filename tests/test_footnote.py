import gc
from pathlib import Path
import re
from textwrap import dedent
import time

from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token
from markdown_it.utils import read_fixture_file
import pytest

from mdit_py_plugins.footnote import footnote_plugin, index

FIXTURE_PATH = Path(__file__).parent.joinpath("fixtures", "footnote.md")


def test_footnote_def():
    md = MarkdownIt()
    src = r"[^a]: xyz"
    tokens = []
    state = StateBlock(src, md, {}, tokens)
    index.footnote_def(state, 0, 1, False)
    assert [t.as_dict() for t in tokens] == [
        {
            "type": "footnote_reference_open",
            "tag": "",
            "nesting": 1,
            "attrs": None,
            "map": [0, 1],
            "level": 0,
            "children": None,
            "content": "",
            "markup": "",
            "info": "",
            "meta": {"label": "a"},
            "block": False,
            "hidden": False,
        },
        {
            "type": "paragraph_open",
            "tag": "p",
            "nesting": 1,
            "attrs": None,
            "map": [0, 1],
            "level": 1,
            "children": None,
            "content": "",
            "markup": "",
            "info": "",
            "meta": {},
            "block": True,
            "hidden": False,
        },
        {
            "type": "inline",
            "tag": "",
            "nesting": 0,
            "attrs": None,
            "map": [0, 1],
            "level": 2,
            "children": [],
            "content": "xyz",
            "markup": "",
            "info": "",
            "meta": {},
            "block": True,
            "hidden": False,
        },
        {
            "type": "paragraph_close",
            "tag": "p",
            "nesting": -1,
            "attrs": None,
            "map": None,
            "level": 1,
            "children": None,
            "content": "",
            "markup": "",
            "info": "",
            "meta": {},
            "block": True,
            "hidden": False,
        },
        {
            "type": "footnote_reference_close",
            "tag": "",
            "nesting": -1,
            "attrs": None,
            "map": None,
            "level": 0,
            "children": None,
            "content": "",
            "markup": "",
            "info": "",
            "meta": {},
            "block": False,
            "hidden": False,
        },
    ]
    assert state.env == {"footnotes": {"refs": {":a": -1}, "list": {}}}


def test_footnote_ref():
    md = MarkdownIt()
    src = r"[^a]"
    tokens = []
    state = StateInline(src, md, {}, tokens)
    state.env = {"footnotes": {"refs": {":a": -1}}}
    index.footnote_ref(state, False)
    # print([t.as_dict() for t in tokens])
    assert [t.as_dict() for t in tokens] == [
        {
            "type": "footnote_ref",
            "tag": "",
            "nesting": 0,
            "attrs": None,
            "map": None,
            "level": 0,
            "children": None,
            "content": "",
            "markup": "",
            "info": "",
            "meta": {"id": 0, "subId": 0, "label": "a"},
            "block": False,
            "hidden": False,
        }
    ]
    assert state.env == {
        "footnotes": {"refs": {":a": 0}, "list": {0: {"label": "a", "count": 1}}}
    }


def test_footnote_inline():
    md = MarkdownIt().use(footnote_plugin)
    src = r"^[a]"
    tokens = []
    state = StateInline(src, md, {}, tokens)
    state.env = {"footnotes": {"refs": {":a": -1}}}
    index.footnote_inline(state, False)
    # print([t.as_dict() for t in tokens])
    assert [t.as_dict() for t in tokens] == [
        {
            "type": "footnote_ref",
            "tag": "",
            "nesting": 0,
            "attrs": None,
            "map": None,
            "level": 0,
            "children": None,
            "content": "",
            "markup": "",
            "info": "",
            "meta": {"id": 0},
            "block": False,
            "hidden": False,
        }
    ]
    assert state.env == {
        "footnotes": {
            "refs": {":a": -1},
            "list": {
                0: {
                    "content": "a",
                    "tokens": [
                        Token(
                            type="text",
                            tag="",
                            nesting=0,
                            attrs=None,
                            map=None,
                            level=0,
                            children=None,
                            content="a",
                            markup="",
                            info="",
                            meta={},
                            block=False,
                            hidden=False,
                        )
                    ],
                }
            },
        }
    }


def test_footnote_tail():
    md = MarkdownIt()

    tokens = [
        Token(
            type="footnote_reference_open",
            tag="",
            nesting=1,
            attrs=None,
            map=None,
            level=0,
            children=None,
            content="",
            markup="",
            info="",
            meta={"label": "a"},
            block=False,
            hidden=False,
        ),
        Token(
            type="paragraph_open",
            tag="p",
            nesting=1,
            attrs=None,
            map=[0, 1],
            level=1,
            children=None,
            content="",
            markup="",
            info="",
            meta={},
            block=True,
            hidden=False,
        ),
        Token(
            type="inline",
            tag="",
            nesting=0,
            attrs=None,
            map=[0, 1],
            level=2,
            children=[],
            content="xyz",
            markup="",
            info="",
            meta={},
            block=True,
            hidden=False,
        ),
        Token(
            type="paragraph_close",
            tag="p",
            nesting=-1,
            attrs=None,
            map=None,
            level=1,
            children=None,
            content="",
            markup="",
            info="",
            meta={},
            block=True,
            hidden=False,
        ),
        Token(
            type="footnote_reference_close",
            tag="",
            nesting=-1,
            attrs=None,
            map=None,
            level=0,
            children=None,
            content="",
            markup="",
            info="",
            meta={},
            block=False,
            hidden=False,
        ),
        Token("other", "", 0),
    ]
    env = {"footnotes": {"refs": {":a": 0}, "list": {0: {"label": "a", "count": 1}}}}
    state = StateBlock("", md, env, tokens)
    index.footnote_tail(state)
    assert state.tokens == [
        Token(
            type="other",
            tag="",
            nesting=0,
            attrs=None,
            map=None,
            level=0,
            children=None,
            content="",
            markup="",
            info="",
            meta={},
            block=False,
            hidden=False,
        ),
        Token(
            type="footnote_block_open",
            tag="",
            nesting=1,
            attrs=None,
            map=None,
            level=0,
            children=None,
            content="",
            markup="",
            info="",
            meta={},
            block=False,
            hidden=False,
        ),
        Token(
            type="footnote_open",
            tag="",
            nesting=1,
            attrs=None,
            map=None,
            level=0,
            children=None,
            content="",
            markup="",
            info="",
            meta={"id": 0, "label": "a"},
            block=False,
            hidden=False,
        ),
        Token(
            type="paragraph_open",
            tag="p",
            nesting=1,
            attrs=None,
            map=[0, 1],
            level=1,
            children=None,
            content="",
            markup="",
            info="",
            meta={},
            block=True,
            hidden=False,
        ),
        Token(
            type="inline",
            tag="",
            nesting=0,
            attrs=None,
            map=[0, 1],
            level=2,
            children=[],
            content="xyz",
            markup="",
            info="",
            meta={},
            block=True,
            hidden=False,
        ),
        Token(
            type="footnote_anchor",
            tag="",
            nesting=0,
            attrs=None,
            map=None,
            level=0,
            children=None,
            content="",
            markup="",
            info="",
            meta={"id": 0, "subId": 0, "label": "a"},
            block=False,
            hidden=False,
        ),
        Token(
            type="paragraph_close",
            tag="p",
            nesting=-1,
            attrs=None,
            map=None,
            level=1,
            children=None,
            content="",
            markup="",
            info="",
            meta={},
            block=True,
            hidden=False,
        ),
        Token(
            type="footnote_close",
            tag="",
            nesting=-1,
            attrs=None,
            map=None,
            level=0,
            children=None,
            content="",
            markup="",
            info="",
            meta={},
            block=False,
            hidden=False,
        ),
        Token(
            type="footnote_block_close",
            tag="",
            nesting=-1,
            attrs=None,
            map=None,
            level=0,
            children=None,
            content="",
            markup="",
            info="",
            meta={},
            block=False,
            hidden=False,
        ),
    ]


def test_plugin_render():
    md = MarkdownIt().use(footnote_plugin)
    text = md.render(
        dedent(
            """\
    [^1] ^[a] [^a] [^a]

    [^1]: abc
    [^a]: xyz
    """
        )
    )
    assert text == (
        dedent(
            """\
    <p><sup class="footnote-ref"><a href="#fn1" id="fnref1">[1]</a></sup> <sup class="footnote-ref"><a href="#fn2" id="fnref2">[2]</a></sup> <sup class="footnote-ref"><a href="#fn3" id="fnref3">[3]</a></sup> <sup class="footnote-ref"><a href="#fn3" id="fnref3:1">[3:1]</a></sup></p>
    <hr class="footnotes-sep" />
    <section class="footnotes">
    <ol class="footnotes-list">
    <li id="fn1" class="footnote-item"><p>abc <a href="#fnref1" class="footnote-backref">↩︎</a></p>
    </li>
    <li id="fn2" class="footnote-item"><p>a <a href="#fnref2" class="footnote-backref">↩︎</a></p>
    </li>
    <li id="fn3" class="footnote-item"><p>xyz <a href="#fnref3" class="footnote-backref">↩︎</a> <a href="#fnref3:1" class="footnote-backref">↩︎</a></p>
    </li>
    </ol>
    </section>
    """
        )
    )


@pytest.mark.parametrize("move_to_end", [False, True])
@pytest.mark.parametrize(
    "source,contents,counts",
    [
        (
            "^[outer [^named]]\n\n[^named]: named body",
            ["outer [^named]", "named"],
            [None, 1],
        ),
        (
            "^[outer [^named]] again[^named]\n\n[^named]: named body",
            ["outer [^named]", "named"],
            [None, 2],
        ),
        ("^[outer ^[inner]]", ["outer ^[inner]", "inner"], [None, None]),
        (
            "^[outer ^[middle ^[inner]]]",
            ["outer ^[middle ^[inner]]", "middle ^[inner]", "inner"],
            [None, None, None],
        ),
        (
            "^[first] ^[outer [^named]] again[^named]\n\n[^named]: named body",
            ["first", "outer [^named]", "named"],
            [None, None, 2],
        ),
        (
            "before[^named] ^[outer[^named]]\n\n[^named]: named body",
            ["named", "outer[^named]"],
            [2, None],
        ),
        (
            "^[first] again[^named]\n\n[^named]: named body",
            ["first", "named"],
            [None, 1],
        ),
    ],
)
def test_inline_footnote_ids(
    source: str, contents: list[str], counts: list[int | None], move_to_end: bool
) -> None:
    md = MarkdownIt().use(footnote_plugin, move_to_end=move_to_end)
    env = {}
    tokens = md.parse(source, env)
    notes = env["footnotes"]["list"]
    assert list(notes) == list(range(len(contents)))
    assert [
        note.get("content", note.get("label")) for note in notes.values()
    ] == contents
    assert [note.get("count") for note in notes.values()] == counts

    if move_to_end:
        rendered = md.renderer.render(tokens, md.options, env)
        identifiers = re.findall(r'\bid="([^"]+)"', rendered)
        targets = re.findall(r'\bhref="#([^"]+)"', rendered)
        assert len(identifiers) == len(set(identifiers))
        assert set(targets) <= set(identifiers)
        if "named" in contents:
            assert "named body" in rendered


@pytest.mark.parametrize(
    "doc_id,ident",
    [
        pytest.param('"><xss>', "-&quot;&gt;&lt;xss&gt;-", id="tag-breakout"),
        pytest.param('a" onxss="1', "-a&quot; onxss=&quot;1-", id="quote-breakout"),
        # benign: the same attribute value as before, now well-formed
        pytest.param("a&b", "-a&amp;b-", id="ampersand"),
        pytest.param("doc1", "-doc1-", id="plain"),
    ],
)
def test_doc_id_is_escaped(doc_id: str, ident: str) -> None:
    """``env["docId"]`` must not break out of the ``id`` and ``href`` attributes.

    The anchor name is interpolated into ``id="fn..."``, ``id="fnref..."`` and
    ``href="#fn..."`` by the footnote renderers, and used to be emitted as
    given, so a ``docId`` taken from document text injected markup even with
    ``html=False``.
    """
    md = MarkdownIt("commonmark", {"html": False}).use(footnote_plugin)
    md.options["xhtmlOut"] = False
    text = md.render("r[^a]\n\n[^a]: n\n", {"docId": doc_id})
    assert text == (
        '<p>r<sup class="footnote-ref">'
        f'<a href="#fn{ident}1" id="fnref{ident}1">[1]</a></sup></p>\n'
        '<hr class="footnotes-sep">\n'
        '<section class="footnotes">\n'
        '<ol class="footnotes-list">\n'
        f'<li id="fn{ident}1" class="footnote-item"><p>n '
        f'<a href="#fnref{ident}1" class="footnote-backref">\u21a9\ufe0e</a></p>\n'
        "</li>\n"
        "</ol>\n"
        "</section>\n"
    )


def test_doc_id_is_escaped_for_overriding_renderers() -> None:
    """A replacement renderer that keeps the default anchor name rule is covered too.

    Replacing ``footnote_ref``, ``footnote_open`` or ``footnote_anchor`` is how
    markdown-it-footnote documents customising the output, and such a renderer
    interpolates the name as it gets it, so the name must already be escaped.
    """
    md = MarkdownIt().use(footnote_plugin)

    def footnote_ref(self, tokens, idx, options, env):
        ident = self.rules["footnote_anchor_name"](tokens, idx, options, env)
        return f'<a href="#fn{ident}">*</a>'

    md.add_render_rule("footnote_ref", footnote_ref)
    text = md.render("r[^a]\n\n[^a]: n\n", {"docId": '"><img src=x>'})
    assert "<img" not in text
    assert '<a href="#fn-&quot;&gt;&lt;img src=x&gt;-1">*</a>' in text


def _render_seconds(md: MarkdownIt, source: str) -> float:
    gc_was_enabled = gc.isenabled()
    gc.disable()
    try:
        start = time.process_time()
        md.render(source)
        return time.process_time() - start
    finally:
        if gc_was_enabled:
            gc.enable()


@pytest.mark.timeout(60)
def test_unclosed_refs_are_linear():
    """Many unclosed ``[^`` openings parse in linear time.

    Each ``[^`` used to scan the rest of the paragraph for ``]``, a space or a
    newline, so a run of openings with no closing character was quadratic.
    """
    md = MarkdownIt("commonmark").use(footnote_plugin)
    unit = "[^"
    tail = "\n\n[^a]: x"
    small_run = 1000
    small_source = unit * small_run + tail
    large_source = unit * (4 * small_run) + tail
    md.render(small_source)
    small = large = float("inf")
    spent = 0.0
    for _ in range(20):
        small_sample = _render_seconds(md, small_source)
        large_sample = _render_seconds(md, large_source)
        if small_sample > 0:
            small = min(small, small_sample)
        large = min(large, large_sample)
        spent += small_sample + large_sample
        if (small != float("inf") and large < 8 * small) or spent > 15:
            break
    limit = 0.05 if small == float("inf") else max(8 * small, 0.05)
    ratio = f" ({large / small:.1f}x)" if small != float("inf") and small > 0 else ""
    assert large < limit, (
        f"{small_run} x {unit!r}: {small:.4f}s, {4 * small_run} x: {large:.4f}s{ratio}"
    )


@pytest.mark.parametrize("line,title,input,expected", read_fixture_file(FIXTURE_PATH))
def test_all(line, title, input, expected):
    md = MarkdownIt().use(
        footnote_plugin, always_match_refs="ALWAYS_MATCH-REFS" in title
    )
    if "DISABLE-CODEBLOCKS" in title:
        md.disable("code")
    md.options["xhtmlOut"] = False
    text = md.render(input)
    print(text)
    assert text.rstrip().replace("↩︎", "<-").replace(
        "↩", "<-"
    ) == expected.rstrip().replace("↩︎", "<-").replace("↩", "<-")
