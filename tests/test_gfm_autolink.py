"""Tests for the GFM autolink extension plugin."""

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


# This plugin cannot join the superlinear-time guard in test_redos.py, which runs
# on markdown-it-py 3.0.0 too (where the plugin refuses to load), so its cases
# live here. Budget as there: safe threshold relaxed for CI.
_BUDGET_SECONDS = 1.0


@pytest.mark.timeout(10)
@pytest.mark.parametrize(
    "source",
    [
        # every ':' back-scans the pending text for a protocol name
        pytest.param(":" * 5_000, id="protocol-colons"),
        # every trailing ')' is weighed against the '(' before it
        pytest.param("www.a.com/" + ")" * 50_000, id="www-close-parens"),
    ],
)
def test_autolink_scan_is_linear(source):
    """A run of trigger characters costs O(1) each, not a rescan of the input."""
    md = MarkdownIt("commonmark").use(gfm_autolink_plugin)
    start = time.perf_counter()
    md.render(source)
    elapsed = time.perf_counter() - start
    assert elapsed < _BUDGET_SECONDS, (
        f"{len(source)} characters took {elapsed:.3f}s; "
        "the autolink rules are rescanning the input"
    )
