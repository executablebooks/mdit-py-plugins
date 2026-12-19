from __future__ import annotations

from weakref import WeakKeyDictionary

from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock
from markdown_it.rules_inline import StateInline

from mdit_py_plugins.utils import is_code_block


class _FindCache:
    """``state.src.find(sub, pos, maximum)``, memoized per ``StateInline``.

    Keyed by ``StateInline`` rather than a single-entry slot so nested inline
    parses (such as image alt text) never evict the outer source's entry and
    forward searches within compatible ``posMax`` bounds avoid rescanning.
    """

    __slots__ = ("_entries", "_sub", "_sub_len")

    def __init__(self, sub: str) -> None:
        self._sub = sub
        self._sub_len = len(sub)
        self._entries: WeakKeyDictionary[StateInline, tuple[str, int, int, int]] = (
            WeakKeyDictionary()
        )

    def find(self, state: StateInline, pos: int, maximum: int) -> int:
        src = state.src
        entry = self._entries.get(state)
        if entry is not None:
            e_src, e_pos, e_max, e_found = entry
            if e_src is src and e_pos <= pos:
                if e_found == -1:
                    if maximum <= e_max:
                        return -1
                elif pos <= e_found:
                    return e_found if e_found + self._sub_len <= maximum else -1

        found = src.find(self._sub, pos, maximum)
        self._entries[state] = (src, pos, maximum, found)
        return found


def substitution_plugin(
    md: MarkdownIt, start_delimiter: str = "{", end_delimiter: str = "}"
) -> None:
    """A plugin to create substitution tokens.

    These, token should be handled by the renderer.

    Example::

        {{ block }}

        a {{ inline }} b

    """
    valid_delims = len(start_delimiter) == 1 and len(end_delimiter) == 1
    open_delim = start_delimiter * 2
    close_delim = end_delimiter * 2
    close_finder = _FindCache(close_delim)

    def _substitution_inline(state: StateInline, silent: bool) -> bool:
        if not valid_delims:
            return False

        maximum = state.posMax
        if not state.src.startswith(open_delim, state.pos, maximum):
            return False

        pos = state.pos + 2
        end = close_finder.find(state, pos, maximum)
        if end == -1:
            return False

        text = state.src[pos:end].strip()
        state.pos = end + 2

        if silent:
            return True

        token = state.push("substitution_inline", "span", 0)
        token.block = False
        token.content = text
        token.attrSet("class", "substitution")
        token.attrSet("text", text)
        token.markup = f"{start_delimiter}{end_delimiter}"

        return True

    def _substitution_block(
        state: StateBlock, startLine: int, endLine: int, silent: bool
    ) -> bool:
        if is_code_block(state, startLine):
            return False

        startPos = state.bMarks[startLine] + state.tShift[startLine]
        end = state.eMarks[startLine]

        lineText = state.src[startPos:end].strip()

        try:
            if (
                lineText[0] != start_delimiter
                or lineText[1] != start_delimiter
                or lineText[-1] != end_delimiter
                or lineText[-2] != end_delimiter
                or len(lineText) < 5
            ):
                return False
        except IndexError:
            return False

        text = lineText[2:-2].strip()

        # special case if multiple on same line, e.g. {{a}}{{b}}
        if (end_delimiter * 2) in text:
            return False

        state.line = startLine + 1

        if silent:
            return True

        token = state.push("substitution_block", "div", 0)
        token.block = True
        token.content = text
        token.attrSet("class", "substitution")
        token.attrSet("text", text)
        token.markup = f"{start_delimiter}{end_delimiter}"
        token.map = [startLine, state.line]

        return True

    md.block.ruler.before("fence", "substitution_block", _substitution_block)
    md.inline.ruler.before("escape", "substitution_inline", _substitution_inline)
