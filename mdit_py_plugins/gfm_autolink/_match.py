"""URL / email matching helpers for the GFM autolink extension.

Ported from the Rust ``gfm_autolinks`` crate.
"""

from __future__ import annotations

from bisect import bisect_right
import unicodedata

# ---------------------------------------------------------------------------
# Character classification helpers
# ---------------------------------------------------------------------------

_VALID_PREV_CHARS = frozenset(" \t\r\n*_~(")


def check_prev(ch: str) -> bool:
    """Return ``True`` if *ch* is a valid preceding character for an autolink."""
    return ch in _VALID_PREV_CHARS


def _is_valid_hostchar(ch: str) -> bool:
    """Return ``True`` if *ch* is valid inside a domain label (not whitespace/punctuation)."""
    if ch.isspace():
        return False
    cat = unicodedata.category(ch)
    # Unicode punctuation categories: Pc, Pd, Pe, Pf, Pi, Po, Ps
    return not cat.startswith("P")


# Characters that terminate a URL (before autolink_delim trimming).
_SPACE_CHARS = frozenset(" \t\r\n\x00\x0b\x0c")


def _isspace(ch: str) -> bool:
    return ch in _SPACE_CHARS


_LINK_END_ASSORTMENT = frozenset("?!.,:*_~'\"[]")


def _autolink_delim(data: str, link_end: int, start: int = 0) -> int:
    """Trim trailing punctuation from the URL ``data[start:link_end]``."""
    # Truncate at first '<'
    lt = data.find("<", start, link_end)
    if lt != -1:
        link_end = lt

    # Parenthesis counts over ``data[:link_end]``, taken once and then kept in
    # step as ``link_end`` moves back: only the branch below drops a ``)``, and
    # no branch drops a ``(`` (it is not in ``_LINK_END_ASSORTMENT``, so it ends
    # the loop). Recounting the prefix on every step is quadratic in the length
    # of a trailing ``)`` run.
    num_open = data.count("(", start, link_end)
    num_close = data.count(")", start, link_end)

    while link_end > start:
        cclose = data[link_end - 1]

        copen = "(" if cclose == ")" else None

        if cclose in _LINK_END_ASSORTMENT:
            link_end -= 1
        elif cclose == ";":
            new_end = link_end - 2
            while new_end > start and data[new_end].isalpha():
                new_end -= 1
            if new_end < link_end - 2 and data[new_end] == "&":
                link_end = new_end
            else:
                link_end -= 1
        elif copen is not None:
            if num_close <= num_open:
                break
            num_close -= 1
            link_end -= 1
        else:
            break

    return link_end


# ---------------------------------------------------------------------------
# Domain validation
# ---------------------------------------------------------------------------


def _check_domain(
    data: str, allow_short: bool, start: int = 0, end: int | None = None
) -> int | None:
    """Validate the domain name at ``data[start:end]``; return its length or ``None``."""
    if end is None:
        end = len(data)
    if start >= end:
        return None

    np = 0
    uscore1 = 0
    uscore2 = 0

    for i in range(start, end):
        ch = data[i]
        if ch == "_":
            uscore2 += 1
        elif ch == ".":
            uscore1 = uscore2
            uscore2 = 0
            np += 1
        elif not _is_valid_hostchar(ch) and ch != "-":
            if uscore1 == 0 and uscore2 == 0 and (allow_short or np > 0):
                return i - start
            return None
        # else: valid hostchar or '-'

    if (uscore1 > 0 or uscore2 > 0) and np <= 10:
        return None
    if allow_short or np > 0:
        return end - start
    return None


# ---------------------------------------------------------------------------
# www matching
# ---------------------------------------------------------------------------

_EMAIL_OK = frozenset(".+-_")


