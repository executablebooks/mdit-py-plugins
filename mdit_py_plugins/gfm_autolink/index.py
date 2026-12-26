"""GFM autolink extension rules.

Three inline scanners are registered:

- **gfm_autolink_www** (char ``w``): bare ``www.`` URLs.
  Uses ``add_terminator_char("w")`` so the text scanner interrupts at ``w``.
- **gfm_autolink_protocol** (char ``:``): ``http://``, ``https://``,
  ``mailto:``, ``xmpp:`` URLs via back-scanning ``pending``.
- **gfm_autolink_email** (char ``@``): bare email addresses via
  back-scanning ``pending``.

Since ``:`` and ``@`` are already default terminator characters in
markdown-it-py, the protocol and email rules are invoked at every occurrence
of those characters. They use a *back-scanning* approach: looking backwards
through ``state.pending`` for a protocol prefix or email local-part that was
accumulated by the text rule. This means every ``:`` and ``@`` in the
document incurs a (cheap) regex check or character scan of pending text.

The trade-off vs. a **core-rule** (post-processing) approach — which would
walk the final token stream, find autolink patterns in text tokens, and
split them — is:

- **Inline approach** (current): simpler, integrates naturally with
  ``state.linkLevel`` to suppress matching inside links, but relies on the
  prefix being present in ``state.pending`` (if a prior inline rule consumed
  part of the prefix, matching would fail — unlikely in practice).
- **Core-rule approach**: guaranteed to find all autolinks regardless of
  inline rule ordering, but requires token-stream surgery (splitting text
  tokens and inserting link tokens) and cannot easily interact with nesting
  guards like ``linkLevel``.

The ``w`` terminator is the only *new* terminator added. It causes the text
rule to interrupt at every ``w``, which is a minor performance cost for
documents heavy in that letter, but necessary since ``www.`` must be matched
from the start of the URL.

Specification: https://github.github.com/gfm/#autolinks-extension-

.. versionadded:: 0.5.0

Requires markdown-it-py ≥ 4.1.0.
"""

from __future__ import annotations

import re

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline

from ._match import WwwRun, check_prev, match_any_email, match_http

# Regex to back-scan pending text for a protocol name ending at the current
# position (the colon character).
_PROTO_RE = re.compile(r"(?:^|.)(https?|mailto|xmpp)$", re.DOTALL)

# How much of the pending text can hold a match: the longest protocol name
# (``mailto``), the one character allowed in front of it, and a trailing
# newline that ``$`` also matches before.
_PROTO_SCAN = 8


def gfm_autolink_plugin(md: MarkdownIt) -> None:
    """Enable the GFM autolink extension.

    Recognises bare ``www.`` URLs, ``http(s)://`` URLs,
    ``mailto:``/``xmpp:`` links, and bare email addresses.

    Requires markdown-it-py ≥ 4.1.0.
    """
    if not hasattr(md.inline, "add_terminator_char"):
        raise RuntimeError("gfm_autolink_plugin requires markdown-it-py >= 4.1.0")

    md.inline.add_terminator_char("w")
    md.inline.ruler.push("gfm_autolink_www", _www_inline_rule)
    md.inline.ruler.push("gfm_autolink_protocol", _protocol_rule)
    md.inline.ruler.push("gfm_autolink_email", _email_rule)


# ---------------------------------------------------------------------------
# Helpers (inline rules)
# ---------------------------------------------------------------------------


def _preceding_ok(state: StateInline, bscan_len: int) -> bool:
    """Check whether the character before the back-scanned portion allows an autolink."""
    abs_pos = state.pos - bscan_len
    if abs_pos <= 0:
        return True
    preceding = state.src[abs_pos - 1]
    return check_prev(preceding)


def _create_autolink(
    state: StateInline,
    bscan_len: int,
    total_len: int,
    url: str,
    text: str,
) -> bool:
    """Emit ``link_open`` / ``text`` / ``link_close`` tokens.

    *bscan_len* characters are trimmed from the end of ``state.pending``
    (the back-scanned protocol or local part).  The parser position is
    then advanced by ``total_len - bscan_len`` characters.
    """
    if bscan_len:
        state.pending = state.pending[:-bscan_len]

    full_url = state.md.normalizeLink(url)
    if not state.md.validateLink(full_url):
        return False

    token = state.push("link_open", "a", 1)
    token.attrs = {"href": full_url}
    token.markup = "autolink"
    token.info = "auto"

    token = state.push("text", "", 0)
    token.content = state.md.normalizeLinkText(text)

    token = state.push("link_close", "a", -1)
    token.markup = "autolink"
    token.info = "auto"

    state.pos += total_len - bscan_len
    return True


# ---------------------------------------------------------------------------
# www inline rule  (requires add_terminator_char("w") — markdown-it-py >= 4.1.0)
# ---------------------------------------------------------------------------


