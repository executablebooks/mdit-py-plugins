from __future__ import annotations

from collections.abc import Sequence
from functools import partial
import re
from typing import Any

from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock
from markdown_it.rules_core import StateCore
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token

from mdit_py_plugins.utils import is_code_block

from .parse import ParseError, parse


def attrs_plugin(
    md: MarkdownIt,
    *,
    after: Sequence[str] = ("image", "code_inline", "link_close", "span_close"),
    spans: bool = False,
    span_after: str = "link",
    allowed: Sequence[str] | None = None,
) -> None:
    """Parse inline attributes that immediately follow certain inline elements::

        ![alt](https://image.com){#id .a b=c}

    This syntax is inspired by
    `Djot spans
    <https://htmlpreview.github.io/?https://github.com/jgm/djot/blob/master/doc/syntax.html#inline-attributes>`_.

    Inside the curly braces, the following syntax is possible:

    - `.foo` specifies foo as a class.
      Multiple classes may be given in this way; they will be combined.
    - `#foo` specifies foo as an identifier.
      An element may have only one identifier;
      if multiple identifiers are given, the last one is used.
    - `key="value"` or `key=value` specifies a key-value attribute.
       Quotes are not needed when the value consists entirely of
       ASCII alphanumeric characters or `_` or `:` or `-`.
       Backslash escapes may be used inside quoted values,
       to allow a ``"`` character within the value.
       Note that the backslash is retained in the value:
       ``{k="a\\"b"}`` gives ``k`` the value ``a\\"b``.
    - `%` begins a comment, which ends with the next `%`.
      If no further `%` occurs in the rest of the line (for a block attribute)
      or of the inline content (for an inline attribute),
      the comment instead ends at the next `}`, which also ends the attribute.

    Multiple attribute blocks are merged.

    :param md: The MarkdownIt instance to modify.
    :param after: The names of inline elements after which attributes may be specified.
        This plugin does not support attributes after emphasis, strikethrough or text elements,
        which all require post-parse processing.
    :param spans: If True, also parse attributes after spans of text, encapsulated by `[]`.
        Note Markdown link references take precedence over this syntax.
    :param span_after: The name of an inline rule after which spans may be specified.
    :param allowed: A list of allowed attribute names.
        If not ``None``, any attributes not in this list will be removed
        and placed in the token's meta under the key "insecure_attrs".
        If ``None`` (the default), event-handler attributes
        (any name starting with ``on``, such as ``onclick``) are still removed,
        as a baseline protection against script injection.
        Other attributes, including ``style``, are kept.
        Whatever ``allowed`` says, the URL-valued attributes
        ``href``, ``src``, ``action``, ``formaction``, ``xlink:href``, ``poster``, ``background``, ``cite``, ``data``, ``longdesc``, ``dynsrc``, ``lowsrc``, ``manifest``, ``codebase``, ``classid``, ``code``, ``object``, ``usemap``, ``profile`` and ``list``, together with every URL in ``ping`` and ``archive`` and every candidate URL in ``srcset`` and ``imagesrcset``,
        are removed when ``md.validateLink`` rejects their value
        (for example a ``javascript:`` URL), as for Markdown links and images.
        This is not a full sanitiser: to safely render untrusted input,
        pass an explicit ``allowed`` list (e.g. ``("id", "class")``).
    """

    if spans:
        md.inline.ruler.after(
            span_after,
            "span",
            partial(_span_rule, allowed=None if allowed is None else set(allowed)),
        )
    if after:
        md.inline.ruler.push(
            "attr",
            partial(
                _attr_inline_rule,
                after=after,
                allowed=None if allowed is None else set(allowed),
                last_opening=[],
            ),
        )


