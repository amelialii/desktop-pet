"""Clipboard skills (run from the frog's right-click menu, not by dropping files)."""
from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit, urlunsplit

# Query parameters that only exist to track who shared/clicked a link.
TRACKING_PARAMS = {
    "fbclid", "gclid", "dclid", "gbraid", "wbraid", "msclkid", "yclid", "twclid", "ttclid",
    "igshid", "igsh", "si", "mc_cid", "mc_eid", "mkt_tok", "ref_src", "ref_url",
    "spm", "spm_id_from", "vd_source", "from_spmid", "unique_k", "is_story_h5",
    "_hsenc", "_hsmi", "oly_anon_id", "oly_enc_id", "rb_clickid", "s_cid",
}
TRACKING_PREFIXES = ("utm_", "share_", "pk_", "hsa_")


def _is_tracking(key: str) -> bool:
    k = key.lower()
    return k in TRACKING_PARAMS or k.startswith(TRACKING_PREFIXES)


def clean_url(text: str) -> str | None:
    """Return the link without tracking parameters, or None if `text` isn't a single link.

    Returns the input unchanged (stripped) when there was nothing to remove.
    """
    s = text.strip()
    if not re.fullmatch(r"https?://\S+", s):
        return None
    parts = urlsplit(s)
    if not parts.query:
        return s
    # Filter the raw "k=v" pieces so everything we keep stays byte-for-byte identical.
    pieces = [p for p in parts.query.split("&") if p]
    kept = [p for p in pieces if not _is_tracking(unquote(p.split("=", 1)[0]))]
    if len(kept) == len(pieces):
        return s
    return urlunsplit(parts._replace(query="&".join(kept)))
