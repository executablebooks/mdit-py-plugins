from pathlib import Path
import time

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token
from markdown_it.utils import read_fixture_file
import pytest

from mdit_py_plugins.myst_role import myst_role_plugin
from mdit_py_plugins.myst_role.index import myst_role

FIXTURE_PATH = Path(__file__).parent.joinpath("fixtures", "myst_role.md")


def test_basic():
    md = MarkdownIt().use(myst_role_plugin)
    src = "{abc}``` a ```"
    tokens = md.parse(src)
    print(tokens)
    assert tokens == [
        Token(
            type="paragraph_open",
            tag="p",
            nesting=1,
            attrs=None,
            map=[0, 1],
            level=0,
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
            level=1,
            children=[
                Token(
                    type="myst_role",
                    tag="",
                    nesting=0,
                    attrs=None,
                    map=None,
                    level=0,
                    children=None,
                    content=" a ",
                    markup="",
                    info="",
                    meta={"name": "abc"},
                    block=False,
                    hidden=False,
                )
            ],
            content="{abc}``` a ```",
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
            level=0,
            children=None,
            content="",
            markup="",
            info="",
            meta={},
            block=True,
            hidden=False,
        ),
    ]


@pytest.mark.parametrize("line,title,input,expected", read_fixture_file(FIXTURE_PATH))
def test_all(line, title, input, expected):
    md = MarkdownIt("commonmark").use(myst_role_plugin)
    md.options["xhtmlOut"] = False
    text = md.render(input)
    print(text)
    assert text.rstrip() == expected.rstrip()


def test_myst_role_respects_pos_max():
    md = MarkdownIt("commonmark").use(myst_role_plugin)
    src = "{a}`foo` `bar`"
    state_bounded = StateInline(src, md, {}, [])
    state_bounded.pos = 0
    state_bounded.posMax = 7
    assert myst_role(state_bounded, False) is False

    state_exact = StateInline(src, md, {}, [])
    state_exact.pos = 0
    state_exact.posMax = 8
    assert myst_role(state_exact, False) is True
    assert state_exact.pos == 8

    # Name ending at posMax must not scan past posMax.
    state_name = StateInline("{a}`x`", md, {}, [])
    state_name.pos = 0
    state_name.posMax = 3
    assert myst_role(state_name, False) is False

    assert (
        md.render("[{a}`foo`](https://example.com)").strip()
        == '<p><a href="https://example.com"><code class="myst role">{a}[foo]</code></a></p>'
    )


def test_myst_role_closing_tick_matching():
    md = MarkdownIt("commonmark").use(myst_role_plugin)
    assert (
        md.render("{a}`x`").strip()
        == '<p><code class="myst role">{a}[x]</code></p>'
    )
    assert (
        md.render("{a}``x`y```").strip()
        == '<p><code class="myst role">{a}[x`y]</code>`</p>'
    )
    assert md.render("{a}``").strip() == "<p>{a}``</p>"
    assert md.render("{a}`` ").strip() == "<p>{a}``</p>"
    assert (
        md.render("{a}` `").strip()
        == '<p><code class="myst role">{a}[ ]</code></p>'
    )
    # Reuse the same MarkdownIt instance across distinct inputs.
    assert (
        md.render("{b}`second`").strip()
        == '<p><code class="myst role">{b}[second]</code></p>'
    )


def test_myst_role_linear_scaling_non_role_triggers():
    md = MarkdownIt("commonmark").use(myst_role_plugin)
    t0 = time.perf_counter()
    md.render("{" * 4_000)
    t_small = time.perf_counter() - t0

    t0 = time.perf_counter()
    md.render("{" * 16_000)
    t_large = time.perf_counter() - t0

    assert t_large < 0.5
    if t_small > 0.001:
        assert t_large < t_small * 8


def test_myst_role_linear_scaling_unclosed_roles():
    md = MarkdownIt("commonmark").use(myst_role_plugin)
    payload_small = "".join(f"{{a}}{'`' * i} " for i in range(200, 1, -1))
    payload_large = "".join(f"{{a}}{'`' * i} " for i in range(400, 1, -1))

    t0 = time.perf_counter()
    md.render(payload_small)
    t_small = time.perf_counter() - t0

    t0 = time.perf_counter()
    md.render(payload_large)
    t_large = time.perf_counter() - t0

    assert t_large < 0.5
    if t_small > 0.001:
        assert t_large < t_small * 8
