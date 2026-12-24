from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import lru_cache
import re
from re import Match
from typing import TYPE_CHECKING, Any, TypedDict

from markdown_it import MarkdownIt
from markdown_it.common.utils import charCodeAt, escapeHtml

if TYPE_CHECKING:
    from markdown_it.renderer import RendererProtocol
    from markdown_it.rules_block import StateBlock
    from markdown_it.rules_inline import StateInline
    from markdown_it.token import Token
    from markdown_it.utils import EnvType, OptionsDict


def texmath_plugin(
    md: MarkdownIt, delimiters: str = "dollars", macros: Any = None
) -> None:
    """Plugin ported from
    `markdown-it-texmath <https://github.com/goessner/markdown-it-texmath>`__.

    It parses TeX math equations set inside opening and closing delimiters:

    .. code-block:: md

        $\\alpha = \\frac{1}{2}$

    :param delimiters: one of: brackets, dollars, gitlab, julia, kramdown

    """
    macros = macros or {}

    if delimiters in rules:
        for rule_inline in rules[delimiters]["inline"]:
            md.inline.ruler.before(
                "escape", rule_inline["name"], make_inline_func(rule_inline)
            )

            def render_math_inline(
                self: RendererProtocol,
                tokens: Sequence[Token],
                idx: int,
                options: OptionsDict,
                env: EnvType,
            ) -> str:
                return rule_inline["tmpl"].format(  # noqa: B023
                    render(tokens[idx].content, False, macros)
                )

            md.add_render_rule(rule_inline["name"], render_math_inline)

        for rule_block in rules[delimiters]["block"]:
            md.block.ruler.before(
                "fence", rule_block["name"], make_block_func(rule_block)
            )

            def render_math_block(
                self: RendererProtocol,
                tokens: Sequence[Token],
                idx: int,
                options: OptionsDict,
                env: EnvType,
            ) -> str:
                return rule_block["tmpl"].format(  # noqa: B023
                    render(tokens[idx].content, True, macros),
                    escapeHtml(tokens[idx].info),
                )

            md.add_render_rule(rule_block["name"], render_math_block)


class _RuleDictReqType(TypedDict):
    name: str
    rex: re.Pattern[str]
    tmpl: str
    tag: str


class RuleDictType(_RuleDictReqType, total=False):
    # Note in Python 3.10+ could use Req annotation
    pre: Any
    post: Any
    # The fixed closing delimiter of a pattern whose math is at least one character,
    # and whether that math cannot contain a newline; see _Closer.
    close: str
    single_line: bool


class _FindCache:
    """``src.find(sub, pos)``, remembering the last answer.

    The answer for ``pos`` is also the answer for every position
    from ``pos`` up to the index it found (or past ``pos``, if there was none),
    so as a rule moves forward through a source,
    each character is searched about once.
    The entry is one tuple, replaced whole,
    so a renderer shared between threads only ever recomputes it.
    The entry holds a reference to the last source searched
    (a ``str`` cannot be referenced weakly),
    so that string stays alive until the rule next runs on another source.
    """

    __slots__ = ("_entry", "_sub")

    def __init__(self, sub: str) -> None:
        self._sub = sub
        self._entry: tuple[str, int, int] | None = None

    def find(self, src: str, pos: int) -> int:
        entry = self._entry
        if (
            entry is not None
            and entry[0] is src
            and entry[1] <= pos
            and (entry[2] == -1 or pos <= entry[2])
        ):
            return entry[2]
        found = src.find(self._sub, pos)
        self._entry = (src, pos, found)
        return found


class _Closer:
    """Whether a rule with a ``close`` delimiter can match at a position.

    The rule's math is at least one character,
    so a match needs the closing delimiter at or after one character past the opening tag
    (and, for ``single_line``, before the next newline).
    Checking that first, with memoised searches,
    stops each opening tag that has no closing delimiter
    from scanning the rest of the source,
    which made the parse quadratic in the number of opening tags.
    """

    __slots__ = ("_close", "_last", "_newline", "_start")

    def __init__(self, rule: RuleDictType) -> None:
        self._start = len(rule["tag"]) + 1
        self._last = len(rule["close"]) - 1
        self._close = _FindCache(rule["close"])
        self._newline = _FindCache("\n") if rule.get("single_line") else None

    def can_match(self, src: str, begin: int, last: int | None = None) -> bool:
        """Whether a match at ``begin`` is possible.

        :param last: if given, the match must also end at or before this index,
            so the first closing delimiter must too
        """
        close = self._close.find(src, begin + self._start)
        if close == -1 or (last is not None and close + self._last > last):
            return False
        if self._newline is None:
            return True
        newline = self._newline.find(src, begin)
        return newline == -1 or newline > close


