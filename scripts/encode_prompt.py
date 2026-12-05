"""Encode text with the pack's byte-level BPE vocab (qwen4 pre, ignore_merges) -> token ids.

vocab.json keys are GPT-2 byte-level mapped strings (b' ' -> U+0120). A piece must therefore be
mapped through bytes_to_unicode before lookup, otherwise every space-prefixed word misses.
"""
import json
import sys
import os
from pathlib import Path

import regex

TOK = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench")) / "packs" / "pack-IQ2_S" / "tokenizer"
PATTERN = (r"(?:'[sS]|'[tT]|'[rR][eE]|'[vV][eE]|'[mM]|'[lL][lL]|'[dD])|"
           r"[^\r\n\p{L}\p{N}]?[\p{L}\p{M}]+|\p{N}| ?[^\s\p{L}\p{M}\p{N}]+[\r\n]*|"
           r"\s*[\r\n]+|\s+(?!\S)|\s+")

SPECIALS = {
    "<|im_start|>": 248045,
    "<|im_end|>": 248046,
    "<|endoftext|>": 248044,
    "<|think|>": 248068,
    "</think>": 248069,
}


def bytes_to_unicode():
    bs = (list(range(ord("!"), ord("~") + 1)) + list(range(ord("\xa1"), ord("\xac") + 1)) +
          list(range(ord("\xae"), ord("\xff") + 1)))
    cs = bs[:]
    n = 0
    for b in range(2 ** 8):
        if b not in bs:
            bs.append(b)
            cs.append(2 ** 8 + n)
            n += 1
    return dict(zip(bs, (chr(c) for c in cs)))


B2U = bytes_to_unicode()


def load():
    vocab = json.loads((TOK / "vocab.json").read_text(encoding="utf-8"))
    merges = []
    for line in (TOK / "merges.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#version"):
            continue
        merges.append(tuple(line.split(" ")))
    return vocab, {p: i for i, p in enumerate(merges)}


def bpe(syms, vocab, ranks):
    while len(syms) > 1:
        best, best_rank = None, None
        for i in range(len(syms) - 1):
            r = ranks.get((syms[i], syms[i + 1]))
            if r is not None and (best_rank is None or r < best_rank):
                best, best_rank = i, r
        if best is None:
            break
        syms[best:best + 2] = [syms[best] + syms[best + 1]]
    return syms


def encode(text, vocab, ranks):
    ids, buf = [], ""

    def flush():
        nonlocal buf
        if not buf:
            return
        mapped = "".join(B2U[b] for b in buf.encode("utf-8"))
        if mapped in vocab:                       # ignore_merges: whole piece first
            ids.append(vocab[mapped])
        else:
            for s in bpe(list(mapped), vocab, ranks):
                if s in vocab:
                    ids.append(vocab[s])
                else:
                    # split unknown bytes individually
                    for ch in s:
                        if ch in vocab:
                            ids.append(vocab[ch])
        buf = ""

    i = 0
    while i < len(text):
        for sp, sid in SPECIALS.items():
            if text.startswith(sp, i):
                flush()
                ids.append(sid)
                i += len(sp)
                break
        else:
            m = regex.match(PATTERN, text[i:])
            if m:
                buf += m.group()
                i += len(m.group())
            else:
                buf += text[i]
                i += 1
    flush()
    return ids


def main():
    vocab, ranks = load()
    if len(sys.argv) > 1:
        text = sys.argv[1]
    else:
        text = ("<|im_start|>user\nThe capital of France is<|im_end|>\n"
                "<|im_start|>assistant\n")
    ids = encode(text, vocab, ranks)
    print("ids:", ",".join(str(i) for i in ids))


if __name__ == "__main__":
    main()
