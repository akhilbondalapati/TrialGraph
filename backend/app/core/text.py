"""Deterministic text normalization shared by ingestion, entity resolution and search."""

import re
import unicodedata

_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-")
_WS = re.compile(r"\s+")
_EDGE_PUNCT = re.compile(r"^[\s\.,;:()\[\]'\"]+|[\s\.,;:()\[\]'\"]+$")


def normalize_name(value: str) -> str:
    """Case-fold and canonicalize a biomedical name for exact matching.

    >>> normalize_name("  Non\u2013Small Cell Lung Cancer. ")
    'non-small cell lung cancer'
    >>> normalize_name("Pembrolizumab (MK-3475)")
    'pembrolizumab (mk-3475)'
    """
    v = unicodedata.normalize("NFKC", value).translate(_DASHES).casefold()
    v = _WS.sub(" ", v)
    return _EDGE_PUNCT.sub("", v)


def clean_text(value: str | None) -> str | None:
    """Trim whitespace and drop empty strings; keeps internal newlines (criteria are lists)."""
    if value is None:
        return None
    v = unicodedata.normalize("NFC", value).replace("\r\n", "\n").strip()
    return v or None
