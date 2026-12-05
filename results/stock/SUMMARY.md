# delta measured results

## Token-level parity vs llama.cpp

n_new=64 margin=2.0 elapsed=345.2s

Both engines consumed identical token ids and generated greedily. Only the FIRST divergence is scored: up to it the prefixes are identical, so llama's logits rank Strata's token like-for-like. Later positions condition on different text.

| profile | prompts | identical | mean prefix | min prefix | first divergences | near-ties | max first margin | verdict |
|---|---|---|---|---|---|---|---|---|
| fp16_auto | 5 | 1 | 28.8 | 5 | 4 | 4 | 0.514982 | PASS |
| int8_auto | 5 | 0 | 28.6 | 5 | 5 | 5 | 0.514982 | PASS |
| fp16_filled | 5 | 2 | 32.0 | 2 | 3 | 3 | 1.366711 | PASS |
| int8_filled | 5 | 1 | 24.2 | 2 | 4 | 4 | 0.302876 | PASS |
| fp16_auto_mtp | 5 | 1 | 32.8 | 2 | 4 | 4 | 0.676702 | PASS |

Per prompt/profile:

| prompt | tokens | profile | identical | prefix | first div | rank | margin | choice vs llama top-1 |
|---|---|---|---|---|---|---|---|---|
| a197151f8a | 15 | fp16_auto | no | 30/64 | 30 | 2 | 0.2645 | ' and' vs ' as' |
| a197151f8a | 15 | int8_auto | no | 10/64 | 10 | 2 | 0.0441 | '###' vs 'The' |
| a197151f8a | 15 | fp16_filled | no | 14/64 | 14 | 2 | 0.0804 | ' responsible' vs ' the' |
| a197151f8a | 15 | int8_filled | no | 10/64 | 10 | 3 | 0.0915 | '##' vs 'The' |
| a197151f8a | 15 | fp16_auto_mtp | no | 10/64 | 10 | 2 | 0.0441 | '###' vs 'The' |
| 7aee150859 | 30 | fp16_auto | no | 37/64 | 37 | 2 | 0.0422 | '\n\n' vs '\n' |
| 7aee150859 | 30 | int8_auto | no | 37/64 | 37 | 2 | 0.0422 | '\n\n' vs '\n' |
| 7aee150859 | 30 | fp16_filled | yes | 64/64 | - | - | - | - |
| 7aee150859 | 30 | int8_filled | no | 37/64 | 37 | 2 | 0.0422 | '\n\n' vs '\n' |
| 7aee150859 | 30 | fp16_auto_mtp | no | 37/64 | 37 | 2 | 0.0422 | '\n\n' vs '\n' |
| dc0455b792 | 15 | fp16_auto | no | 8/64 | 8 | 3 | 0.1777 | ' What' vs ' ' |
| dc0455b792 | 15 | int8_auto | no | 40/64 | 40 | 2 | 0.0448 | '?' vs '\n\n' |
| dc0455b792 | 15 | fp16_filled | no | 16/64 | 16 | 7 | 1.3667 | 'Answer' vs '1' |
| dc0455b792 | 15 | int8_filled | no | 8/64 | 8 | 3 | 0.1777 | ' What' vs ' ' |
| dc0455b792 | 15 | fp16_auto_mtp | yes | 64/64 | - | - | - | - |
| f43792a642 | 14 | fp16_auto | yes | 64/64 | - | - | - | - |
| f43792a642 | 14 | int8_auto | no | 51/64 | 51 | 2 | 0.1200 | 'ls' vs 'cat' |
| f43792a642 | 14 | fp16_filled | yes | 64/64 | - | - | - | - |
| f43792a642 | 14 | int8_filled | yes | 64/64 | - | - | - | - |
| f43792a642 | 14 | fp16_auto_mtp | no | 51/64 | 51 | 6 | 0.6767 | 'echo' vs 'cat' |
| 850c7a0b6a | 40 | fp16_auto | no | 5/64 | 5 | 2 | 0.5150 | ' system' vs ' side' |
| 850c7a0b6a | 40 | int8_auto | no | 5/64 | 5 | 2 | 0.5150 | ' system' vs ' side' |
| 850c7a0b6a | 40 | fp16_filled | no | 2/64 | 2 | 2 | 0.3029 | ' replicas' vs ' cluster' |
| 850c7a0b6a | 40 | int8_filled | no | 2/64 | 2 | 2 | 0.3029 | ' replicas' vs ' cluster' |
| 850c7a0b6a | 40 | fp16_auto_mtp | no | 2/64 | 2 | 2 | 0.3029 | ' replicas' vs ' cluster' |

## Long-context gate

seed=1796443353 cells=40 (`--modes multihop,needle`; novel text, zero repeated 64-token windows)

### qwen4-delta-int8_auto / multihop

| length | occupied | d=0.10 | d=0.30 | d=0.50 | d=0.70 | d=0.90 |
|---|---|---|---|---|---|---|
| 8192 | 8246 | PASS | PASS | PASS | PASS | PASS |
| 16384 | 16453 | PASS | PASS | PASS | PASS | PASS |
| 32768 | 32826 | PASS | PASS | PASS | PASS | PASS |
| 65536 | 65597 | PASS | PASS | PASS | PASS | PASS |

### qwen4-delta-int8_auto / needle

| length | occupied | d=0.10 | d=0.30 | d=0.50 | d=0.70 | d=0.90 |
|---|---|---|---|---|---|---|
| 8192 | 8249 | PASS | PASS | PASS | PASS | PASS |
| 16384 | 16432 | PASS | PASS | PASS | PASS | PASS |
| 32768 | 32813 | PASS | PASS | PASS | PASS | PASS |
| 65536 | 65582 | PASS | PASS | PASS | PASS | PASS |


## Quality suite - model `qwen4-delta-fp16_filled`

elapsed=9.2s tasks=24

| category | pass | n |
|---|---|---|
| agentic | 2 | 2 |
| arithmetic | 4 | 5 |
| code_js | 3 | 3 |
| code_python | 6 | 6 |
| json | 4 | 4 |
| reasoning | 3 | 4 |
| **total** | **22** | **24** |

Failures:

| task | detail |
|---|---|
| arith_expr | 125 |
| reason_avg_speed | **60** |
