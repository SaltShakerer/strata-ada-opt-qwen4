# The measurement law this campaign finally established

Three runs, same configuration, from `raw/h2-verify.json`:

| arm | rep | tokens/round | decode tok/s | **ms/round** | slots | VRAM free |
|---|---|---|---|---|---|---|
| r768 | 0 | 2.04 | **214.4** | **9.528** | 9,602 | 949 |
| r768 | 1 | 1.00 | 108.3 | 9.434 | — | — |
| r1280 | 0 | 2.30 | **234.1** | **9.537** | 9,117 | 946 |
| r1280 | 1 | 1.07 | **129.8** | **8.216** | 8,552 | 1,407 |

**Decode tok/s varies by 2.2× (108 → 234). `ms/round` varies by 1.16× (8.2 → 9.5).**
The round cost is essentially constant; the apparent throughput difference is almost entirely
whether the lookup drafter happened to catch the continuation. Note r768 rep1: tpr 1.00 and
108 tok/s at the same 9.43 ms/round as its 214 tok/s sibling — the cleanest possible demonstration.

## The law

```
decode_tok_s  =  tokens_per_round / (ms_per_round / 1000)
```

`ms_per_round` is what the engine controls. `tokens_per_round` is what the *prompt* controls.
Reporting the first quotient without the second number is reporting the prompt's draftability, not
the engine's speed.

This is why every quantitative dispute in this campaign happened:
- the "327 tok/s" that was a repeated prompt at 3.35 tpr
- the "152 vs 327" that I first called entirely acceptance and the reviewer narrowed
- the "254 tok/s at 16K" I published as a WDDM correction, which was a draftable prompt
- the reserve sweep where tpr 2.02 → 213 and tpr 1.13 → 175 with no reserve effect

## Consequences for how this campaign reports

1. **Every result table carries `ms/round` and `tpr`.** `harness2.py` enforces it.
2. **Comparisons are made on `ms/round`**, because that is invariant to prompt choice. tok/s is
   reported alongside, never alone.
3. **A tok/s figure that moves without `ms/round` moving is a speculation result, not an engine
   result** — and must be labelled so.
4. Prompt sets must be either fixed across arms or randomised and paired, otherwise tpr differences
   masquerade as engine differences.

## What this means for the earlier headline numbers

| published | correct reading |
|---|---|
| "152 tok/s single-stream" | tpr 1.02, ms/round ~7.0 |
| "327 tok/s" | tpr 3.35 on a 12×-repeated prompt — copy/replay |
| "254 tok/s at 16K after the WDDM fix" | tpr did the work; ms/round ~9.5-9.6 |
| "214 tok/s at 16K re-baseline" | tpr 2.04, ms/round 9.53 |
| "213 tok/s at reserve 768" | tpr 2.02, ms/round ~9.5 |

The engine cost at 16K occupied, full residency, fp16 KV is **~8.2–9.6 ms per verify round**. That is
the number to optimise. On novel prose (tpr ~1.0–1.1) it corresponds to **105–130 tok/s**; on
draftable agentic text (tpr ~2.0–2.3) it corresponds to **215–235 tok/s**. Both are true; neither is
"the speed of Qwen4".

## The honest single-stream claim

> Qwen4-35B-A3B UD-IQ2_S on this RTX 4090 Laptop decodes at **~8.2–9.6 ms per verify round** with
> full expert residency and fp16 KV, and that cost is flat from 2K to 32K occupied context. The
> resulting throughput is **105–130 tok/s on undraftable prose and 215–235 tok/s on agentic text the
> lookup drafter can predict**, with tokens/round reported for every measurement.

That is defensible, and it is the shape of claim that survives review.
