from __future__ import annotations

from bisect import bisect_left
from collections.abc import Sequence
import re
from typing import TYPE_CHECKING
from weakref import WeakKeyDictionary

from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml
from markdown_it.rules_inline import StateInline

if TYPE_CHECKING:
    from markdown_it.renderer import RendererProtocol
    from markdown_it.token import Token
    from markdown_it.utils import EnvType, OptionsDict

VALID_NAME_PATTERN = re.compile(r"\{([a-zA-Z0-9_\-+:]+)\}")


class _BacktickRunIndex:
    """Index of maximal backtick runs in a source string for O(log N) closing-tick lookup."""

    __slots__ = ("_count", "_size", "_starts", "_tree")

    def __init__(self, src: str) -> None:
        starts: list[int] = []
        lengths: list[int] = []
        pos = 0
        end = len(src)
        while True:
            run_start = src.find("`", pos)
            if run_start == -1:
                break
            run_end = run_start + 1
            while run_end < end and src[run_end] == "`":
                run_end += 1
            starts.append(run_start)
            lengths.append(run_end - run_start)
            pos = run_end

        count = len(starts)
        self._starts = starts
        self._count = count
        if count == 0:
            self._size = 0
            self._tree: list[int] = []
            return

        size = 1 << (count - 1).bit_length()
        tree = [0] * (2 * size)
        tree[size : size + count] = lengths
        for i in range(size - 1, 0, -1):
            left = tree[i << 1]
            right = tree[(i << 1) | 1]
            tree[i] = left if left >= right else right
        self._size = size
        self._tree = tree

    def find_closing(self, min_start: int, limit: int, min_len: int) -> int:
        """Return the earliest run start >= min_start with length >= min_len fitting within limit, or -1."""
        if self._count == 0 or self._tree[1] < min_len:
            return -1
        idx = bisect_left(self._starts, min_start)
        if idx >= self._count:
            return -1

        node = self._size + idx
        while self._tree[node] < min_len:
            if (node & (node + 1)) == 0:
                return -1
            while node & 1:
                node >>= 1
            node += 1

        while node < self._size:
            left = node << 1
            node = left if self._tree[left] >= min_len else left + 1

        run_start = self._starts[node - self._size]
        return run_start if run_start + min_len <= limit else -1


_BACKTICK_INDEX: WeakKeyDictionary[StateInline, _BacktickRunIndex] = WeakKeyDictionary()


def _backtick_index(state: StateInline) -> _BacktickRunIndex:
    index = _BACKTICK_INDEX.get(state)
    if index is None:
        index = _BacktickRunIndex(state.src)
        _BACKTICK_INDEX[state] = index
    return index


def myst_role_plugin(md: MarkdownIt) -> None:
    """Parse ``{role-name}`content```"""
    md.inline.ruler.before("backticks", "myst_role", myst_role)
    md.add_render_rule("myst_role", render_myst_role)


def myst_role(state: StateInline, silent: bool) -> bool:
    # note ``\{`` escaping is handled by the core ``escape`` rule,
    # which runs before this rule
    src = state.src
    pos_max = state.posMax
    if state.pos >= pos_max or src[state.pos] != "{":
        return False

    # check name in place without slicing the remainder of the source
    match = VALID_NAME_PATTERN.match(src, state.pos, pos_max)
    if not match:
        return False
    name = match.group(1)

    # scan opening tick length within posMax
    start = pos = match.end()
    while pos < pos_max and src[pos] == "`":
        pos += 1

    tick_length = pos - start
    if not tick_length or pos + 1 + tick_length > pos_max:
        return False

    # search for closing ticks within posMax in O(log N)
    close_pos = _backtick_index(state).find_closing(pos + 1, pos_max, tick_length)
    if close_pos == -1:
        return False
    content = src[pos:close_pos].replace("\n", " ")

    if not silent:
        token = state.push("myst_role", "", 0)
        token.meta = {"name": name}
        token.content = content

    state.pos = close_pos + tick_length

    return True


def render_myst_role(
    self: RendererProtocol,
    tokens: Sequence[Token],
    idx: int,
    options: OptionsDict,
    env: EnvType,
) -> str:
    token = tokens[idx]
    name = token.meta.get("name", "unknown")
    return f'<code class="myst role">{{{name}}}[{escapeHtml(token.content)}]</code>'