# a leading ``^`` or ``\A``, after any inline flags such as ``(?s)``
_LEADING_ANCHOR = re.compile(r"(\(\?[aiLmsux]+\))?(?:\^|\\A)")


@lru_cache(maxsize=128)
def _match_in_place(rex: re.Pattern[str]) -> re.Pattern[str]:
    """``rex`` without a leading ``^`` or ``\\A``, to match at a position in the source.

    Rules used to be matched against a slice of the source starting at the opening tag,
    where such an anchor matched; matched in place, it would only match at the start
    of the source (or of a line), so a custom rule written for the slice drops it.
    """
    anchor = _LEADING_ANCHOR.match(rex.pattern)
    if anchor is None:
        return rex
    return re.compile((anchor.group(1) or "") + rex.pattern[anchor.end() :], rex.flags)


def applyRule(
    rule: RuleDictType,
    string: str,
    begin: int,
    inBlockquote: bool,
    closer: _Closer | None = None,
    last: int | None = None,
) -> Match[str] | None:
    """Match ``rule`` at ``begin``; the match's positions index ``string``.

    :param closer: the rule's closing-delimiter check, if it has one
    :param last: with ``closer``, the index a match must end at or before
    """
    if not (
        string.startswith(rule["tag"], begin)
        and (rule["pre"](string, begin) if "pre" in rule else True)
    ):
        return None

    if closer is not None and not closer.can_match(string, begin, last):
        return None

    # match in place: a slice would copy the rest of the source for every opening tag
    match = _match_in_place(rule["rex"]).match(string, begin)

    if not match:
        return None

    lastIndex = match.end() - 1
    if "post" in rule and not (
        rule["post"](string, lastIndex)  # valid post-condition
        # remove evil blockquote bug (https:#github.com/goessner/mdmath/issues/50)
        and (not inBlockquote or "\n" not in match.group(1))
    ):
        return None
    return match


def make_inline_func(rule: RuleDictType) -> Callable[[StateInline, bool], bool]:
    closer = _Closer(rule) if "close" in rule else None

    def _func(state: StateInline, silent: bool) -> bool:
        res = applyRule(rule, state.src, state.pos, False, closer)
        if res:
            if not silent:
                token = state.push(rule["name"], "math", 0)
                token.content = res[1]  # group 1 from regex ..
                token.markup = rule["tag"]

            state.pos = res.end()

        return bool(res)

    return _func


def make_block_func(rule: RuleDictType) -> Callable[[StateBlock, int, int, bool], bool]:
    closer = _Closer(rule) if "close" in rule else None

    def _func(state: StateBlock, begLine: int, endLine: int, silent: bool) -> bool:
        begin = state.bMarks[begLine] + state.tShift[begLine]
        # a match ends at or after the first closing delimiter, and one that ends
        # past the block's last character is rejected below, so when that closer
        # already lies past it (outside a blockquote or container, say), reject
        # before the pattern scans to it (the guard is for an endLine past the source)
        res = applyRule(
            rule,
            state.src,
            begin,
            state.parentType == "blockquote",
            closer,
            state.eMarks[endLine - 1] if endLine <= len(state.eMarks) else None,
        )
        if not res:
            return False

        # find the line holding the end of the match, within this block only
        endpos = res.end() - 1
        line = begLine
        while line < endLine and endpos > state.eMarks[line]:
            line += 1
        if line >= endLine or endpos < state.bMarks[line]:
            # the closing delimiter lies outside the current block,
            # e.g. math opened inside a blockquote and closed after it
            return False

        if not silent:
            token = state.push(rule["name"], "math", 0)
            token.block = True
            token.content = _block_math_content(state, res, begLine, line)
            token.info = res[len(res.groups())]
            token.markup = rule["tag"]

        state.line = line + 1
        return True

    return _func


