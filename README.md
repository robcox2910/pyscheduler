# PyScheduler

Build your own job scheduler, a timetable that runs computer jobs on time and in the right order, from scratch in Python.

Part of the [From scratch in Python](https://robcox2910.github.io/) series.

It is an educational Autosys / Control-M style job scheduler, built on our
own libraries: [pynet](https://github.com/robcox2910/pynet)
(event loop and processes), [pyweb](https://github.com/robcox2910/pyweb)
(web server) and [pydb](https://github.com/robcox2910/pydb) (journalled
database). From v0.2, alerts and remote agents also use
[pymq](https://github.com/robcox2910/pymq) (message broker).

## What It Is

A school runs on a timetable: maths at nine, lunch at twelve, and the
science lab only once the kit is out. PyScheduler is that timetable for
computer jobs. You describe your jobs in a YAML file and it:

- fires them on cron-style schedules, in their own time zones, on business
  calendars with holidays, through clock changes;
- waits for dependencies (on success, on failure or on any ending), and
  works out which business day each run is for;
- retries failures with growing waits, times jobs out, and keeps to a
  global cap and named pools;
- runs every attempt under a small **minder** process that writes down how
  it ended, so a crash of the scheduler loses nothing: on restart it
  recovers, adopts what is still running and catches up what it missed;
- saves everything write-ahead to a journalled store, in group commits;
- lets operators hold, release, kill, rerun, force and backfill runs over a
  JSON HTTP API with bearer tokens, or with the `pysched` command line;
- forecasts what will run, and checks a config for every mistake before it
  ever runs.

It is concurrent: one event loop looks after every running job. In a test,
200 real jobs started together and finished in about 3 to 5 s,
depending on the machine; only about 20 to 35 are alive at the busiest
instant, because each attempt pays a Python start-up for its
minder. Through it all, 99 % of the loop's 10 ms ticks are less than
50 ms late.

## Quick Start

Needs Python 3.14 and [uv](https://docs.astral.sh/uv/). POSIX only (macOS or Linux, not Windows).

```bash
uv sync --all-extras
uv run pysched validate examples/etl.yaml       # check the example config
uv run pysched serve examples/etl.yaml          # start the scheduler (leave it running)
```

In another terminal:

```bash
uv run pysched trigger extract --run-date 2026-10-16
uv run pysched trigger fetch-rates --run-date 2026-10-16
uv run pysched status --date 2026-10-16
uv run pysched log fetch-rates.2026-10-16.1 --attempt 1 --stderr
```

`examples/etl.yaml` is a small nightly chain on a UK business calendar:
`extract` then `transform`, and a flaky `fetch-rates` that fails its first
attempt and succeeds on the retry, all feeding `load` (which shares a
one-slot `warehouse` pool with `transform`), plus a `cleanup` job that only
runs on a day `load` fails. Runs use `previous_business_day`, so Monday's
02:00 run processes Friday.

## Phase 2: Alerts and File Watchers

A smoke alarm is no use if nobody hears it. Phase 2 adds the ears:

- **Alerts**: the scheduler raises an alert when a run `failed`, is
  `retrying`, `blocked`, `lost`, ran `too_short` or `too_long`, or
  `never_started` by its `must_start_by`; when a file watcher gives up
  (`watcher_timeout`); and when a config reload fails (`reload_failed`). A job sets `min_runtime`,
  `max_runtime` and `must_start_by`, and its own `alerts:` to switch kinds
  on or off.
- **Routing**: every alert has a topic, `alert.<kind>.<criticality>.<job>`.
  `routes:` match topics with `*` (one word) and `#` (any number of words)
  and pick notifiers. Deliveries are written to the store first, retried
  with backoff, and replayed after a restart.
- **Notifiers**: `log`, `command`, `webhook`, `slack`, `telegram` and
  `email`, with `${SECRET}` values kept out of the file.
- **File watchers**: a job with `type: file_watcher` waits for files
  matching `watch` to arrive and sit still for `min_age`, then succeeds
  and hands the list to its dependents as `{files}` (and
  `PYSCHED_FILES`). It uses no pool or running slot while waiting, and
  raises `watcher_timeout` after `give_up_after`.

Try it with `examples/alerts.yaml`:

```bash
uv run pysched validate examples/alerts.yaml
uv run pysched serve examples/alerts.yaml          # leave it running
```

In another terminal:

```bash
uv run pysched trigger always-fails --run-date 2026-10-16
uv run pysched trigger slow-job --run-date 2026-10-16
touch examples/inbox/trades.csv
uv run pysched trigger inbox --run-date 2026-10-16
uv run pysched alerts
cat examples/logs/alerts.log
```

`pysched alerts` lists what was raised and which deliveries were sent,
and `pysched replay <alert-id>` sends an alert's dead deliveries again. Concept pages:
[Alerts](docs/concepts/alerts.md), [Routing Alerts](docs/concepts/routing-alerts.md),
[Notifiers](docs/concepts/notifiers.md) and [File Watchers](docs/concepts/file-watchers.md).

## Phase 3: The Web UI

A noticeboard in the school hall beats asking the secretary. Phase 3 adds
one, served by the scheduler itself with no extra install and no build
step:

- **Login and roles**: a `users_file` (make a line with `pysched hash-password`)
  gives each person a role: viewer, operator or admin. Bearer tokens and
  browser sessions go through one access layer, with a CSRF token on
  anything a cookie changes.
- **The board** (`/`): a row per run for any date, with state badges,
  duration against the job's typical duration, filters, and critical
  failures pinned to the top. Operators get rerun, hold, release, kill and
  the other actions as buttons.
- **Run and job pages**: attempts, events, alerts and their deliveries, the
  definition the run used, and a **live log tail**.
- **The dependency graph** (`/graph`): layered left to right, coloured by
  state, with failure and cross-date edges drawn differently and a focus
  mode that lights up everything upstream and downstream.
- **The timeline** (`/timeline`): hour, day and week views of when every job
  really ran, with forecast "ghost" bars for what is still to come; and the
  forecast table (`/forecast`).
- **Admin** (`/admin`): config versions with a diff against the one
  before, and the dead-letter tray with a replay button.
- **Live updates**: pages follow the scheduler over server-sent events with
  numbered ids, so a dropped connection catches up (or reloads) by itself.

Try it with the seeded demo: twelve jobs, three days of real runs, a flaky
job, a file watcher and a critical failure. It listens on loopback only.

```bash
uv run python examples/ui_demo.py          # prints the address; log in as admin / demo
uv run python examples/ui_demo.py --seed-only
```

Concept pages: [The Web UI](docs/concepts/web-ui.md),
[Live Updates](docs/concepts/live-updates.md),
[Graph Layout](docs/concepts/graph-layout.md) and
[Timelines](docs/concepts/timelines.md); the auth modes are in
[The HTTP API](docs/concepts/http-api.md).

## Phase 4: Remote Agents

A shop with drivers can deliver across town. Phase 4 lets a job run on
another machine:

- **Agents**: `pysched-agent` is a worker that takes sealed orders from a
  pymq broker, runs them with the same minder the scheduler uses and
  reports back. A job picks its place with `agent: name` or
  `agent_tags: [gpu]`.
- **An `agents:` section**: the scheduler embeds a broker (`listen`) or
  uses an existing one (`broker`), with a secrets file naming each agent.
- **Heartbeats**: an agent says "still here" every 10 seconds. Silence for
  `agent_grace` marks it offline; an attempt unheard for `lost_after` is
  failed as `lost`, and retries apply.
- **Remote logs**: fetched from the agent on demand (503 if it is offline).
- **Signed messages**: every message carries an HMAC seal, a date and a
  one-time nonce. The broker itself has no authentication or encryption,
  so use loopback, a trusted network or a tunnel.
- `GET /api/agents`, the `/agents` page and `pysched agents` show who is online.

Try it: a scheduler and two agents in one process, a pinned job and a
tagged job, and a printout of which agent ran each:

```bash
uv run python examples/agents_demo.py
```

Concept pages: [Remote Agents](docs/concepts/remote-agents.md),
[Heartbeats](docs/concepts/heartbeats.md) and
[Signed Messages](docs/concepts/signed-messages.md).

## Config Reference

The config format (scheduler settings, calendars, pools, defaults and
every job key) is described in the docs:

- [Config Files](docs/concepts/config.md) and [YAML](docs/concepts/yaml.md)
- [Templates and Values](docs/concepts/templates.md) for `{run_date}` and `${SECRET}`
- [Cron Expressions](docs/concepts/cron.md) and [Calendars and Run Dates](docs/concepts/calendars-and-run-dates.md)
- [Validation](docs/concepts/validation.md) for every check `pysched validate` makes

The full design is in `docs/superpowers/specs/2026-10-17-pyscheduler-design.md`.

## Concepts

Every concept has a kid-friendly page with an everyday analogy and a
runnable snippet. Start at [docs/index.md](docs/index.md) for the learning
path:

scheduler, YAML, config files, templates, cron, calendars and run dates,
time zones and DST, dependencies, runs and states, retries and backoff,
pools and limits, the minder, clocks and launchers, group commit,
concurrency, recovery and catch-up, validation, operator actions,
forecast, notifiers, routing alerts, alerts, file watchers, the HTTP API,
the service and CLI, the web UI, live updates, graph layout, timelines,
remote agents, heartbeats and signed messages.

Build the docs site with:

```bash
uv run --with mkdocs-material mkdocs build --strict
```

## Roadmap

| Release | Contents |
|---------|----------|
| v0.1 | **Core engine**: YAML reader, config and validation, schedules, calendars, time zones, run dates, forecast, journalled store, the minder, local runs, dependencies, retries, pools, holds, catch-up, backfill, rerun, JSON HTTP API, `pysched` CLI |
| v0.2 (done) | **Alerts and file watchers**: alert rules (failed, never started, too long, too short, lost), routing through a pymq broker, notifiers (log, command, webhook, Slack, Telegram, email), file-watcher jobs |
| v0.3 (done) | **Web UI**: login and roles, job board, run detail with live log tail, dependency graph, timeline with forecast, operator actions, live updates over SSE |
| v0.4 (done) | **Remote agents**: `pysched-agent` workers over a pymq broker, heartbeats, lost-agent handling, remote log fetch, signed messages |

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run pyright
```

See [CONTRIBUTING.md](CONTRIBUTING.md).

<!-- series:start -->
## Related Projects

This project is one of a series that builds real systems "from scratch in Python" to teach how they work. See the [series home](https://robcox2910.github.io/) for the full story.

| Project | What it teaches | Repository | Docs | PyPI |
| --- | --- | --- | --- | --- |
| PyOS | Operating systems | [py-os](https://github.com/robcox2910/py-os) | [Docs](https://robcox2910.github.io/py-os/) | [fromscratch-pyos](https://pypi.org/project/fromscratch-pyos/) |
| Pebble | Compilers and programming languages | [pebble-lang](https://github.com/robcox2910/pebble-lang) | [Docs](https://robcox2910.github.io/pebble-lang/) | [fromscratch-pebble](https://pypi.org/project/fromscratch-pebble/) |
| PyDB | Relational databases | [pydb](https://github.com/robcox2910/pydb) | [Docs](https://robcox2910.github.io/pydb/) | [fromscratch-pydb](https://pypi.org/project/fromscratch-pydb/) |
| PyKV | Key-value stores | [pykv](https://github.com/robcox2910/pykv) | [Docs](https://robcox2910.github.io/pykv/) | [fromscratch-pykv](https://pypi.org/project/fromscratch-pykv/) |
| PyDocDB | Document databases | [pydoc-db](https://github.com/robcox2910/pydoc-db) | [Docs](https://robcox2910.github.io/pydoc-db/) | [fromscratch-pydocdb](https://pypi.org/project/fromscratch-pydocdb/) |
| PyGraphDB | Graph databases | [pygraphdb](https://github.com/robcox2910/pygraphdb) | [Docs](https://robcox2910.github.io/pygraphdb/) | [fromscratch-pygraphdb](https://pypi.org/project/fromscratch-pygraphdb/) |
| PyTSDB | Time-series databases | [pytsdb](https://github.com/robcox2910/pytsdb) | [Docs](https://robcox2910.github.io/pytsdb/) | [fromscratch-pytsdb](https://pypi.org/project/fromscratch-pytsdb/) |
| PyVecDB | Vector databases | [pyvecdb](https://github.com/robcox2910/pyvecdb) | [Docs](https://robcox2910.github.io/pyvecdb/) | [fromscratch-pyvecdb](https://pypi.org/project/fromscratch-pyvecdb/) |
| PyColDB | Column-family databases | [pycoldb](https://github.com/robcox2910/pycoldb) | [Docs](https://robcox2910.github.io/pycoldb/) | [fromscratch-pycoldb](https://pypi.org/project/fromscratch-pycoldb/) |
| PyCrypt | Cryptography | [pycrypt](https://github.com/robcox2910/pycrypt) | [Docs](https://robcox2910.github.io/pycrypt/) | [fromscratch-pycrypt](https://pypi.org/project/fromscratch-pycrypt/) |
| PyNet | Computer networking | [pynet](https://github.com/robcox2910/pynet) | [Docs](https://robcox2910.github.io/pynet/) | [fromscratch-pynet](https://pypi.org/project/fromscratch-pynet/) |
| PyWeb | HTTP web servers | [pyweb](https://github.com/robcox2910/pyweb) | [Docs](https://robcox2910.github.io/pyweb/) | [fromscratch-pyweb](https://pypi.org/project/fromscratch-pyweb/) |
| PyGit | Version control | [pygit](https://github.com/robcox2910/pygit) | [Docs](https://robcox2910.github.io/pygit/) | [fromscratch-pygit](https://pypi.org/project/fromscratch-pygit/) |
| PySearch | Search engines | [pysearch](https://github.com/robcox2910/pysearch) | [Docs](https://robcox2910.github.io/pysearch/) | [fromscratch-pysearch](https://pypi.org/project/fromscratch-pysearch/) |
| PyMQ | Message queues | [pymq](https://github.com/robcox2910/pymq) | [Docs](https://robcox2910.github.io/pymq/) | [fromscratch-pymq](https://pypi.org/project/fromscratch-pymq/) |
| PyLLM | Language models (the brain) | [pyllm](https://github.com/robcox2910/pyllm) | [Docs](https://robcox2910.github.io/pyllm/) | [fromscratch-pyllm](https://pypi.org/project/fromscratch-pyllm/) |
| **PyScheduler** | **Job scheduling** | [pyscheduler](https://github.com/robcox2910/pyscheduler) | [Docs](https://robcox2910.github.io/pyscheduler/) | [fromscratch-pyscheduler](https://pypi.org/project/fromscratch-pyscheduler/) |
| PyCPU | Computers from logic gates | [pycpu](https://github.com/robcox2910/pycpu) | [Docs](https://robcox2910.github.io/pycpu/) | [fromscratch-pycpu](https://pypi.org/project/fromscratch-pycpu/) |
| PyStack | Full-stack integration | [pystack](https://github.com/robcox2910/pystack) | [Docs](https://robcox2910.github.io/pystack/) | [fromscratch-pystack](https://pypi.org/project/fromscratch-pystack/) |
<!-- series:end -->

<!-- docs:start -->
## Documentation

Full docs (with kid-friendly explanations of every idea): https://robcox2910.github.io/pyscheduler/

## Install

[![PyPI](https://img.shields.io/pypi/v/fromscratch-pyscheduler)](https://pypi.org/project/fromscratch-pyscheduler/)

```bash
pip install fromscratch-pyscheduler
```

Or get the whole series at once: `pip install fromscratch-pystack`.
<!-- docs:end -->
