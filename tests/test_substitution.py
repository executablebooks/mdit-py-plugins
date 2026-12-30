import gc
from pathlib import Path
import sys
from textwrap import dedent
import time

from markdown_it import MarkdownIt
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


def _render_seconds(md: MarkdownIt, source: str) -> float:
    """Time one render, with the garbage collector and the tracer paused.

    With no tracer (``pytest --cov`` sets one), so it does not inflate the times.
    """
    gc_was_enabled = gc.isenabled()
    gc.disable()
    tracer = sys.gettrace()
    sys.settrace(None)
    try:
        start = time.perf_counter()
        md.render(source)
        return time.perf_counter() - start
    finally:
        sys.settrace(tracer)
        if gc_was_enabled:
            gc.enable()


@pytest.mark.timeout(120)
def test_inline_closing_scan_is_linear():
    """Every ``{{`` searched the rest of the source for a closing ``}}``.

    A paragraph of openings with no closing delimiter after them was quadratic in
    their number (12 KB took about 21 s).
    Instead of asserting a time budget, which depends on how fast the machine is,
    the render is compared with the same source parsed without the plugin, which
    walks these characters one at a time anyway: about 1x now, hundreds of times
    that before.
    The two are timed in alternation, keeping the fastest of each and stopping
    once the ratio holds, so one slow sample does not fail the test, while a
    quadratic parse is slow on every sample.
    """
    # an opening `{{` at every offset, over `}` that never pair into a closing one
    source = "{" * 4_000 + "}y" * 4_000
    with_plugin = MarkdownIt("commonmark").use(substitution_plugin)
    without = MarkdownIt("commonmark")
    best_with = best_without = float("inf")
    spent = 0.0
    for attempt in range(10):
        sample_with = _render_seconds(with_plugin, source)
        sample_without = _render_seconds(without, source)
        best_with = min(best_with, sample_with)
        best_without = min(best_without, sample_without)
        spent += sample_with + sample_without
        # at least two rounds, so neither best time is a cold, first render
        if (attempt and best_with < 4 * best_without) or spent > 20:
            break
    assert best_with < 4 * best_without, (
        f"{len(source)} characters took {best_with:.3f}s with the plugin and "
        f"{best_without:.3f}s without ({best_with / best_without:.1f}x); "
        "the closing-delimiter scan is rescanning the source"
    )