def attrs_block_plugin(md: MarkdownIt, *, allowed: Sequence[str] | None = None) -> None:
    """Parse block attributes.

    Block attributes are attributes on a single line, with no other content.
    They attach the specified attributes to the block below them::

        {.a #b c=1}
        A paragraph, that will be assigned the class ``a`` and the identifier ``b``.

    Attributes can be stacked, with classes accumulating and lower attributes overriding higher::

        {#a .a c=1}
        {#b .b c=2}
        A paragraph, that will be assigned the class ``a b c``, and the identifier ``b``.

    This syntax is inspired by Djot block attributes.

    :param allowed: A list of allowed attribute names.
        If not ``None``, any attributes not in this list will be removed
        and placed in the token's meta under the key "insecure_attrs".
        If ``None`` (the default), event-handler attributes
        (any name starting with ``on``, such as ``onclick``) are still removed,
        as a baseline protection against script injection.
        Other attributes, including ``style``, are kept.
        Whatever ``allowed`` says, the URL-valued attributes
        ``href``, ``src``, ``action``, ``formaction``, ``xlink:href``, ``poster``, ``background``, ``cite``, ``data``, ``longdesc``, ``dynsrc``, ``lowsrc``, ``manifest``, ``codebase``, ``classid``, ``code``, ``object``, ``usemap``, ``profile`` and ``list``, together with every URL in ``ping`` and ``archive`` and every candidate URL in ``srcset`` and ``imagesrcset``,
        are removed when ``md.validateLink`` rejects their value
        (for example a ``javascript:`` URL), as for Markdown links and images.
        This is not a full sanitiser: to safely render untrusted input,
        pass an explicit ``allowed`` list (e.g. ``("id", "class")``).
    """
    md.block.ruler.before("fence", "attr", _attr_block_rule)
    md.core.ruler.after(
        "block",
        "attr",
        partial(
            _attr_resolve_block_rule, allowed=None if allowed is None else set(allowed)
        ),
    )


def _find_opening(tokens: Sequence[Token], index: int) -> int | None:
    """Find the opening token index, if the token is closing."""
    if tokens[index].nesting != -1:
        return index
    level = 0
    while index >= 0:
        level += tokens[index].nesting
        if level == 0:
            return index
        index -= 1
    return None


def _span_rule(
    state: StateInline, silent: bool, *, allowed: set[str] | None = None
) -> bool:
    if state.src[state.pos] != "[":
        return False

    maximum = state.posMax
    labelStart = state.pos + 1
    labelEnd = state.md.helpers.parseLinkLabel(state, state.pos, False)

    # parser failed to find ']', so it's not a valid span
    if labelEnd < 0:
        return False

    pos = labelEnd + 1

    # check not at end of inline
    if pos >= maximum:
        return False

    if state.src[pos] != "{":
        return False

    try:
        # read in place: copying the rest of the source at each span is quadratic
        end_pos, attrs = parse(state.src, start=pos)
    except ParseError:
        return False

    pos = end_pos + 1

    if not silent:
        state.pos = labelStart
        state.posMax = labelEnd
        token = state.push("span_open", "span", 1)
        _add_attrs(state.md, token, attrs, allowed)
        state.md.inline.tokenize(state)
        token = state.push("span_close", "span", -1)

    state.pos = pos
    state.posMax = maximum
    return True


def _find_opening_of_last(
    tokens: Sequence[Token], last_opening: list[tuple[Token, int, Token]]
) -> int | None:
    """Find the opening token index for the last token, if it is closing.

    Each attribute group after a closing token would otherwise walk back
    over the whole element again, which is quadratic for an element
    with many tokens followed by many groups,
    so the last opening found is kept in ``last_opening``,
    as (closing token, opening token index, opening token),
    and reused while that closing token is still the last token.
    """
    closing = tokens[-1]
    if last_opening:
        cached_closing, index, opening = last_opening[0]
        if (
            cached_closing is closing
            and index < len(tokens)
            and tokens[index] is opening
        ):
            return index
    found = _find_opening(tokens, len(tokens) - 1)
    if found is not None and closing.nesting == -1:
        last_opening[:] = [(closing, found, tokens[found])]
    return found


