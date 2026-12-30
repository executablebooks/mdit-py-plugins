from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock
from markdown_it.rules_inline import StateInline

from mdit_py_plugins.utils import is_code_block


def substitution_plugin(
    md: MarkdownIt, start_delimiter: str = "{", end_delimiter: str = "}"
) -> None:
    """A plugin to create substitution tokens.

    These, token should be handled by the renderer.

    Example::

        {{ block }}

        a {{ inline }} b

    """
    closing = end_delimiter * 2
    # An opening delimiter with no closing one after it searched the rest of the
    # source, so a source holding many of them was quadratic in their number.
    # No closing delimiter at or after a position means there is none at or after
    # any later position, so one remembered search answers all of them.
    # The entry holds the source it searched (a ``str`` cannot be referenced
    # weakly), so that string stays alive until the rule next runs on another one,
    # and it is replaced whole, so a parser shared between threads only ever
    # repeats a search.
    unclosed: tuple[str, int] | None = None

    def _substitution_inline(state: StateInline, silent: bool) -> bool:
        nonlocal unclosed

        try:
            if (
                state.src[state.pos] != start_delimiter
                or state.src[state.pos + 1] != start_delimiter
            ):
                return False
        except IndexError:
            return False

        pos = state.pos + 2
        if unclosed is not None and unclosed[0] is state.src and unclosed[1] <= pos:
            return False
        end = state.src.find(closing, pos)
        if end < 0:
            unclosed = (state.src, pos)
            return False

        text = state.src[state.pos + 2 : end].strip()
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
