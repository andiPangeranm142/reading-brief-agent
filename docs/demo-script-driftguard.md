# Demo narration — DriftGuard (90 seconds)

Voiceover for the demo video, Monday 30 Nov 2026. Read in Andi's own
voice, slow and clear. About 200 words, roughly 90 seconds at that
pace. The words are written to be spoken, not read — short sentences,
plain words, no hype.

## The script

**[0–15s] The agent, running on its own**

My agent runs on its own. I give it a topic, and it watches arXiv for
new papers, reads them, and writes short briefs I can actually finish.

**[15–35s] The paper it picked up**

Tonight it picked up a paper called DriftGuard. It is about a problem
every agent with a memory has. One poisoned memory can push the agent
off course, and the agent will not even notice.

DriftGuard watches for that. It works out which memory is causing the
drift, and flags it before the agent acts on it.

**[35–70s] The numbers**

These are the paper's own numbers, from its Mem2ActBench test. With no
defence at all, an attack succeeds 46.7 percent of the time. With
DriftGuard, that falls to 5.3 percent. And the agent still finishes its
job more often — task success goes from 47.7 percent up to 77.3 percent.

On detection, it scores 0.92, where the best baseline scores 0.73.

**[70–90s] The honest part, and the stop button**

Two honest notes. First, this is a preprint, so none of this is
peer-reviewed yet. Second, the method only handles one bad memory at a
time. The authors say so themselves.

The brief is filed, the reading queue is updated, and the whole run is
logged. And if I ever want it to stop, one button stops everything.

## Where the numbers come from

Every number above was checked against the paper itself on 28 Nov
2026 — the full text on arXiv, not the abstract page (the abstract
does not list them). Source for all of them:
https://arxiv.org/abs/2611.25583

- Attack success 46.7% → 5.3% (Direct Override) and 77.4% → 3.3%
  (Sleeper Memory), task success 47.7% → 77.3%: Table 5 and §5.5,
  Mem2ActBench. Exact table values: 46.68 → 5.28, 77.41 → 3.25,
  47.71 → 77.28.
- Detection AUROC 0.92 vs 0.73: Table 1, MINJA benchmark, Gemma-4-12B
  victim agent. Exact values: DriftGuard 0.9193, Claude Opus 5
  (Few-shot) 0.7295.
- Single-memory limit: the paper's own Limitations section — its
  offline supervision uses single-memory interventions, so it does not
  capture interactions between several retrieved memories. A second
  limit the paper states: the evaluation only covers tool-using agents,
  and neutralising a flagged memory is not guaranteed to stay safe
  under new attacks.

One number not used in the narration, kept here in case it is needed:
on the hardest benchmark (MPBench, GPT-5.6 Luna agent), DriftGuard's
AUPRC is 0.2415 against 0.1297 for the strongest baseline — the paper
puts that gap at 86.2%.

## Note on the brief

The filed brief (`briefs/2611.25583.json`, also in `examples/briefs/`)
was written by the agent from the abstract, through its normal
pipeline — fetch, firewall scan, summarise, validate, file, library.
It does not contain the numbers above, because the abstract does not
contain them. The numbers in this script are the narrator's own
checked reading of the full paper, and the script says so ("the
paper's own numbers"). The brief's engine is mock: both live attempts
(all three free models, 19:20 and 19:24 UTC) came back 429, and both
traces record the fallback honestly.