class WwwRun:
    """The host-name run of a ``www.`` at ``text[start:end]``.

    A ``www.`` that starts later inside the run (its ``www.`` dot is one of the
    run's dots) has a domain that is a suffix of this one: it stops at the same
    character, with the same last two labels. So one scan of the run answers
    :meth:`match` for every ``www.`` in it, where rescanning the run for each of
    them would be quadratic in its length.
    """

    __slots__ = ("_dots", "_ext", "_uscore", "end", "start", "stop", "text")

    def __init__(self, text: str, start: int, end: int) -> None:
        self.text = text
        self.start = start
        self.end = end
        # the dots of the run, from the ``www.`` one to where the domain stops
        dots = [start + 3]
        i = start + 4
        while i < end:
            ch = text[i]
            if ch == ".":
                dots.append(i)
            elif ch != "_" and ch != "-" and not _is_valid_hostchar(ch):
                break
            i += 1
        self.stop = i
        self._dots = dots
        # whether the last two labels hold an underscore
        last = dots[-1]
        self._uscore = "_" in text[last + 1 : i] or (
            len(dots) > 1 and "_" in text[dots[-2] + 1 : last]
        )
        # where the URL ends, found on the first match only
        self._ext = -1

    def covers(self, pos: int, end: int) -> bool:
        """Whether a ``www.`` at *pos*, matched up to *end*, lies in this run."""
        return self.start <= pos < self.stop and end == self.end

    def match(self, pos: int) -> tuple[str, int] | None:
        """Match the ``www.`` at *pos* in the run, as :func:`_check_domain` would.

        Returns ``(url_with_scheme, char_count)`` or ``None``.
        """
        # the dots after this www.'s own one
        np = len(self._dots) - bisect_right(self._dots, pos + 3)
        # underscores in the last two labels fail the domain, except at the end
        # of the input with more than ten dots (see _check_domain)
        if np == 0 or (self._uscore and (self.stop < self.end or np <= 10)):
            return None

        if self._ext < 0:
            # extend to the end of non-space characters, stopping at the first
            # '<' after the domain too (_autolink_delim cuts the URL at the
            # first '<' anyway, also inside the domain)
            ext, end, text = self.stop, self.end, self.text
            while ext < end and not _isspace(text[ext]) and text[ext] != "<":
                ext += 1
            self._ext = ext

        link_end = _autolink_delim(self.text, self._ext, pos)
        matched = self.text[pos:link_end]
        return "http://" + matched, len(matched)


# ---------------------------------------------------------------------------
# http(s):// matching
# ---------------------------------------------------------------------------


def match_http(
    text: str, start: int = 0, end: int | None = None
) -> tuple[str, int] | None:
    """Match an ``http://`` or ``https://`` URL at ``text[start:end]``.

    Returns ``(url, char_count)`` or ``None``.
    """
    if end is None:
        end = len(text)
    if text.startswith("http://", start, end):
        prefix_len = 7
    elif text.startswith("https://", start, end):
        prefix_len = 8
    else:
        return None

    link_end = _check_domain(text, True, start + prefix_len, end)
    if link_end is None:
        return None
    link_end += start + prefix_len

    # extend to the end of non-space characters, or to the first '<' after the
    # domain (_autolink_delim cuts the URL at the first '<' anyway)
    while link_end < end and not _isspace(text[link_end]) and text[link_end] != "<":
        link_end += 1

    link_end = _autolink_delim(text, link_end, start)

    url = text[start:link_end]
    return url, len(url)


# ---------------------------------------------------------------------------
# Email matching
# ---------------------------------------------------------------------------


def match_email(text: str) -> tuple[str, int] | None:
    """Match an email address (optionally prefixed by ``mailto:``/``xmpp:``)."""
    pos = 0
    protocol: str | None = None
    if text.startswith("mailto:"):
        protocol = "mailto"
        pos = 7
    elif text.startswith("xmpp:"):
        protocol = "xmpp"
        pos = 5

    return match_any_email(text, pos, protocol)


def match_any_email(
    text: str,
    pos: int,
    protocol: str | None,
    start: int = 0,
    end: int | None = None,
) -> tuple[str, int] | None:
    """Match an email address in *text* starting the local-part scan at *pos*.

    *protocol* is ``"mailto"``, ``"xmpp"``, or ``None`` (bare address).
    Returns ``(url, char_count)`` or ``None``.
    """
    size = len(text) if end is None else end

    # scan local part (before @)
    start_pos = pos
    while pos < size:
        ch = text[pos]
        if ch.isascii() and (ch.isalnum() or ch in _EMAIL_OK):
            pos += 1
            continue
        if ch == "@":
            break
        return None

    if pos == start_pos:
        return None

    # scan domain (after @)
    link_end = pos + 1
    np = 0
    num_slash = 0

    while link_end < size:
        ch = text[link_end]
        if ch.isascii() and ch.isalnum():
            pass
        elif ch == "@":
            if protocol != "xmpp":
                return None
        elif (
            ch == "."
            and link_end < size - 1
            and text[link_end + 1].isascii()
            and text[link_end + 1].isalnum()
        ):
            np += 1
        elif ch == "/" and protocol == "xmpp" and num_slash == 0:
            num_slash += 1
        elif ch != "-" and ch != "_":
            break
        link_end += 1

    if link_end - start < 2 or np == 0:
        return None
    last_ch = text[link_end - 1]
    if not (last_ch.isascii() and last_ch.isalpha()) and last_ch != ".":
        return None

    matched = text[start:link_end]
    url = "mailto:" + matched if protocol is None else matched

    return url, link_end - start
