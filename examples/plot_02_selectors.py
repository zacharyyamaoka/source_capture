"""
02 · Name a place in it: the eight selectors
============================================

A selector is an address into a source. Text-anchored (`TextQuote`, `TextPosition`, `XPath`, `Css`, `TableCell`,
`Note`) and geometry-anchored (`PageBox`, `Page`). Each has a compact string, the form a caller stores, that `parse`
reads back, and the contract §2 Location dict it stands for.
"""

from source_capture import Css, Note, Page, PageBox, TableCell, TextPosition, TextQuote, XPath, parse

for selector, kind in [
    (TextQuote("9 Nm", prefix="Rated torque ", suffix=" Peak"), "html"),
    (TextPosition(840, 846), "text"),
    (PageBox(2, 0.61, 0.40, 0.07, 0.02), "pdf"),
    (Page(33), "pdf"),
    (XPath("/html/body/main/table[1]/tr[2]/td[2]"), "html"),
    (Css("table#specs td"), "html"),
    (TableCell(2, 2), "html"),
    (Note(heading="Pricing"), "text"),
]:
    compact = selector.compact()
    print(f"{type(selector).__name__:12} {compact}")
    print(f"{'':12} → {selector.to_location(kind)}   parse() round-trips: {parse(compact) == selector}")
