from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Sequence
import re
from typing import TYPE_CHECKING, Any
from weakref import WeakKeyDictionary

from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml, isWhiteSpace
from markdown_it.rules_block import StateBlock
from markdown_it.rules_inline import StateInline

from mdit_py_plugins.utils import is_code_block

if TYPE_CHECKING:
    from markdown_it.renderer import RendererProtocol
    from markdown_it.token import Token
    from markdown_it.utils import EnvType, OptionsDict


def dollarmath_plugin(
    md: MarkdownIt,
    *,
    allow_labels: bool = True,
    allow_space: bool = True,
    allow_digits: bool = True,
    allow_blank_lines: bool = True,
    double_inline: bool = False,
    label_normalizer: Callable[[str], str] | None = None,
    renderer: Callable[[str, dict[str, Any]], str] | None = None,
    label_renderer: Callable[[str], str] | None = None,
) -> None:
    """Plugin for parsing dollar enclosed math,
    e.g. inline: ``$a=1$``, block: ``$$b=2$$``

    This is an improved version of ``texmath``; it is more performant,
    and handles ``\\`` escaping properly and allows for more configuration.

    :param allow_labels: Capture math blocks with label suffix, e.g. ``$$a=1$$ (eq1)``
    :param allow_space: Parse inline math when there is space
        after/before the opening/closing ``$``, e.g. ``$ a $``
    :param allow_digits: Parse inline math when there is a digit
        before/after the opening/closing ``$``, e.g. ``1$`` or ``$2``.
        This is useful when also using currency.
    :param allow_blank_lines: Allow blank lines inside ``$$``. Note that blank lines are
        not allowed in LaTeX, executablebooks/markdown-it-dollarmath, or the Github or
        StackExchange markdown dialects. Hoever, they have special semantics if used
        within Sphinx `..math` admonitions, so are allowed for backwards-compatibility.
    :param double_inline: Search for double-dollar math within inline contexts
    :param label_normalizer: Function to normalize the label,
        by default replaces whitespace with `-`
    :param renderer: Function to render content: `(str, {"display_mode": bool}) -> str`,
        by default escapes HTML.
        Its return value is placed inside the element as is,
        so a custom renderer is responsible for escaping it (the default renderer does).
    :param label_renderer: Function to render labels, by default creates anchor

    The plugin does not typeset the math.
    Each token becomes an HTML element holding the rendered content,
    and typesetting is left to a library such as MathJax or KaTeX:

    - ``math_inline`` (``$a$``):
      ``<span class="math inline">``, with ``display_mode=False``
    - ``math_inline_double`` (``$$a$$`` inside a paragraph, with ``double_inline``):
      ``<div class="math inline">``, with ``display_mode=True``
    - ``math_block`` (``$$a$$`` on its own lines):
      ``<div class="math block">``, with ``display_mode=True``
    - ``math_block_label`` (``$$a$$ (eq1)``):
      ``<div id="eq1" class="math block">``, starting with the label anchor,
      with ``display_mode=True``

    The tag says how to display the math (``div`` for display, ``span`` for inline),
    and the class says where it was written (``inline`` inside a paragraph,
    ``block`` on its own lines), as in executablebooks/markdown-it-dollarmath.
    """
    if label_normalizer is None:
        label_normalizer = lambda label: re.sub(r"\s+", "-", label)  # noqa: E731

    md.inline.ruler.before(
        "escape",
        "math_inline",
        math_inline_dollar(allow_space, allow_digits, double_inline),
    )
    md.block.ruler.before(
        "fence",
        "math_block",
        math_block_dollar(allow_labels, label_normalizer, allow_blank_lines),
    )

    # TODO the current render rules are really just for testing
    # would be good to allow "proper" math rendering,
    # e.g. https://github.com/roniemartinez/latex2mathml

    _renderer = (
        (lambda content, _: escapeHtml(content)) if renderer is None else renderer
    )

    _label_renderer: Callable[[str], str]
    if label_renderer is None:
        _label_renderer = (  # noqa: E731
            lambda label: (
                f'<a href="#{escapeHtml(label)}" class="mathlabel" title="Permalink to this equation">¶</a>'
            )
        )
    else:
        _label_renderer = label_renderer

    def render_math_inline(
        self: RendererProtocol,
        tokens: Sequence[Token],
        idx: int,
        options: OptionsDict,
        env: EnvType,
    ) -> str:
        content = _renderer(str(tokens[idx].content).strip(), {"display_mode": False})
        return f'<span class="math inline">{content}</span>'

    def render_math_inline_double(
        self: RendererProtocol,
        tokens: Sequence[Token],
        idx: int,
        options: OptionsDict,
        env: EnvType,
    ) -> str:
        content = _renderer(str(tokens[idx].content).strip(), {"display_mode": True})
        return f'<div class="math inline">{content}</div>'

    def render_math_block(
        self: RendererProtocol,
        tokens: Sequence[Token],
        idx: int,
        options: OptionsDict,
        env: EnvType,
    ) -> str:
        content = _renderer(str(tokens[idx].content).strip(), {"display_mode": True})
        return f'<div class="math block">\n{content}\n</div>\n'

    def render_math_block_label(
        self: RendererProtocol,
        tokens: Sequence[Token],
        idx: int,
        options: OptionsDict,
        env: EnvType,
    ) -> str:
        content = _renderer(str(tokens[idx].content).strip(), {"display_mode": True})
        _id = escapeHtml(tokens[idx].info)
        label = _label_renderer(tokens[idx].info)
        return f'<div id="{_id}" class="math block">\n{label}\n{content}\n</div>\n'

    md.add_render_rule("math_inline", render_math_inline)
    md.add_render_rule("math_inline_double", render_math_inline_double)

    md.add_render_rule("math_block", render_math_block)
    md.add_render_rule("math_block_label", render_math_block_label)


