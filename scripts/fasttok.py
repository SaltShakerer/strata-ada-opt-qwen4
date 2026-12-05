"""Fast byte-level BPE for the Qwen4 pack, equivalent to `encode_prompt.encode` on short text.

WHY THIS EXISTS
  `encode_prompt.encode` accumulates every non-special span into one buffer and runs a naive
  O(n^2) merge loop over the whole buffer. That is fine for a sentence and unusable for a 64K
  token haystack (minutes to hours). This module applies the same byte-level BPE *per
  pre-token* (which is what the model's own tokenizer does), caches pieces, and matches the
  original encoder on a verification corpus. `selftest.py` checks the equivalence.

The pre-tokenizer pattern and the byte-to-unicode map are imported from the campaign module so
there is exactly one source of truth.
"""
from __future__ import annotations

import functools
import re

import regex

import sys
import os
from pathlib import Path

HERE = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench"))
if str(HERE) not in sys.path:
    sys.path.append(str(HERE))

from encode_prompt import (B2U, PATTERN, SPECIALS,  # noqa: E402
                           bpe, load)

VOCAB, RANKS = load()
_PAT = regex.compile(PATTERN)
# A special token is a hard boundary and is matched before pre-tokenisation (llama.cpp scans
# special tokens first). Without this, `<|im_end|>` glued to a preceding `.` is eaten by the
# punctuation fragment and never recognised.
_SPECIAL_RE = regex.compile("|".join(re.escape(s) for s in
                                     sorted(SPECIALS, key=len, reverse=True)))


@functools.lru_cache(maxsize=65536)
def piece_ids(piece: str) -> tuple[int, ...]:
    mapped = "".join(B2U[b] for b in piece.encode("utf-8"))
    if mapped in VOCAB:                       # ignore_merges: the whole piece first
        return (VOCAB[mapped],)
    out = []
    for s in bpe(list(mapped), VOCAB, RANKS):
        if s in VOCAB:
            out.append(VOCAB[s])
        else:
            for ch in s:
                if ch in VOCAB:
                    out.append(VOCAB[ch])
    return tuple(out)


def encode(text: str) -> list[int]:
    ids: list[int] = []
    i, n = 0, len(text)
    while i < n:
        ms = _SPECIAL_RE.search(text, i)
        limit = ms.start() if ms is not None else n
        if ms is not None and limit == i:
            ids.append(SPECIALS[ms.group()])
            i = ms.end()
            continue
        m = _PAT.match(text, i, limit) if limit > i else None
        if m is not None:
            piece = m.group()
            i = m.end()
        else:
            piece = text[i]
            i += 1
        ids.extend(piece_ids(piece))
    return ids


def decode(ids) -> str:
    """Inverse mapping (special tokens included)."""
    from encode_prompt import bytes_to_unicode
    rev_special = {v: k for k, v in SPECIALS.items()}
    rev = {v: k for k, v in VOCAB.items()}
    u2b = {c: b for b, c in bytes_to_unicode().items()}
    raw = bytearray()
    for i in ids:
        i = int(i)
        if i in rev_special:
            raw.extend(rev_special[i].encode("utf-8"))
            continue
        p = rev.get(i)
        if p is None:
            continue
        for ch in p:
            b = u2b.get(ch)
            raw.extend(ch.encode("utf-8") if b is None else bytes([b]))
    return raw.decode("utf-8", "replace")
