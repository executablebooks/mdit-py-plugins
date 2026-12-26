"""Tests for the GFM autolink extension plugin."""

import gc
from pathlib import Path
import time

from markdown_it import MarkdownIt
from markdown_it.utils import read_fixture_file
import pytest

from mdit_py_plugins.gfm_autolink import gfm_autolink_plugin

# The plugin needs markdown-it-py >= 4.1.0 (it raises RuntimeError below that);
# the guard itself is tested in test_mdit_version_guard.py, on every version.
pytest.importorskip("markdown_it", minversion="4.1.0")

FIXTURE_PATH = Path(__file__).parent.joinpath("fixtures", "gfm_autolink.md")


@pytest.mark.parametrize("line,title,input,expected", read_fixture_file(FIXTURE_PATH))
def test_gfm_autolink_fixtures(line, title, input, expected):
    md = MarkdownIt("commonmark").use(gfm_autolink_plugin)
    md.options.xhtmlOut = False
    text = md.render(input)
    try:
        assert text.rstrip() == expected.rstrip()
    except AssertionError:
        print(text)
        raise


@pytest.mark.parametrize(
    "source",
    [
        "a http://example.com b",
        "a www.example.com b",
        "a mailto:me@example.com b",
        "a me@example.com b",
    ],
)
def test_rejected_link_keeps_its_text(source):
    """A URL that ``validateLink`` rejects is left as plain text."""
    md = MarkdownIt("commonmark").use(gfm_autolink_plugin)
    md.validateLink = lambda url: False
    assert md.render(source) == f"<p>{source}</p>\n"


def test_www_after_a_rolled_back_parse():
    """A rule may tokenize ahead and roll back; a www. it passed still links.

    The www. rule keeps the scan of a host-name run for the www. inside it, so
    the result must not depend on the order in which positions are visited.
    """

    def parse_ahead(state, silent):
        if silent or state.src[state.pos] != "!":
            return False
        pos, n_tokens, pending = state.pos, len(state.tokens), state.pending
        state.pos = pos + 1
        state.md.inline.tokenize(state)
        del state.tokens[n_tokens:]
        state.pos, state.pending = pos, pending
        return False

    md = MarkdownIt("commonmark").use(gfm_autolink_plugin)
    md.inline.ruler.before("text", "parse_ahead", parse_ahead)
    md.inline.add_terminator_char("!")
    assert md.render("! www.good.com www.a_b") == (
        '<p>! <a href="http://www.good.com">www.good.com</a> www.a_b</p>\n'
    )


def _cpu_seconds(md: MarkdownIt, source: str) -> float:
    start = time.process_time()
    md.render(source)
    return time.process_time() - start


# This plugin cannot join the superlinear-time guard in test_redos.py, which runs
# on markdown-it-py 3.0.0 too (where the plugin refuses to load), so its cases
# live here. Rather than an absolute budget, which coverage tracing (several
# times slower, more so on PyPy) and a busy machine both break, each case
# compares the input at n with the input at 4n: about 4x the time is linear,
# a rescan costs about 16x.
@pytest.mark.timeout(120)
@pytest.mark.parametrize(
    "make,n",
    [
        # every ':' back-scanned the pending text for a protocol name
        pytest.param(lambda n: ":" * n, 5_000, id="protocol-colons"),
        # every trailing ')' was weighed against all the '(' before it
        pytest.param(lambda n: "www.a.com/" + ")" * n, 12_500, id="www-close-parens"),
        # a link label is scanned silently, and each www. in it was matched to
        # the end of the run before the rule gave up
        pytest.param(lambda n: "[" + "www.a.b*" * n, 1_000, id="label-www"),
        # each www. in a host name that fails on its underscores rescanned the rest
        pytest.param(lambda n: "www.a_" * n + "! x", 1_000, id="www-uscore"),
        # the same, with '<' as a host-name character
        pytest.param(lambda n: "www.a.b<_" * n + " x", 500, id="lt-www"),
        # each www. in a host name that passes rescanned the rest of it, to be
        # cut back at its first '<' (with underscores in its last two labels, a
        # domain passes only at the end of the input, with more than ten dots)
        pytest.param(lambda n: "www.a.b<_" * n, 500, id="lt-www-end"),
        # the same, without underscores
        pytest.param(lambda n: "www.a<~" * n, 500, id="lt-www-tilde"),
        # each www. URL ran on to the next space, then was cut back at '<'
        pytest.param(lambda n: "www.a.b!<_" * n, 900, id="www-extend-lt"),
        # the same for http:// URLs
        pytest.param(lambda n: "_http://a.b!<" * n, 900, id="http-extend-lt"),
    ],
)
def test_autolink_scan_is_linear(make, n):
    """Four times the input takes about four times as long, not sixteen."""
    md = MarkdownIt("commonmark").use(gfm_autolink_plugin)
    small_source, large_source = make(n), make(4 * n)
    small = large = float("inf")
    # CPU time, best of three, alternating the sizes and without garbage
    # collection, so that neither a busy machine nor a collection skews one side
    gc_enabled = gc.isenabled()
    gc.disable()
    try:
        for _ in range(3):
            small = min(small, _cpu_seconds(md, small_source))
            large = min(large, _cpu_seconds(md, large_source))
    finally:
        if gc_enabled:
            gc.enable()
    assert large < 8 * small + 0.01, (
        f"{len(small_source)} -> {len(large_source)} characters took "
        f"{small:.3f}s -> {large:.3f}s; the autolink rules are rescanning the input"
    )