def is_escaped(state: StateInline, back_pos: int, mod: int = 0) -> bool:
    """Test if dollar is escaped."""
    # count how many \ are before the current position
    backslashes = 0
    while back_pos > 0:
        back_pos = back_pos - 1
        if state.src[back_pos] == "\\":
            backslashes += 1
        else:
            break

    if not backslashes:
        return False

    # if an odd number of \ then ignore
    if (backslashes % 2) != mod:  # noqa: SIM103
        return True

    return False


def math_inline_dollar(
    allow_space: bool = True, allow_digits: bool = True, allow_double: bool = False
) -> Callable[[StateInline, bool], bool]:
    """Generate inline dollar rule.

    :param allow_space: Parse inline math when there is space
        after/before the opening/closing ``$``, e.g. ``$ a $``
    :param allow_digits: Parse inline math when there is a digit
        before/after the opening/closing ``$``, e.g. ``1$`` or ``$2``.
        This is useful when also using currency.
    :param allow_double: Search for double-dollar math within inline contexts

    """

    def _math_inline_dollar(state: StateInline, silent: bool) -> bool:
        """Inline dollar rule.

        - Initial check:
            - check if first character is a $
            - check if the first character is escaped
            - check if the next character is a space (if not allow_space)
            - check if the next character is a digit (if not allow_digits)
        - Advance one, if allow_double
        - Find closing (advance one, if allow_double)
        - Check closing:
            - check if the previous character is a space (if not allow_space)
            - check if the next character is a digit (if not allow_digits)
        - Check empty content
        """

        # TODO options:
        # even/odd backslash escaping

        if state.src[state.pos] != "$":
            return False

        if not allow_space:
            # whitespace not allowed straight after opening $
            try:
                if isWhiteSpace(ord(state.src[state.pos + 1])):
                    return False
            except IndexError:
                return False

        # digit not allowed straight before opening $
        if not allow_digits and state.pos > 0 and state.src[state.pos - 1].isdigit():
            return False

        if is_escaped(state, state.pos):
            return False

        try:
            is_double = allow_double and state.src[state.pos + 1] == "$"
        except IndexError:
            return False

        # find closing $
        pos = state.pos + 1 + (1 if is_double else 0)
        found_closing = False
        while not found_closing:
            try:
                end = state.src.index("$", pos)
            except ValueError:
                return False

            if is_escaped(state, end):
                pos = end + 1
                continue

            try:
                if is_double and state.src[end + 1] != "$":
                    pos = end + 1
                    continue
            except IndexError:
                return False

            if is_double:
                end += 1

            found_closing = True

        if not found_closing:
            return False

        if not allow_space:
            # whitespace not allowed straight before closing $
            try:
                if isWhiteSpace(ord(state.src[end - 1])):
                    return False
            except IndexError:
                return False

        if not allow_digits:
            # digit not allowed straight after closing $
            try:
                if state.src[end + 1].isdigit():
                    return False
            except IndexError:
                pass

        text = (
            state.src[state.pos + 2 : end - 1]
            if is_double
            else state.src[state.pos + 1 : end]
        )

        # ignore empty
        if not text:
            return False

        if not silent:
            token = state.push(
                "math_inline_double" if is_double else "math_inline", "math", 0
            )
            token.content = text
            token.markup = "$$" if is_double else "$"

        state.pos = end + 1

        return True

    return _math_inline_dollar