def _attr_inline_rule(
    state: StateInline,
    silent: bool,
    after: Sequence[str],
    *,
    allowed: set[str] | None = None,
    last_opening: list[tuple[Token, int, Token]] | None = None,
) -> bool:
    # cheapest checks first: reading `state.pending` may join the text
    # accumulated so far, which is not linear on every Python (PyPy)
    if state.src[state.pos] != "{" or not state.tokens:
        return False
    token = state.tokens[-1]
    if token.type not in after or state.pending:
        return False
    try:
        # read in place: copying the rest of the source at each group is quadratic
        end_pos, attrs = parse(state.src, start=state.pos)
    except ParseError:
        return False
    token_index = (
        _find_opening(state.tokens, len(state.tokens) - 1)
        if last_opening is None
        else _find_opening_of_last(state.tokens, last_opening)
    )
    if token_index is None:
        return False
    state.pos = end_pos + 1
    if not silent:
        attr_token = state.tokens[token_index]
        if "class" in attrs and "class" in attr_token.attrs:
            attrs["class"] = f"{attr_token.attrs['class']} {attrs['class']}"
        _add_attrs(state.md, attr_token, attrs, allowed)
    return True


def _attr_block_rule(
    state: StateBlock, startLine: int, endLine: int, silent: bool
) -> bool:
    """Find a block of attributes.

    The block must be a single line that begins with a `{`, after three or less spaces,
    and end with a `}` followed by any number if spaces.
    """
    if is_code_block(state, startLine):
        return False

    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]

    # if it doesn't start with a {, it's not an attribute block
    if state.src[pos] != "{":
        return False

    # find first non-space character from the right
    while maximum > pos and state.src[maximum - 1] in (" ", "\t"):
        maximum -= 1
    # if it doesn't end with a }, it's not an attribute block
    if maximum <= pos:
        return False
    if state.src[maximum - 1] != "}":
        return False

    try:
        _end_pos, attrs = parse(state.src, start=pos, end=maximum)
    except ParseError:
        return False

    # if the block was resolved earlier than expected, it's not an attribute block
    # TODO this was not working in some instances, so I disabled it
    # if (maximum - 1) != new_pos:
    #     return False

    if silent:
        return True

    token = state.push("attrs_block", "", 0)
    token.attrs = attrs  # type: ignore[assignment]
    token.map = [startLine, startLine + 1]

    state.line = startLine + 1
    return True


def _attr_resolve_block_rule(state: StateCore, *, allowed: set[str] | None) -> None:
    """Find attribute blocks and move their attributes to the next block.

    The tokens are rebuilt in one pass,
    since removing each attribute block from the list in turn is quadratic
    in the number of attribute blocks.
    """
    kept: list[Token] = []
    stacked: list[Token] = []
    for token in state.tokens:
        if token.type == "attrs_block":
            stacked.append(token)
            continue
        # skip closing tokens; attributes would be rendered into the closing tag
        if stacked and token.nesting >= 0:
            _add_attrs(state.md, token, _merge_attrs_blocks(stacked, token), allowed)
        stacked = []
        kept.append(token)
    state.tokens[:] = kept


def _merge_attrs_blocks(stacked: Sequence[Token], token: Token) -> dict[str, Any]:
    """Merge stacked attribute blocks, to be added to the token below them.

    Classes are appended, ending with any class the token has already;
    for other attributes, lower blocks take precedence.
    Names are ordered as in the lowest block,
    then the new names of each block above it, from the bottom up.
    Merging them in one pass, rather than block by block,
    keeps this linear in the number of blocks.
    """
    merged: dict[str, Any] = {}
    for block in reversed(stacked):
        for key, value in block.attrs.items():
            if key not in merged:
                merged[key] = value
    if "class" in merged:
        classes = [
            str(block.attrs["class"]) for block in stacked if "class" in block.attrs
        ]
        if "class" in token.attrs:
            classes.append(str(token.attrs["class"]))
        merged["class"] = " ".join(classes)
    return merged


