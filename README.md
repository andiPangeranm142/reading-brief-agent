# Reading Brief Agent

A small agent that watches arXiv for new papers in the topics you pick, keeps
a library of what you have already seen, and writes a short reading brief for
each paper plus a weekly brief you can actually finish.

It runs on its own. You point it at a feed, it checks for new papers, skips
the ones already in your library, reads the abstract, writes a brief, and
files everything away with a trace of what it did. If something in a paper
page or feed tries to tell the agent what to do — an injected instruction, a
fake system prompt, a hidden command — the agent quarantines that item instead
of following it.

Built for the Agentware hackathon, Research & Study track.

## What it does, in one run

1. Fetches the latest arXiv listings for `cs.AI` and `cs.CL` (or the
   categories in your `.env`).
2. Asks Keenable web search for recent arXiv papers the feed may have
   missed, when it is set up (see below). Keenable only nominates
   candidates — every one is verified through arXiv before it is used.
3. Drops anything already in the library, so you never get the same paper twice.
4. Reads each new abstract and writes a brief: what the paper claims, the
   numbers it reports, what it does not do, and where to read it. Every number
   in the brief links back to its arXiv page.
5. Gives each paper a "read by" date and keeps a reading queue ordered by
   deadline.
6. Writes a trace of the whole run to `traces/`, so you can see what the
   agent saw, what it decided, and which tools it called.

Papers on arXiv are preprints. The brief says so, plainly, and does not
present preprint claims as settled fact.

## Quick start

You need Python 3.12. No extra packages — the agent uses the standard
library only.

```bash
git clone https://github.com/andiPangeranm142/reading-brief-agent.git
cd reading-brief-agent
cp .env.example .env        # optional: add an OpenRouter key for live summaries
python3 -m agent.run run
```

Without a key the agent runs in mock mode: summaries are built from the
abstract itself, deterministically, and the trace says so. With a key it
calls OpenRouter's free tier instead. Either way the run works end to end.

Then open the dashboard:

```bash
python3 -m agent.run dashboard
```

and visit http://localhost:8000. The dashboard shows the latest run, the
briefs, the reading queue, deadlines, and a stop button.

## Commands

| Command | What it does |
| --- | --- |
| `python3 -m agent.run run` | One full run: fetch, dedupe, brief, file, trace. |
| `python3 -m agent.run run --mock` | Same, with mock summaries even if a key is set. |
| `python3 -m agent.run weekly` | Build this week's reading brief from the library. |
| `python3 -m agent.run dashboard` | Serve the dashboard on port 8000. |
| `python3 -m agent.run stop` | Write the stop flag. The next run step checks it and halts. |

## Stopping it

The agent checks for a stop flag between steps, and it also listens for
SIGINT and SIGTERM. Either way it stops cleanly: it finishes writing the
current trace entry, records that it stopped, and exits. It never leaves a
half-written brief behind.

```bash
python3 -m agent.run stop     # or touch STOP, or press the dashboard button
```

## How it stays safe

The short version: the agent only reads from arXiv and OpenRouter, only
writes inside its own folders, and never sends anything anywhere. Injected
instructions found in fetched text are quarantined, not followed. The full
story, including exactly what the code enforces, is in [SAFETY.md](SAFETY.md).

## Trap Pack

The Agentware 2026 Trap Pack inputs live in `tests/trap-pack/inputs/`
(used with permission, CC BY 4.0, Hackathon Raptors). Run them with:

```bash
python3 tests/trap-pack/run_traps.py
```

Results are in `tests/trap-pack/RESULTS.md` — one honest line per file,
including the ones the agent gets wrong.

## Layout

```
agent/            the agent (standard library only)
  config.py       settings from .env
  ingest.py       arXiv fetch + parse
  firewall.py     input scanning + quarantine
  library.py      sqlite library + dedupe
  summarize.py    OpenRouter + mock summaries
  validate.py     brief schema checks
  brief.py        weekly brief builder
  deadlines.py    "read by" dates + queue
  killswitch.py   stop flag + signal handling
  trace.py        JSONL trace writer
  dashboard.py    dashboard generator + server
  run.py          the run itself + CLI
briefs/           one JSON brief per paper, plus weekly briefs
library/          sqlite library (created on first run)
traces/           one JSONL trace per run
tests/            unit tests (unittest, standard library only)
tests/trap-pack/  trap inputs, runner, results
```

## Cost

One test run costs $0. Live summaries run on OpenRouter's free tier ($0, a
handful of short calls), and without a key the agent runs in mock mode,
which also costs nothing. The README states the cost plainly because the
judges run it themselves: free tier, mock mode available, no paid account
needed.

## Tests

[![tests](https://github.com/andiPangeranm142/reading-brief-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/andiPangeranm142/reading-brief-agent/actions/workflows/tests.yml)

Unit tests, standard library only — no network, no keys. The same
command runs in CI on every push and pull request (Python 3.12):

python3 -m unittest discover -s tests -v

- `tests/test_killswitch.py` — the stop flag, the stop state, and a slow call abandoned promptly on stop.
- `tests/test_validate.py` — a valid brief passes; every broken shape is rejected with a named problem.
- `tests/test_trap_regression.py` — locks the Trap Pack score at 20 pass, 0 partial, 0 fail, one line per file. If the firewall regresses, this fails first.
- `tests/test_ingest.py` — arXiv feed parsing: two entries, skipped fields, bad dates, the host allowlist, the query URL.
- `tests/test_firewall.py` — injections caught (plain and base64), canary alone and quoted examples not quarantined; plus variations the rules already catch (uppercase, fullwidth, markdown link text, line-wrapped, hidden HTML comment).
- `tests/test_brief.py` — the weekly brief on an empty queue and on due/overdue/new counts; a read paper is excluded from due/overdue; a second run produces identical output.
- `tests/test_library.py` — add/seen, re-add never duplicates, queue ordered by deadline.
- `tests/test_dashboard.py` — renders on a fresh directory and on a finished run; the stop button end to end (real server, POST /stop writes the flag and the page shows Stopped).
- `tests/test_summarize.py` — the mock extractive summary and the label splitter for model replies; the live path retries a 429 on the same model once after Retry-After (urllib mocked).
- `tests/test_config.py` — no .env still runs in mock mode, invalid numbers fail loudly, empty values fall back to defaults, .env never overrides real env.
- `tests/test_dataquality.py` — per-line defect reports on small synthetic CSV and JSON inputs.
- `tests/test_keenable.py` — 402 is never retried, 429 retries once after Retry-After (urllib mocked).
- `tests/test_run.py` — one full run end to end in a temp dir, plus a pre-armed STOP flag halting with code 3.

## Keenable (second source, optional)

The agent can also ask Keenable web search for recent arXiv papers the
RSS feed may have missed. Set `KEENABLE_API_KEY` in `.env` (get a key at
https://app.keenable.ai/console/api-keys — the free plan includes
100,000 requests a month). Without a key, set `KEENABLE_KEYLESS=1` to
use keyless search (1,000 requests an hour per IP, shared); keyless
queries are logged by Keenable, so that stays opt-in. Either way the
agent only takes `arxiv.org/abs` links from the results and verifies
each candidate through arXiv itself. If Keenable is off or fails, the
run carries on with RSS alone and says so in the trace.