# reversed end of block dollar equation, with equation label
DOLLAR_EQNO_REV = re.compile(r"^\s*\)([^)$\r\n]+?)\(\s*\${2}")


def _math_block_content(
    state: StateBlock, startLine: int, startPos: int, endLine: int, end: int
) -> str:
    """Extract math body, omitting parent container prefixes on each line."""
    content_start = startPos + 2
    if startLine == endLine:
        return state.src[content_start:end]

    parts: list[str] = [state.src[content_start : state.eMarks[startLine]], "\n"]
    for line in range(startLine + 1, endLine):
        parts.append(state.src[state.bMarks[line] : state.eMarks[line]])
        parts.append("\n")
    parts.append(state.src[state.bMarks[endLine] : end])
    return "".join(parts)


class _BlockLineIndex:
    """Pre-indexed line events used to search for the end of a ``$$`` block.

    The rule is tried at every ``$$`` opener, so scanning each following line
    again made a document of unclosed openers quadratic. Closing lines and
    blank lines are indexed once per parser state, and each search is a bisect.
    """

    __slots__ = (
        "_blanks",
        "_closer_data",
        "_closers",
        "_open_tokens",
        "_quote_depth",
        "_tokens_seen",
    )

    def __init__(self, state: StateBlock, allow_labels: bool) -> None:
        src = state.src
        e_marks = state.eMarks
        self._closers: list[int] = []
        self._closer_data: dict[int, tuple[int, str | None]] = {}
        self._blanks: dict[int, list[int]] = {}
        self._tokens_seen = 0
        self._open_tokens: list[str] = []
        self._quote_depth = 0

        for line in range(len(e_marks) - 1):
            line_start = 0 if line == 0 else e_marks[line - 1] + 1
            text = src[line_start : e_marks[line]]
            stripped = text.strip()

            if stripped.endswith("$$"):
                trailing = len(text) - len(text.rstrip())
                self._closers.append(line)
                self._closer_data[line] = (e_marks[line] - 2 - trailing, None)
            elif not stripped:
                self._blanks.setdefault(0, []).append(line)
            else:
                # Inside q blockquotes a line is blank only when its only
                # non-space characters are the q stripped ``>`` markers.
                compact = "".join(stripped.split())
                if compact and all(char == ">" for char in compact):
                    self._blanks.setdefault(len(compact), []).append(line)
                elif allow_labels:
                    eqno_match = DOLLAR_EQNO_REV.match(text[::-1])
                    if eqno_match:
                        self._closers.append(line)
                        self._closer_data[line] = (
                            e_marks[line] - eqno_match.end(),
                            eqno_match.group(1)[::-1],
                        )

    def quote_depth(self, state: StateBlock) -> int:
        # Block tokens are only appended while blocks are parsed, so replaying
        # the new tokens keeps the count of open blockquote containers.
        tokens = state.tokens
        seen = self._tokens_seen
        for token in tokens[seen:]:
            if token.nesting == 1:
                self._open_tokens.append(token.type)
                if token.type in ("blockquote_open", "alert_open"):
                    self._quote_depth += 1
            elif (
                token.nesting == -1
                and self._open_tokens
                and self._open_tokens.pop() in ("blockquote_open", "alert_open")
            ):
                self._quote_depth -= 1
        self._tokens_seen = len(tokens)
        return self._quote_depth

    def find_closer(
        self, start_line: int, end_line: int, quote_depth: int, allow_blank_lines: bool
    ) -> int | None:
        idx = bisect_right(self._closers, start_line)
        if idx >= len(self._closers):
            return None
        closer = self._closers[idx]
        if closer >= end_line:
            return None
        if not allow_blank_lines:
            blanks = self._blanks.get(quote_depth)
            if blanks is not None:
                blank_idx = bisect_right(blanks, start_line)
                if blank_idx < len(blanks) and blanks[blank_idx] < closer:
                    return None
        return closer

    def closer_end_and_label(self, line: int) -> tuple[int, str | None]:
        return self._closer_data[line]


