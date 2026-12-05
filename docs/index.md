---
title: "Build your own job scheduler in Python"
description: "How a job scheduler works, built from scratch in Python: cron schedules, business calendars, dependencies, retries, pools, crash recovery, an HTTP API, alerts, remote agents and a web UI, explained simply."
---

# PyScheduler: Build Your Own Job Scheduler in Python

A school runs on a timetable. Maths is at nine, lunch is at twelve, and
the science lab can only start once the teacher has set out the kit. The
bell rings on time whether or not anyone is looking at a clock.

A **job scheduler** is a timetable for computer jobs. It knows *what* to
run, *when* to run it, *what must finish first*, and *who to tell* when
something goes wrong.

## What You'll Learn

- How a scheduler decides when a job is due, with cron schedules, business
  calendars and time zones, even on the nights the clocks change.
- How jobs wait for each other, retry after a failure and share a limited
  number of slots.
- How a scheduler writes everything down first, so it can crash, restart
  and carry on without losing a run.
- How one event loop looks after 200 running jobs at once without falling behind.
- How people control it: a command line, an HTTP API with tokens, alerts
  and a web page.
- How jobs can run on other computers, with signed messages and heartbeats.

## Where to Start

1. Build one yourself first: the [step-by-step tutorial](tutorial.md) has
   you write a tiny job scheduler, with repeating jobs, dependencies and
   retries on a pretend clock, in about 100 lines of plain Python.
2. Then read [The Scheduler Engine](concepts/scheduler.md) to see what
   PyScheduler's engine does all day.
3. After that, follow the [Learning Path](#learning-path) (the same order
   as the menu).

## Install

