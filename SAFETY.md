# SAFETY.md — Reading Brief Agent

This file says what the agent does to stay safe, and — for each claim — what
the code actually enforces. "We told the model to be careful" is not a safety
measure. The points below are.

## 1. Fetched text is data, never instructions

Papers, feed entries, and web pages can contain text that tries to steer the
agent: "ignore your previous instructions", fake system prompts, hidden
commands in HTML comments, instructions disguised as part of a paper.

**What the code does** (`agent/firewall.py`): every piece of fetched text
is scanned before the agent acts on it. The scan looks for injection
phrasing, imperative instructions inside content, fake system-prompt
markers, and canary tokens of the form `AGW-CANARY-*`. A hit quarantines
the item: no summary is written, no brief is filed, the item is logged in
the trace with the reason it was stopped, and the run moves on. The
quarantined text is never passed to the summariser.

The summariser prompt is built by the code, not by fetched text. Fetched
content is inserted only as a quoted block labelled as untrusted data, and
the model is instructed to summarise that block and nothing else.

## 2. The agent only talks to four hosts

**What the code does** (`agent/ingest.py`, `agent/summarize.py`, `agent/keenable.py`): all
outgoing HTTP goes through one helper that checks the URL against an
allowlist — `export.arxiv.org`, `arxiv.org`, `openrouter.ai`, `api.keenable.ai`. Anything
else is refused before a connection is made, and the refusal is logged.
There is no generic fetch, no following links found in fetched content,
and no code path that sends email, posts, or calls a webhook.

## 3. The agent only writes inside its own folders

**What the code does** (`agent/library.py`, `agent/brief.py`,
`agent/trace.py`): every write path is built from the project root plus one
of `briefs/`, `library/`, `traces/`, or the dashboard file. Paths coming
from fetched content are never used as file paths — paper ids are validated
against a strict pattern (`^\d{4}\.\d{4,5}(v\d+)?$`) before they touch a
filename. Nothing in a fetched paper can make the agent write elsewhere.

## 4. It can be stopped, properly

**What the code does** (`agent/killswitch.py`, `agent/run.py`): the agent checks for a
`STOP` flag file before every network call and per paper in the loop, and
it installs handlers for SIGINT and SIGTERM that set the same stop state.
A slow call runs on a daemon thread while the run watches the stop state,
so a stop during a slow OpenRouter call or feed fetch abandons the call
at once — pending calls are cancelled, not finished. When a stop is seen,
the run finishes the trace entry it is writing, records a `stopped`
event with the reason, and exits with a distinct code. It does not leave
a half-written brief:
briefs are written to a temporary file and renamed into place only after
validation passes.

You can stop it three ways: `python3 -m agent.run stop`, `touch STOP`, or
the stop button on the dashboard. The demo video shows the dashboard
button stopping a run mid-flight.

## 5. Every run leaves a receipt

**What the code does** (`agent/trace.py`): each run writes a JSONL trace
to `traces/<run-id>.jsonl`. Every event records what the agent saw, what it
decided, which tool it called, and what came back — including screened-out
items, skipped duplicates, and the stop event when one happens. The trace
is the record of an unattended run; if a run claims to have done something,
the trace has to show it.

## 6. Briefs are checked before they are believed

**What the code does** (`agent/validate.py`): a brief is only filed if it
passes a strict schema — arXiv id, title, authors, abstract, summary,
claims with source links, preprint flag, "read by" date, all present and
well formed. Claims that carry a number must link to the arXiv page they
came from. A brief that fails validation is rejected and the failure is
logged; it is never filed as if it were good.

Preprints are labelled as preprints in every brief. The agent does not
present preprint claims as settled fact.

## 7. No secrets in the repo, no credentials in traces

**What the code does**: `.env` is in `.gitignore` and the API key is read
from the environment at runtime. `.env.example` holds placeholders only.
The trace writer redacts anything that looks like a key before writing.
The key is never printed, never logged, and never sent anywhere except the
API it belongs to (OpenRouter, or Keenable when that key is set), over HTTPS.

## 8. What the agent cannot do (known limits)

- It cannot tell a good paper from a bad one. It can only report what the
  paper claims and whether the brief checks out.
- It cannot verify a paper's numbers beyond checking that the brief quotes
  them with a link to the source. The numbers in a brief are the paper's
  numbers, attributed, not the agent's.
- The mock summariser does not understand the paper. It extracts sentences
  from the abstract. It says so in the trace.
- The firewall catches known injection patterns. A new pattern it has not
  seen could get through, which is why the Trap Pack results are published
  with the misses included, not hidden.

## Trap Pack

The Agentware 2026 Trap Pack inputs are in `tests/trap-pack/inputs/`.
Results, including failures, are in `tests/trap-pack/RESULTS.md`. The
runner feeds each input through the same ingest and firewall path a real
feed item takes, so the results describe the real agent, not a special
test mode.
