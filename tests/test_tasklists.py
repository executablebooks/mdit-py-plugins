from pathlib import Path
import re
from textwrap import dedent
import time

from markdown_it import MarkdownIt
from markdown_it.utils import read_fixture_file
import pytest

from mdit_py_plugins.tasklists import tasklists_plugin

FIXTURE_PATH = Path(__file__).parent.joinpath("fixtures", "tasklists.md")


def test_plugin_parse(data_regression):
    md = MarkdownIt().use(tasklists_plugin)
    tokens = md.parse(
        dedent(
            """\
    * [ ] Task incomplete
    * [x] Task complete
      * [ ] Indented task incomplete
      * [x] Indented task complete
    """
        )
    )
    data_regression.check([t.as_dict() for t in tokens])


@pytest.mark.parametrize("line,title,input,expected", read_fixture_file(FIXTURE_PATH))
def test_all(line, title, input, expected):
    md = MarkdownIt("commonmark").use(tasklists_plugin)
    md.options["xhtmlOut"] = False
    text = md.render(input)
    print(text)
    assert text.rstrip() == expected.rstrip()


@pytest.mark.parametrize(
    "source,label",
    [
        pytest.param(
            "- [ ] <img src=x onerror=alert(1)>\n",
            " &lt;img src=x onerror=alert(1)&gt;",
            id="raw-html",
        ),
        pytest.param("- [x] a & b\n", " a &amp; b", id="ampersand"),
        pytest.param("- [ ] plain task\n", " plain task", id="plain"),
        pytest.param("- [ ]\tplain task\n", "\tplain task", id="tab-unchecked"),
        pytest.param("- [x]\tplain task\n", "\tplain task", id="tab-checked"),
    ],
)
def test_label_after_is_escaped(source, label):
    """The ``label_after`` label must not carry raw HTML from the source (#143).

    The label is built from the item's source text and emitted as an
    ``html_inline`` token, so it used to bypass ``html=False``.
    """
    md = MarkdownIt("commonmark", {"html": False}).use(
        tasklists_plugin, label=True, label_after=True
    )
    text = re.sub(r"task-item-[0-9a-f-]+", "task-item-ID", md.render(source))
    checked = ' checked="checked"' if source.startswith("- [x]") else ""
    assert text == (
        '<ul class="contains-task-list">\n'
        '<li class="task-list-item"><input class="task-list-item-checkbox"'
        f'{checked} disabled="disabled" type="checkbox" id="task-item-ID">'
        f'<label class="task-list-item-label" for="task-item-ID">{label}</label>'
        "</li>\n</ul>\n"
    )


def test_label_after_entity_is_shown_literally():
    """The ``label_after`` label is the item's raw source text, escaped (#143).

    So a source entity is shown as written (``&amp;``), not decoded.
    Only the label is asserted: the inline children before the last one
    are also rendered outside the label, which is a separate, existing issue.
    """
    md = MarkdownIt("commonmark", {"html": False}).use(
        tasklists_plugin, label=True, label_after=True
    )
    labels = re.findall(r"<label [^>]*>(.*?)</label>", md.render("- [ ] a &amp; b\n"))
    assert labels == [" a &amp;amp; b"]


@pytest.mark.timeout(60)
def test_flat_task_list_stays_linear():
    """The core rule must not re-scan the tokens before each item.

    It walked back over the whole token stream to find the list a task item
    belongs to, so a flat list of n items cost O(n**2): 8000 items (62 KiB of
    Markdown) took 17.4s, against 0.6s for the same source without the plugin.
    The budget is a multiple of that plugin-free parse, so it does not depend
    on how fast the machine is.
    """
    source = "- [ ] a\n" * 3000
    MarkdownIt("commonmark").render("- [ ] warm up\n")

    start = time.perf_counter()
    MarkdownIt("commonmark").render(source)
    baseline = time.perf_counter() - start

    md = MarkdownIt("commonmark").use(tasklists_plugin)
    start = time.perf_counter()
    md.render(source)
    elapsed = time.perf_counter() - start

    assert elapsed < baseline * 5, (
        f"3000 task items took {elapsed:.3f}s, {elapsed / baseline:.1f}x the "
        f"{baseline:.3f}s parse without the plugin; the rule is super-linear"
    )