def _block_math_content(
    state: StateBlock, match: Match[str], begLine: int, endLine: int
) -> str:
    """The math of ``match``, omitting parent container prefixes on each line."""
    start, end = match.span(1)
    parts: list[str] = []
    for line in range(begLine + 1, endLine + 1):
        line_start = state.eMarks[line - 1] + 1
        if end <= line_start:
            break
        if end <= state.bMarks[line] and state.src[end].isspace():
            # a fence pattern ended the math on the ``>`` before the closing
            # fence: stop at the previous line and trim it, as outside a quote
            parts.append(state.src[start : state.eMarks[line - 1]])
            return "".join(parts).rstrip()
        parts.append(state.src[start:line_start])
        start = max(start, state.bMarks[line])
    parts.append(state.src[start:end])
    return "".join(parts)


def dollar_pre(src: str, beg: int) -> bool:
    prv = charCodeAt(src[beg - 1], 0) if beg > 0 else False
    return (
        (not prv) or (prv != 0x5C and (prv < 0x30 or prv > 0x39))  # no backslash,
    )  # no decimal digit .. before opening '$'


def dollar_post(src: str, end: int) -> bool:
    try:
        nxt = src[end + 1] and charCodeAt(src[end + 1], 0)
    except IndexError:
        return True
    return (
        (not nxt) or (nxt < 0x30) or (nxt > 0x39)
    )  # no decimal digit .. after closing '$'


def render(tex: str, displayMode: bool, macros: Any) -> str:
    return escapeHtml(tex)
    # TODO better HTML renderer port for math
    # try:
    #     res = katex.renderToString(tex,{throwOnError:False,displayMode,macros})
    # except:
    #     res = tex+": "+err.message.replace("<","&lt;")
    # return res


# def use(katex):  # math renderer used ...
#     texmath.katex = katex;       # ... katex solely at current ...
#     return texmath;
# }


# All regexes areg global (g) and sticky (y), see:
# https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/RegExp/sticky


