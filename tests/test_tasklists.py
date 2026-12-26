from pathlib import Path
import re
from textwrap import dedent

from markdown_it import MarkdownIt
from markdown_it.rules_core import StateCore
from markdown_it.utils import read_fixture_file
import pytest

from mdit_py_plugins.attrs import attrs_block_plugin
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


@pytest.mark.parametrize("existing_marker", ["", " .contains-task-list"])
def test_preserve_task_list_classes(existing_marker: str) -> None:
    md = MarkdownIt().use(attrs_block_plugin).use(tasklists_plugin)
    text = md.render(
        f"{{.shopping{existing_marker} #today}}\n"
        "- [ ] buy fruit\n"
        "  - [x] almonds\n"
        "- [x] buy milk\n\n"
        "{.normal #other}\n"
        "- regular item\n"
    )
    assert '<ul id="today" class="shopping contains-task-list">' in text
    assert '<ul class="contains-task-list">' in text
    assert '<ul id="other" class="normal">' in text


@pytest.mark.parametrize("enabled", [False, True])
def test_preserve_task_item_classes(enabled: bool) -> None:
    md = MarkdownIt().use(tasklists_plugin, enabled=enabled)

    def add_item_attributes(state: StateCore) -> None:
        for token in state.tokens:
            if token.type == "list_item_open":
                token.attrSet("class", "priority task-list-item")
                token.attrSet("data-status", "today")

    md.core.ruler.before("github-tasklists", "item_attributes", add_item_attributes)
    text = md.render("- [x] buy milk\n- regular item\n")
    classes = (
        "priority task-list-item enabled" if enabled else "priority task-list-item"
    )
    assert f'<li class="{classes}" data-status="today"><input' in text
    assert (
        '<li class="priority task-list-item" data-status="today">regular item</li>'
        in text
    )