def _www_inline_rule(state: StateInline, silent: bool) -> bool:
    """Match ``www.`` autolinks as an inline rule (trigger char: ``w``)."""
    # Autolinks are only recognised when emitting tokens. When skipping
    # silently (e.g. scanning a link label), report no match so the parser
    # steps over this text as plain characters (#160), and do so before
    # scanning anything: a label scan visits every position of the text.
    if silent or state.linkLevel > 0:
        return False

    pos = state.pos
    src = state.src

    # Quick check: must be 'w' and form "www."
    if src[pos] != "w":
        return False
    if pos + 4 > state.posMax or src[pos : pos + 4] != "www.":
        return False

    # Check preceding character (from pending text or start-of-line).
    if state.pending:
        preceding = state.pending[-1]
        if not check_prev(preceding):
            return False
    elif pos > 0:
        preceding = src[pos - 1]
        if not check_prev(preceding):
            return False

    # A www. inside the host-name run of an earlier www. reuses its scan
    # (see WwwRun); rescanning the run for each would be quadratic in its length.
    run = getattr(state, "_gfm_www_run", None)
    if run is None or not run.covers(pos, state.posMax):
        run = WwwRun(src, pos, state.posMax)
        state._gfm_www_run = run  # type: ignore[attr-defined]
    result = run.match(pos)
    if result is None:
        return False

    url, length = result
    label = src[pos : pos + length]

    full_url = state.md.normalizeLink(url)
    if not state.md.validateLink(full_url):
        return False

    token = state.push("link_open", "a", 1)
    token.attrs = {"href": full_url}
    token.markup = "autolink"
    token.info = "auto"

    token = state.push("text", "", 0)
    token.content = state.md.normalizeLinkText(label)

    token = state.push("link_close", "a", -1)
    token.markup = "autolink"
    token.info = "auto"

    state.pos += length
    return True


# ---------------------------------------------------------------------------
# Protocol scanner  (trigger char: ':')
# ---------------------------------------------------------------------------


def _protocol_rule(state: StateInline, silent: bool) -> bool:
    if silent or state.linkLevel > 0:
        return False  # see _www_inline_rule

    pos = state.pos

    # Must start with ':' and have at least 3 more characters.
    if state.posMax - pos < 4 or state.src[pos] != ":":
        return False

    # Back-scan pending text for a known protocol name. Only its tail can hold
    # one, and this rule runs at every ':', so searching all of the pending
    # text is quadratic in the length of the paragraph.
    m = _PROTO_RE.search(state.pending[-_PROTO_SCAN:])
    if m is None:
        return False

    proto = m.group(1)
    bscan_len = len(proto)

    if not _preceding_ok(state, bscan_len):
        return False

    # Match on the source itself, from the back-scanned protocol name,
    # rather than copy the rest of the paragraph at every ':'.
    src, start, end = state.src, pos - bscan_len, state.posMax
    if start < 0 or not src.startswith(proto, start):
        # the pending text does not mirror the source here
        src, start, end = proto + src[pos:end], 0, bscan_len + end - pos

    if proto in ("mailto", "xmpp"):
        result = match_any_email(src, start + bscan_len + 1, proto, start, end)
    else:
        result = match_http(src, start, end)

    if result is None:
        return False

    full_url, total_len = result
    label = src[start : start + total_len]

    return _create_autolink(state, bscan_len, total_len, full_url, label)


# ---------------------------------------------------------------------------
# Bare email scanner  (trigger char: '@')
# ---------------------------------------------------------------------------


def _is_local_char(ch: str) -> bool:
    return ch.isascii() and (ch.isalnum() or ch in ".+-_")


def _restore_underscores(state: StateInline) -> None:
    """Put the start of a local part back into the pending text.

    The emphasis rule makes a token of every ``_``, so only the ``b`` of ``a_b@c.d``
    is pending at the ``@``. A ``_`` inside a word can neither open nor close emphasis,
    so it is plain text, and can be moved back with the text in front of it.
    """
    tokens, delimiters = state.tokens, state.delimiters
    parts = [state.pending]
    while (
        delimiters
        and delimiters[-1].token == len(tokens) - 1
        and delimiters[-1].marker == ord("_")
        and not (delimiters[-1].open or delimiters[-1].close)
        and all(_is_local_char(ch) for ch in reversed(parts[-1]))
    ):
        delimiters.pop()
        state.tokens_meta.pop()
        parts.append(tokens.pop().content)
        if (
            tokens
            and tokens[-1].type == "text"
            and not (delimiters and delimiters[-1].token == len(tokens) - 1)
        ):
            content = tokens[-1].content
            start = len(content)
            while start and _is_local_char(content[start - 1]):
                start -= 1
            parts.append(content[start:])
            if start:
                tokens[-1].content = content[:start]
                break
            tokens.pop()
    if len(parts) > 1:
        state.pending = "".join(reversed(parts))


def _email_rule(state: StateInline, silent: bool) -> bool:
    if silent or state.linkLevel > 0:
        return False  # see _www_inline_rule

    pos = state.pos
    if pos >= state.posMax or state.src[pos] != "@":
        return False
    # Need at least one character after '@'.
    if pos + 1 >= state.posMax:
        return False

    _restore_underscores(state)

    # Back-scan pending text for the local part of the email.
    local_rev: list[str] = []
    for ch in reversed(state.pending):
        if _is_local_char(ch):
            local_rev.append(ch)
        else:
            break

    if not local_rev:
        return False

    local_len = len(local_rev)
    if not _preceding_ok(state, local_len):
        return False

    # Forward-scan for the domain part.
    src, max_ = state.src, state.posMax
    domain_len = 0
    num_period = 0
    for i in range(pos + 1, max_):
        ch = src[i]
        if ch.isascii() and ch.isalnum():
            pass
        elif ch == "@":
            return False
        elif (
            ch == "." and i + 1 < max_ and src[i + 1].isascii() and src[i + 1].isalnum()
        ):
            num_period += 1
        elif ch != "-" and ch != "_":
            break
        domain_len += 1

    if domain_len == 0 or num_period == 0:
        return False

    last_ch = src[pos + domain_len]
    if not (last_ch.isascii() and last_ch.isalnum()) and last_ch != ".":
        return False

    local_part = "".join(reversed(local_rev))
    email_text = local_part + state.src[pos : pos + 1 + domain_len]
    total_len = local_len + 1 + domain_len
    url = "mailto:" + email_text

    return _create_autolink(state, local_len, total_len, url, email_text)
