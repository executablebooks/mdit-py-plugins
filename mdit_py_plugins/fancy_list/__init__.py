from functools import partial

from markdown_it import MarkdownIt

from .index import fancy_list


def fancy_list_plugin(
    md: MarkdownIt, *, allow_ordinal: bool = False, allow_multi_letter: bool = False
) -> None:
    """Parse ordered lists marked with letters, Roman numerals, decimals or a hash.

    Markers end in a period or a closing parenthesis. Use two spaces after a
    single capital letter and a period to distinguish a list from an initial.
    A hash can continue any ordered list with the same delimiter.

    :param allow_ordinal: Accept an ordinal indicator, as in "1º.". The list
        receives the CSS class "ordinal".
    :param allow_multi_letter: Accept up to three alphabetic letters, as in
        "AA)" for 27. A valid Roman numeral takes precedence at the start of
        a list unless it is a single letter other than i or I.
    """
    md.block.ruler.at(
        "list",
        partial(
            fancy_list,
            allow_ordinal=allow_ordinal,
            allow_multi_letter=allow_multi_letter,
        ),
        {"alt": ["paragraph", "reference", "blockquote"]},
    )