# The ```math block patterns capture what markdown-it-texmath's r"\s+?([^`]+?)\s+?`{3}"
# captures, but the body must start after one whitespace character and end on a
# non-whitespace one, so a long whitespace run with no closing fence is matched in
# linear time (#143); the |\s branch is the single character that pattern captures
# from a body that is only whitespace.
rules: dict[str, dict[str, list[RuleDictType]]] = {
    "brackets": {
        "inline": [
            {
                "name": "math_inline",
                "rex": re.compile(r"\\\((.+?)\\\)", re.DOTALL),
                "tmpl": "<eq>{0}</eq>",
                "tag": "\\(",
                "close": "\\)",
            }
        ],
        "block": [
            {
                "name": "math_block_eqno",
                "rex": re.compile(
                    r"\\\[(((?!\\\]|\\\[)[\s\S])+?)\\\]\s*?\(([^)$\r\n]+?)\)",
                    re.MULTILINE,
                ),
                "tmpl": '<section class="eqno"><eqn>{0}</eqn><span>({1})</span></section>',
                "tag": "\\[",
                "close": "\\]",
            },
            {
                "name": "math_block",
                "rex": re.compile(r"\\\[([\s\S]+?)\\\]", re.MULTILINE),
                "tmpl": "<section>\n<eqn>{0}</eqn>\n</section>\n",
                "tag": "\\[",
                "close": "\\]",
            },
        ],
    },
    "gitlab": {
        "inline": [
            {
                "name": "math_inline",
                "rex": re.compile(r"\$`(.+?)`\$"),
                "tmpl": "<eq>{0}</eq>",
                "tag": "$`",
                "close": "`$",
                "single_line": True,
            }
        ],
        "block": [
            {
                "name": "math_block_eqno",
                "rex": re.compile(
                    r"`{3}math\s(\s*[^`\s](?:[^`]*[^`\s])?|\s)\s+`{3}\s*?\(([^)$\r\n]+?)\)",
                    re.MULTILINE,
                ),
                "tmpl": '<section class="eqno">\n<eqn>{0}</eqn><span>({1})</span>\n</section>\n',
                "tag": "```math",
            },
            {
                "name": "math_block",
                "rex": re.compile(
                    r"`{3}math\s(\s*[^`\s](?:[^`]*[^`\s])?|\s)\s+`{3}", re.MULTILINE
                ),
                "tmpl": "<section>\n<eqn>{0}</eqn>\n</section>\n",
                "tag": "```math",
            },
        ],
    },
    "julia": {
        "inline": [
            {
                "name": "math_inline",
                "rex": re.compile(r"`{2}([^`]+?)`{2}"),
                "tmpl": "<eq>{0}</eq>",
                "tag": "``",
            },
            {
                "name": "math_inline",
                "rex": re.compile(r"\$(\S[^$\r\n]*?[^\s\\]{1}?)\$"),
                "tmpl": "<eq>{0}</eq>",
                "tag": "$",
                "pre": dollar_pre,
                "post": dollar_post,
            },
            {
                "name": "math_single",
                "rex": re.compile(r"\$([^$\s\\]{1}?)\$"),
                "tmpl": "<eq>{0}</eq>",
                "tag": "$",
                "pre": dollar_pre,
                "post": dollar_post,
            },
        ],
        "block": [
            {
                "name": "math_block_eqno",
                "rex": re.compile(
                    r"`{3}math\s(\s*[^`\s](?:[^`]*[^`\s])?|\s)\s+`{3}\s*?\(([^)$\r\n]+?)\)",
                    re.MULTILINE,
                ),
                "tmpl": '<section class="eqno"><eqn>{0}</eqn><span>({1})</span></section>',
                "tag": "```math",
            },
            {
                "name": "math_block",
                "rex": re.compile(
                    r"`{3}math\s(\s*[^`\s](?:[^`]*[^`\s])?|\s)\s+`{3}", re.MULTILINE
                ),
                "tmpl": "<section><eqn>{0}</eqn></section>",
                "tag": "```math",
            },
        ],
    },
    "kramdown": {
        "inline": [
            {
                "name": "math_inline",
                "rex": re.compile(r"\${2}([^$\r\n]*?)\${2}"),
                "tmpl": "<eq>{0}</eq>",
                "tag": "$$",
            }
        ],
        "block": [
            {
                "name": "math_block_eqno",
                "rex": re.compile(
                    r"\${2}([^$]*?)\${2}\s*?\(([^)$\r\n]+?)\)", re.MULTILINE
                ),
                "tmpl": '<section class="eqno"><eqn>{0}</eqn><span>({1})</span></section>',
                "tag": "$$",
            },
            {
                "name": "math_block",
                "rex": re.compile(r"\${2}([^$]*?)\${2}", re.MULTILINE),
                "tmpl": "<section><eqn>{0}</eqn></section>",
                "tag": "$$",
            },
        ],
    },
    "dollars": {
        "inline": [
            {
                "name": "math_inline",
                "rex": re.compile(r"\$(\S[^$]*?[^\s\\]{1}?)\$"),
                "tmpl": "<eq>{0}</eq>",
                "tag": "$",
                "pre": dollar_pre,
                "post": dollar_post,
            },
            {
                "name": "math_single",
                "rex": re.compile(r"\$([^$\s\\]{1}?)\$"),
                "tmpl": "<eq>{0}</eq>",
                "tag": "$",
                "pre": dollar_pre,
                "post": dollar_post,
            },
        ],
        "block": [
            {
                "name": "math_block_eqno",
                "rex": re.compile(
                    r"\${2}([^$]*?)\${2}\s*?\(([^)$\r\n]+?)\)", re.MULTILINE
                ),
                "tmpl": '<section class="eqno">\n<eqn>{0}</eqn><span>({1})</span>\n</section>\n',
                "tag": "$$",
            },
            {
                "name": "math_block",
                "rex": re.compile(r"\${2}([^$]*?)\${2}", re.MULTILINE),
                "tmpl": "<section>\n<eqn>{0}</eqn>\n</section>\n",
                "tag": "$$",
            },
        ],
    },
}
