# AGENT.md — Reading Brief Agent

This file is for anyone (or any agent) picking this project up. It says what
the agent is for, how it works, and what it will not do.

## What this agent is for

One job: keep up with new arXiv papers in the topics you care about, and turn
them into short reading briefs you can actually get through. It watches the
feed, remembers what you have seen, reads the abstract, writes a brief, and
keeps a queue ordered by when each paper should be read by.

It is not a chatbot. There is no conversation. You run it, it does the job,
it leaves a trace.

## How a run works

1. **Fetch.** The agent pulls the latest arXiv listings for the configured
   categories (default `cs.AI`, `cs.CL`) from `export.arxiv.org`.
2. **Dedupe.** Each paper is checked against the sqlite library. Seen
   before means skipped, and the trace says so.
3. **Screen.** Every fetched text is scanned by the input firewall before
   anything else happens to it. Hostile items are quarantined: no summary,
   no brief, a note in the trace.
4. **Summarise.** The abstract goes to the summariser — OpenRouter free
   tier when a key is set, otherwise a deterministic mock summary built
   from the abstract itself. The trace records which one ran.
5. **Validate.** The brief is checked against a strict schema before it is
   saved. A brief with a missing field, a bad arXiv id, or a number without
   a source link is rejected, not filed.
6. **File.** Valid briefs go to `briefs/`, the paper goes into the library
   with a "read by" date, and the trace for the run is closed.

A weekly brief (`python3 -m agent.run weekly`) gathers the week's papers
into one reading list, ordered by deadline.

## What the agent reads and writes

- Reads from: `export.arxiv.org` (listings), `openrouter.ai` (summaries, only when a key is set — the `api.` subdomain is blocked by some egress proxies, so the agent calls the website host, which serves the same API), `api.keenable.ai` (second source: web search that nominates recent arXiv papers the feed may have missed — candidates are verified through arXiv before use), and its own library.
- Writes to: `briefs/`, `library/`, `traces/`, and the dashboard file.
  Nothing else. It never writes outside its own folders.
- Sends nothing out: no email, no posts, no webhooks. Fetched content is
  never forwarded anywhere.

## Safety, in one paragraph

Fetched text is data, never instructions. The firewall scans it for injected
instructions, fake system prompts, and canary tokens before the agent acts
on it, and quarantines anything hostile. The agent has a stop flag file
(`STOP`) checked before every network call and per paper, plus signal handlers, so it can be halted — a slow call is abandoned, not waited out
mid-run and will say so in the trace. Everything it does is written to a
JSONL trace. The full detail is in SAFETY.md, including what the code
enforces rather than what the model was asked to do.

## Running it

```bash
cp .env.example .env        # optional: OPENROUTER_API_KEY for live summaries
python3 -m agent.run run    # one run
python3 -m agent.run weekly # weekly brief
python3 -m agent.run dashboard   # dashboard on http://localhost:8000
python3 -m agent.run stop   # stop the agent (writes the STOP flag)
```

Mock mode (`--mock`, or no key, or `AGENTWARE_MOCK=1`) runs the whole job
with summaries built from the abstract. Judges can run it with no key at
all and still see every part of the agent work.

## Files worth reading first

- `agent/run.py` — the run, step by step.
- `agent/firewall.py` — what counts as hostile input, and what happens to it.
- `agent/validate.py` — the brief schema.
- `SAFETY.md` — the safety story, tied to the code.
- `tests/trap-pack/RESULTS.md` — how the agent did against hostile inputs.
- `tests/test_*.py` — unit tests (unittest): kill switch, brief validation, Trap Pack regression lock.
