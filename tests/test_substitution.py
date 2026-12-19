import gc
from pathlib import Path
from textwrap import dedent
import time

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline
from markdown_it.utils import read_fixture_file
import pytest

# from markdown_it.token import Token
from mdit_py_plugins.substitution import substitution_plugin

FIXTURE_PATH = Path(__file__).parent.joinpath("fixtures", "substitution.md")


@pytest.mark.parametrize("line,title,input,expected", read_fixture_file(FIXTURE_PATH))
def test_fixtures(line, title, input, expected):
    md = MarkdownIt("commonmark").enable("table").use(substitution_plugin)
    text = md.render(input)
    print(text)
    assert text.rstrip() == expected.rstrip()


def test_tokens(data_regression):
    md = MarkdownIt().use(substitution_plugin)
    tokens = md.parse(
        dedent(
            """\
    {{ block }}

    a {{ inline }} b
    """
        )
    )
    data_regression.check([t.as_dict() for t in tokens])


def test_inline_pos_max():
    """Inline substitution must not scan or match past state.posMax."""
    md = MarkdownIt("commonmark").use(substitution_plugin)

    src = "{{ a }}"
    tokens = []
    state = StateInline(src, md, {}, tokens)
    state.posMax = 6
    md.inline.tokenize(state)
    assert [(t.type, t.content) for t in tokens] == [("text", "{{ a }")]
    assert state.pos == 6

    # Re-parsing the same state with a wider posMax must match.
    tokens.clear()
    state.pos = 0
    state.posMax = 7
    md.inline.tokenize(state)
    assert [(t.type, t.content) for t in tokens] == [("substitution_inline", "a")]
    assert state.pos == 7

    # Narrowing posMax again after a cached match must reject the out-of-bounds closer.
    tokens.clear()
    state.pos = 0
    state.posMax = 6
    md.inline.tokenize(state)
    assert [(t.type, t.content) for t in tokens] == [("text", "{{ a }")]
    assert state.pos == 6


@pytest.mark.parametrize(
    ("start_delim", "end_delim", "src"),
    [
        ("", "}", "a }}"),
        ("{", "", "{{a"),
        ("{{", "}", "{{{{ a }}"),
    ],
)
def test_inline_non_single_char_delimiters_do_not_match(start_delim, end_delim, src):
    """Pin current behavior: non-single-character delimiters do not match inline."""
    md = MarkdownIt("commonmark").use(
        substitution_plugin, start_delimiter=start_delim, end_delimiter=end_delim
    )
    assert md.renderInline(src) == src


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
@pytest.mark.parametrize(
    "unit",
    [
        pytest.param("\n{{ } ", id="newline-unclosed"),
        pytest.param("![{{](x){{ } ", id="image-alt-single-close"),
    ],
)
def test_inline_unclosed_is_linear(unit):
    """Repeated unclosed ``{{`` openings parse in linear time."""
    md = MarkdownIt("commonmark").use(substitution_plugin)
    small_run = 3000
    small_source = unit * small_run
    large_source = unit * (4 * small_run)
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
