# Example outputs

These are real outputs from the agent running on this machine, not
hand-written samples. The live run below is the proof the summariser
works against a real model — the trace shows each call, the model that
answered, and the token usage.

## Live run — 28 Nov 2026, trace `d0c3253a5199`

Five fresh arXiv papers (cs.AI + cs.CL), fetched, screened, summarised,
filed. Three summaries came back live from OpenRouter's free tier, two
fell back to the mock summariser when all three free models answered
429 at the same minute — the trace records the fallback honestly, and
the same paper summarised live minutes earlier in a direct test.

| Paper | Engine | Model | Tokens (prompt + completion) | Cost |
| --- | --- | --- | --- | --- |
| 2611.34923 Mixture-of-Loops Transformer | live | baidu/ernie-5.5-flash-preview:free | 556 + 600 | $0 |
| 2611.34920 $μ$-Bench: Multi-User Task Completion in Voice Agents | live | baidu/ernie-5.5-flash-preview:free | 433 + 583 | $0 |
| 2611.34899 Enhancing Maritime Domain Awareness | live | google/gemma-4-26b-a4b-it:free | 493 + 161 | $0 |
| 2611.34887 | mock (all three models 429) | — | — | $0 |
| 2611.34875 | mock (all three models 429) | — | — | $0 |

Total for the three live papers: 1,482 prompt + 1,344 completion tokens,
$0. The fallback chain is visible in the trace: the third paper was
answered by Gemma after Ernie was rate-limited. A retry run
(`f799dffe68f3`, same two papers) hit 429 on all three models at once,
which is what the shared free pools do under burst load — the agent
kept working and filed honest mock briefs instead of failing the run.

## What changed to make live work

- The agent calls `https://openrouter.ai/api/v1/chat/completions`.
  The `api.openrouter.ai` subdomain is blocked by some egress proxies
  (the proxy aborts the CONNECT tunnel), while the website host serves
  the same API and is reachable.
- The old default model (`meta-llama/llama-3.3-70b-instruct:free`) is
  no longer free — it now has a per-token price and no `:free` variant.
  The default list is now Ernie 5.5 Flash, Flint v1.0, then Gemma 4
  26B, all verified free and answering on 28 Nov 2026. Set
  `OPENROUTER_MODELS` in `.env` to change the order.
- Every brief carries `engine`, `model` and `usage`, so a reader can
  always tell a live summary from a mock one.

## Demo paper — DriftGuard (arXiv:2611.25583)

Briefed 28 Nov 2026 for the demo video: `examples/briefs/2611.25583.json`,
traces `981762cf8702` and `1f57c1f77531`. The paper is DriftGuard, online
memory-drift detection for LLM agents (submitted 19 Nov 2026, preprint).
The brief itself was written by the agent from the abstract, through the
normal pipeline — fetch by id, firewall scan, summarise, validate, file,
library. Its engine is mock: both live attempts (19:20 and 19:24 UTC)
came back 429 on all three free models, and both traces record the
fallback honestly. The demo narration (`docs/demo-script-driftguard.md`)
quotes the paper's numbers from the full text — attack success 46.7% to
5.3%, task success 47.7% to 77.3% (Table 5, Mem2ActBench), AUROC 0.92
against 0.73 (Table 1, MINJA, Gemma-4-12B) — with the preprint caveat and
the single-memory limit stated in the video.

## Weekly brief

`briefs/weekly/2026-W48.json` (and the readable `2026-W48.md` next to
it) is the reading brief built from the library after that run: 15
papers due this week, none overdue, all 15 new since 20 Nov. Each paper
carries a one-line summary and a link, so the list reads on its own
without opening every brief.