_URL_ATTRS = frozenset(
    (
        "href",
        "src",
        "action",
        "formaction",
        "xlink:href",
        "poster",
        "background",
        "cite",
        "data",
        "longdesc",
        "dynsrc",
        "lowsrc",
        "manifest",
        "codebase",
        "classid",
        "code",
        "object",
        "usemap",
        "profile",
        "list",
    )
)
_URL_LIST_ATTRS = frozenset(("ping", "archive"))
_SRCSET_ATTRS = frozenset(("srcset", "imagesrcset"))
"""Attributes whose value is a URL, checked with ``md.validateLink``."""

_URL_IGNORED_RE = re.compile(r"[\t\n\r]")
_URL_STRIP = "".join(chr(i) for i in range(0x21))


def _is_insecure_attr(key: str) -> bool:
    """Return True for event-handler attributes (``on*``, e.g. ``onclick``).

    They execute JavaScript, so they are removed by default
    when no explicit ``allowed`` list is given.
    """
    return key.lower().startswith("on")


def _is_valid_url(md: MarkdownIt, value: Any) -> bool:
    """Return True if ``md.validateLink`` accepts a URL-valued attribute.

    Browsers ignore ASCII tabs and newlines anywhere in a URL,
    and control characters and spaces around it, before reading its scheme
    (so ``java<TAB>script:`` is a ``javascript:`` URL).
    The value is emitted as written, so those characters are removed
    before it is normalised and validated.
    """
    url = _URL_IGNORED_RE.sub("", str(value)).strip(_URL_STRIP)
    return md.validateLink(md.normalizeLink(url))


def _srcset_urls(value: str) -> list[str]:
    """Return the candidate URLs in a ``srcset`` value.

    Candidates are comma separated and may carry a descriptor after
    whitespace (for example ``image.png 2x``). A URL itself may contain
    commas, as ``data:`` URLs do, so only a comma following a descriptor,
    or trailing the URL, separates candidates.
    """
    urls: list[str] = []
    index = 0
    length = len(value)
    while index < length:
        while index < length and (value[index].isspace() or value[index] == ","):
            index += 1
        if index >= length:
            break
        start = index
        while index < length and not value[index].isspace():
            index += 1
        url = value[start:index]
        if url.endswith(","):
            url = url.rstrip(",")
            if url:
                urls.append(url)
            continue
        # Skip any descriptor, up to the comma separating candidates.
        while index < length and value[index] != ",":
            index += 1
        urls.append(url)
    return urls


def _is_valid_url_attr(md: MarkdownIt, name: str, value: str) -> bool:
    """Return whether a URL-valued attribute passes link validation.

    Attributes holding several URLs are only valid when every URL in
    them is valid, so one rejected candidate removes the attribute.
    """
    if name in _URL_LIST_ATTRS:
        return all(_is_valid_url(md, url) for url in value.split())
    if name in _SRCSET_ATTRS:
        return all(_is_valid_url(md, url) for url in _srcset_urls(value))
    if name in _URL_ATTRS:
        return _is_valid_url(md, value)
    return True


def _add_attrs(
    md: MarkdownIt,
    token: Token,
    attrs: dict[str, Any],
    allowed: set[str] | None,
) -> None:
    """Add attributes to a token, skipping any disallowed attributes.

    When ``allowed`` is not ``None`` only those names are kept.
    When it is ``None`` (the default) event-handler (``on*``) attributes
    are still removed, so untrusted input cannot inject script.
    In both cases, a URL-valued attribute (``href``, ``src``, ...)
    is removed if ``md.validateLink`` rejects it.
    Anything removed is preserved in ``token.meta["insecure_attrs"]``.
    """
    if allowed is not None:
        disallowed = {k: v for k, v in attrs.items() if k not in allowed}
    else:
        disallowed = {k: v for k, v in attrs.items() if _is_insecure_attr(k)}
    disallowed.update(
        (k, v)
        for k, v in attrs.items()
        if k not in disallowed and not _is_valid_url_attr(md, k.lower(), v)
    )

    if disallowed:
        token.meta["insecure_attrs"] = disallowed
        attrs = {k: v for k, v in attrs.items() if k not in disallowed}

    # attributes takes precedence over existing attributes
    token.attrs.update(attrs)