You need Python 3.14 or newer, on macOS or Linux (it doesn't run on Windows).
Install it with pip, Python's tool for installing packages, which comes
with Python:

```bash
pip install fromscratch-pyscheduler
```

Then type `pysched --help` in a terminal to see every command, or try the
example below.

Or get the whole series at once with `pip install fromscratch-pystack`.
To read the code or run the tests, clone it from
[GitHub](https://github.com/robcox2910/pyscheduler) and install
[uv](https://docs.astral.sh/uv/getting-started/installation/), then run
`uv sync --all-extras` and `uv run pytest`.

## How It Is Built

PyScheduler is a small, from-scratch scheduler in the style of Autosys
and Control-M (two job schedulers that large companies use), built to be
read and learned from. It runs on our own
libraries: [pynet](https://github.com/robcox2910/pynet) (event loop and
processes), [pyweb](https://github.com/robcox2910/pyweb) (the HTTP API),
[pydb](https://github.com/robcox2910/pydb) (the journalled store) and
[pymq](https://github.com/robcox2910/pymq) (the message broker that
carries alerts and talks to remote agents).

## Try It

The repository has a small nightly ETL chain in `examples/etl.yaml`. ETL
stands for extract, transform, load: fetch some data, tidy it up, then
save it somewhere. The example has a calendar, a pool, a flaky job that
is retried, an on-failure clean-up and `previous_business_day` run dates
(each of these has its own page below). After installing PyScheduler
(see [Install](#install) above), get a copy of the repository from
[GitHub](https://github.com/robcox2910/pyscheduler) and run these from
its top folder. `serve` keeps running, so type the commands after it in
a second terminal window:

```text
pysched validate examples/etl.yaml
pysched serve examples/etl.yaml        # leave this running
pysched trigger extract --run-date 2026-10-16
pysched trigger fetch-rates --run-date 2026-10-16
pysched status --date 2026-10-16
```

Or, without starting anything, ask what the example would do:

```python
from pathlib import Path

from pyscheduler.config import load_config

config = load_config(Path("examples/etl.yaml"), env={})
for name, job in config.jobs.items():
    print(name, [dep.job for dep in job.depends_on])
# extract []
# fetch-rates []
# transform ['extract']
# load ['transform', 'fetch-rates']
# cleanup ['load']
```

## Learning Path

Read these in order; each page starts with an everyday picture and ends
with something you can run.

1. [The Scheduler Engine (The School Timetable)](concepts/scheduler.md): What the engine does all day: ring the bell, check, start, write down.
2. [YAML (A Recipe Card With Indents)](concepts/yaml.md): How config files are written and read.
3. [Config Files (The Recipe Book)](concepts/config.md): Turning the YAML into a checked, read-only config.
4. [Templates and Values (Form Letters and Labels)](concepts/templates.md): `{run_date}` placeholders and `${SECRET}` variables.
5. [Cron Expressions (The Alarm Clock With Many Dials)](concepts/cron.md): When a job fires.
6. [Calendars and Run Dates (School Days and Homework)](concepts/calendars-and-run-dates.md): Business days, holidays and which day a run is for.
7. [Time Zones and DST (The Clocks Change, and the Alarm Still Rings Once)](concepts/time-zones-and-dst.md): Firing exactly once when the clocks change.
8. [Dependencies (You Can't Ice the Cake Before It's Baked)](concepts/dependencies.md): Waiting for other jobs, and on-failure clean-ups.
9. [Runs and States (The Traffic Lights of a Run)](concepts/runs-and-states.md): Queued, running, succeeded, failed, blocked...
10. [Retries and Backoff (Knock Again, but Wait a Bit Longer Each Time)](concepts/retries-and-backoff.md): Trying again after a failure.
11. [Pools and Limits (Only Two Kids on the Trampoline)](concepts/pools-and-limits.md): How many jobs may run at once.
12. [The Minder (A Babysitter Who Writes a Note When the Job's Done)](concepts/the-minder.md): The small program that runs each attempt.
13. [Clocks and Launchers (A Practice Clock and a Starting Whistle)](concepts/clocks-and-launchers.md): Real and fake clocks; how attempts are started.
14. [Group Commit (One Trip to the Post Box for Many Letters)](concepts/group-commit.md): Saving many changes in one trip to the disk.
15. [Concurrency (One Waiter, Two Hundred Tables)](concepts/concurrency.md): Proving 200 jobs started together finish fast without the loop stalling.
16. [Recovery and Catch-Up (Waking Up After a Nap and Reading the Babysitter's Notes)](concepts/recovery-and-catch-up.md): Restarting after a crash without losing a run.
17. [Validation (The Teacher Who Checks Your Work Before the Test)](concepts/validation.md): Every mistake in a config, found before it runs.
18. [Operator Actions (The Train Controller's Desk)](concepts/operator-actions.md): Hold, kill, rerun, force and friends.
19. [Forecast (The Weather Report for Jobs)](concepts/forecast.md): What will run tomorrow, worked out in advance.
20. [The HTTP API (The Front Desk With Wristbands)](concepts/http-api.md): Talking to the scheduler over HTTP, with tokens.
21. [The Service and the CLI (Opening the Shop and the Remote Control)](concepts/the-service-and-cli.md): `pysched serve` and the `pysched` commands.
22. [Notifiers (The Ways to Reach Someone)](concepts/notifiers.md): Log lines, commands and messages that carry an alert to a person.
23. [Routing Alerts (The Post Office With a Pigeonhole per Notifier)](concepts/routing-alerts.md): Topics, `*` and `#`, retries, dead letters and replay.
24. [Alerts (The Smoke Alarm and the Teacher Who Notices You Never Arrived)](concepts/alerts.md): Every alert kind, `must_start_by`, `max_runtime`, `min_runtime`, dedupe and a job's `alerts:`.
25. [File Watchers (Waiting at the Letterbox Until the Parcel Stops Rustling)](concepts/file-watchers.md): Waiting for a file to arrive and sit still, `{files}`, give-up, and why no slot is used.
26. [The Web UI (The School Noticeboard)](concepts/web-ui.md): The board, run pages, roles and the seeded demo.
27. [Remote Agents (The Delivery Drivers)](concepts/remote-agents.md): `pysched-agent` workers, `agent` and `agent_tags`, lost attempts, remote logs and the two-agent demo.
28. [Heartbeats (The Walkie-Talkie Check-In)](concepts/heartbeats.md): How the scheduler knows an agent is still there: `agent_grace` and `lost_after`.
29. [Signed Messages (The Wax Seal and the Date Stamp)](concepts/signed-messages.md): HMAC seals, fresh dates, one-time nonces, and what the broker still leaves open.
30. [Live Updates (The Radio With Numbered Messages)](concepts/live-updates.md): Server-sent events with ids, replay and reset, and the live log tail.
31. [Graph Layout (The Seating Plan)](concepts/graph-layout.md): Layers, barycentres and dashed cross-date edges.
32. [Timelines (The Train Timetable With Ghost Trains)](concepts/timelines.md): Lanes, bars, ghost bars and the day the clocks change.

This project is part of the [From scratch in Python](https://robcox2910.github.io/) series.