def math_block_dollar(
    allow_labels: bool = True,
    label_normalizer: Callable[[str], str] | None = None,
    allow_blank_lines: bool = False,
) -> Callable[[StateBlock, int, int, bool], bool]:
    """Generate block dollar rule."""
    line_indexes: WeakKeyDictionary[StateBlock, _BlockLineIndex] = WeakKeyDictionary()

    def _math_block_dollar(
        state: StateBlock, startLine: int, endLine: int, silent: bool
    ) -> bool:
        # TODO internal backslash escaping

        if is_code_block(state, startLine):
            return False

        haveEndMarker = False
        startPos = state.bMarks[startLine] + state.tShift[startLine]
        end = state.eMarks[startLine]

        if startPos + 2 > end:
            return False

        if state.src[startPos] != "$" or state.src[startPos + 1] != "$":
            return False

        # search for end of block
        nextLine = startLine
        label = None

        # search for end of block on same line
        lineText = state.src[startPos:end]
        if len(lineText.strip()) > 3:
            if lineText.strip().endswith("$$"):
                haveEndMarker = True
                end = end - 2 - (len(lineText) - len(lineText.strip()))
            else:
                # a closing marker present but not at end of line and not a label
                # suffix is ambiguous, so don't greedily scan subsequent lines for it
                trailing_close = "$$" in lineText[2:]
                if allow_labels:
                    # reverse the line and match
                    eqnoMatch = DOLLAR_EQNO_REV.match(lineText[::-1])
                    if eqnoMatch:
                        haveEndMarker = True
                        label = eqnoMatch.group(1)[::-1]
                        end = end - eqnoMatch.end()
                    elif trailing_close:
                        return False
                elif trailing_close:
                    return False

        # search for end of block on subsequent line
        if not haveEndMarker:
            line_index = line_indexes.get(state)
            if line_index is None:
                line_index = _BlockLineIndex(state, allow_labels)
                line_indexes[state] = line_index
            closer_line = line_index.find_closer(
                startLine, endLine, line_index.quote_depth(state), allow_blank_lines
            )
            if closer_line is None:
                return False
            nextLine = closer_line
            end, label = line_index.closer_end_and_label(nextLine)

        state.line = nextLine + 1

        token = state.push("math_block_label" if label else "math_block", "math", 0)
        token.block = True
        token.content = _math_block_content(state, startLine, startPos, nextLine, end)
        token.markup = "$$"
        token.map = [startLine, state.line]
        if label:
            token.info = label if label_normalizer is None else label_normalizer(label)

        return True

    return _math_block_dollar
