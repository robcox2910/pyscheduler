---
title: "Build your own job scheduler in Python, step by step"
description: "A hands-on tutorial: build a tiny job scheduler in about 100 lines of plain Python, with a pretend clock, a heap of bells, repeating jobs, dependencies and retries that wait longer each time."
---

# Build your own job scheduler, step by step

In this tutorial you'll write a tiny job scheduler from nothing, in about
100 lines of plain Python. There are no libraries and nothing to install.
You need Python 3.10 or newer and a text editor.

Think of the school timetable from the [home page](index.md). The bell
rings at nine and maths starts. Some lessons happen every day. The science
lab can't begin until the kit is set out. Your scheduler will do the same
for jobs: start each one when its bell rings, start it again the next day
if it repeats, hold a job back until the jobs it waits for have
finished, and try again after a short wait when a job fails.

A real scheduler watches a real clock. Yours uses a pretend clock that
counts minutes and jumps straight from one bell to the next, so a whole
day runs in a blink and the program prints exactly the same thing every
time. PyScheduler's own tests use a practice clock for the same reason.
PyScheduler, the full project these docs describe, is the grown-up version
of what you're about to write.

Make a new file called `tiny_scheduler.py` and build it up as you go.

## Step 1: A Clock and a Job

Your clock is just a whole number: the minutes since midnight on day 1.
So 540 is 9:00 on day 1, and 1,440 (24 times 60) is midnight at the start
of day 2. A program finds numbers like these easy to add up, but people would
rather read "day 1 09:00", so a small function turns one into the
other.

A job needs a name and a few facts about how it runs. `at` is the minute
of its first run. A job with no `at` doesn't have a bell of its own; it
starts when the jobs it waits for (its `after` list) have all worked.
`every` is how many minutes until it runs again. The last three settings
are for when things go wrong, and you'll use them in Step 4.

```python
import heapq

MINUTES_PER_DAY = 24 * 60


def clock(minute):
    """Turn a minute count into a timetable time like 'day 1 09:00'."""
    day, minute = divmod(minute, MINUTES_PER_DAY)
    return f"day {day + 1} {minute // 60:02d}:{minute % 60:02d}"


class Job:
    """One job on the timetable: when it runs, what it waits for, and how it copes with failure."""

    def __init__(self, name, at=None, every=None, after=(), retries=0, delay=1, fails=0):
        self.name = name
        self.at = at  # the minute of its first run, or None if it only follows other jobs
        self.every = every  # minutes between runs, or None to run just once
        self.after = list(after)  # jobs that must work before this one starts
        self.retries = retries  # how many more tries it gets after a failure
        self.delay = delay  # minutes to wait before the first retry
        self.fails = fails  # pretend trouble: this many of its first attempts fail
        self.attempts = 0
        self.waiting_for = set(self.after)
```

`divmod` divides and gives you back two answers at once: how many whole
days, and the minutes left over. The `:02d` adds a leading zero, so nine
o'clock shows as `09`.

Try it:

```python
print(clock(9 * 60))
print(clock(MINUTES_PER_DAY + 13 * 60 + 30))
bake = Job("bake", at=6 * 60, every=MINUTES_PER_DAY)
print(bake.name, "first runs at", clock(bake.at), "then every", bake.every, "minutes")
```

```text
day 1 09:00
day 2 13:30
bake first runs at day 1 06:00 then every 1440 minutes
```

## Step 2: Bells in a Heap

The scheduler keeps a pile of bells, one for each job attempt that's
coming up. Each time, it needs the bell that rings soonest. You could
sort the whole pile every time a bell is added, but there's a neater
tool for this called a heap. A heap is a list kept in a special order so
the smallest item is always at the front, and adding or removing an item
only takes a few swaps. Python's `heapq` module does the work for you.
PyScheduler's engine keeps every job's next firing in a heap too.

Each bell is a tuple: `(minute, ticket, job name, attempt)`. Python
compares tuples one item at a time, so the earliest minute comes out
first. When two bells share a minute, the ticket decides. Tickets count
up as bells are set, so two bells for 9:00 ring in the order you set
them, every run. The ticket also stops Python from ever having to
compare two job names.

```python
class Scheduler:
    """A tiny job scheduler on a pretend clock: bells in a heap, followers and retries."""

    def __init__(self):
        self.jobs = {}  # job name -> Job
        self.bells = []  # a heap of (minute, ticket, job name, attempt), earliest on top
        self.tickets = 0  # counts up, so bells for the same minute ring in the order they were set
        self.now = 0

    def ring_at(self, minute, name, attempt=1):
        """Set a bell to start an attempt of a job at a given minute."""
        heapq.heappush(self.bells, (minute, self.tickets, name, attempt))
        self.tickets += 1

    def due_bells(self, end):
        """Pop each bell that rings by the minute `end`, earliest first, moving the clock along."""
        while self.bells and self.bells[0][0] <= end:
            minute, _, name, attempt = heapq.heappop(self.bells)
            self.now = minute
            yield name, attempt
        self.now = end
```

`due_bells` is the pretend clock: it jumps `now` straight to the next
bell and hands that bell back with `yield`.
Because the `while` loop looks at the front of the heap again each time
round, a new bell set while another is ringing still gets its turn, as
long as it's due by `end`. Once nothing else is due, the clock moves on
to `end`.

Try it:

```python
school = Scheduler()
school.ring_at(12 * 60, "lunch")
school.ring_at(9 * 60, "register")
school.ring_at(9 * 60, "maths")
school.ring_at(26 * 60, "tomorrow's register")
for name, attempt in school.due_bells(MINUTES_PER_DAY - 1):
    print(clock(school.now), name)
print("still to ring:", [bell[2] for bell in school.bells])
```

```text
day 1 09:00 register
day 1 09:00 maths
day 1 12:00 lunch
still to ring: ["tomorrow's register"]
```

Lunch was set first but rang last, and the register beat maths because
its bell was set first. Tomorrow's bell is still waiting.

## Step 3: Who Waits for Whom

You can't ice a cake before it's baked. So the `ice` job says it comes
`after` `bake`, and it waits until baking has worked.

Three methods handle this. `add` puts a job on the timetable and sets its
first bell, if it has one. `order` works out a safe order to run the
jobs in. It picks every job with nothing to wait for, crosses those jobs
off everyone else's list, and repeats. This is called a topological
sort. If it ever gets stuck with jobs left over, those jobs are waiting
for each other in a loop (or for a job that isn't on the timetable), and
they could never start. It's much better to find that out before the day
begins.

`wake_followers` is what happens when a job works. Every job that was
waiting for it crosses it off its `waiting_for` set. A job with nothing
left to wait for gets a bell for right now, and its set is filled up
again, ready for the next time.

<!-- fmt:off -->
```python
    def add(self, job):
        """Put a job on the timetable, setting its first bell if it has a start time."""
        self.jobs[job.name] = job
        if job.at is not None:
            self.ring_at(job.at, job.name)

    def order(self):
        """Return the job names in an order where every job comes after the ones it waits for."""
        needs = {name: set(job.after) for name, job in self.jobs.items()}
        ordered = []
        while needs:
            ready = sorted(name for name, waiting in needs.items() if not waiting)
            if not ready:
                raise ValueError(f"these jobs can never start: {sorted(needs)}")
            for name in ready:
                ordered.append(name)
                del needs[name]
            for waiting in needs.values():
                waiting.difference_update(ready)
        return ordered

    def wake_followers(self, name):
        """Tell the jobs waiting for `name` that it worked, and start any that are ready."""
        for follower in self.jobs.values():
            if name in follower.waiting_for:
                follower.waiting_for.discard(name)
                if not follower.waiting_for:
                    follower.waiting_for = set(follower.after)
                    self.ring_at(self.now, follower.name)
```
<!-- fmt:on -->

Here the icing needs the cake and the cream, and the box needs the
icing. You can add the jobs in any order you like:

```python
bakery = Scheduler()
bakery.add(Job("box", after=["ice"]))
bakery.add(Job("ice", after=["bake", "whip-cream"]))
bakery.add(Job("bake", at=6 * 60))
bakery.add(Job("whip-cream", at=6 * 60))
print(bakery.order())
for name, attempt in bakery.due_bells(6 * 60):
    print(clock(bakery.now), name)
    bakery.wake_followers(name)  # pretend every job works
```

```text
['bake', 'whip-cream', 'ice', 'box']
day 1 06:00 bake
day 1 06:00 whip-cream
day 1 06:00 ice
day 1 06:00 box
```

When `bake` rang, `ice` crossed it off but still needed the cream. Once
`whip-cream` had rung too, `ice` got a bell for the same minute, and so
did `box` after it.

And here's a muddle where two jobs wait for each other:

```python
muddle = Scheduler()
muddle.add(Job("chicken", after=["egg"]))
muddle.add(Job("egg", after=["chicken"]))
muddle.add(Job("breakfast", at=8 * 60))
try:
    muddle.order()
except ValueError as error:
    print(error)
```

```text
these jobs can never start: ['chicken', 'egg']
```

Breakfast isn't in the list because it waits for nothing, but the
chicken and the egg would wait for each other forever.

## Step 4: Knock Again, and Wait a Bit Longer

Jobs sometimes fail, perhaps because a website is busy or a file hasn't
arrived yet. Often the same job works if you try again a little later.

Your jobs don't do real work, so `try_once` pretends: the first `fails`
attempts go wrong and every attempt after that works. That keeps the
output the same every time you run it.

`retry_wait` says how long to wait before the next try. It's like
knocking on a friend's door. If nobody answers you wait a minute and
knock again, then two minutes, then four, and after a few goes you give
up. Each wait is twice the one before, which gives a busy computer some
room to recover. Once a job is
out of retries, `retry_wait` returns `None`. Add these two to `Job`:

<!-- fmt:off -->
```python
    def try_once(self):
        """Pretend to do the job's work, and return True if it worked."""
        self.attempts += 1
        return self.attempts > self.fails

    def retry_wait(self, attempt):
        """Return the minutes to wait after a failed attempt, or None if it's out of tries."""
        if attempt > self.retries:
            return None
        return self.delay * 2 ** (attempt - 1)
```
<!-- fmt:on -->

Try it on a door that nobody's going to open:

```python
door = Job("knock", retries=3, delay=1, fails=10)
attempt = 1
while not door.try_once():
    wait = door.retry_wait(attempt)
    if wait is None:
        print("attempt", attempt, "failed: go home and tell someone")
        break
    print("attempt", attempt, f"failed: wait {wait} min and knock again")
    attempt += 1
```

```text
attempt 1 failed: wait 1 min and knock again
attempt 2 failed: wait 2 min and knock again
attempt 3 failed: wait 4 min and knock again
attempt 4 failed: go home and tell someone
```

Three retries means four attempts in all: the first try, then three
more.

## Step 5: Ring the Bells

Now put it all together. `run` handles one bell. If it's the first
attempt of a repeating job, it sets tomorrow's bell straight away, so
the timetable keeps going even if today's run fails. Then it tries the
job. If the job works, its followers are told. If it fails, it gets a
retry bell, or it gives up.

`run_until` is the main loop. It takes each due bell from the heap and
runs it.

<!-- fmt:off -->
```python
    def run(self, name, attempt):
        """Run one attempt of a job, then set its next bell, a retry, or its followers going."""
        job = self.jobs[name]
        if attempt == 1 and job.every is not None:
            self.ring_at(self.now + job.every, name)
        if job.try_once():
            print(clock(self.now), name, "worked on attempt", attempt)
            self.wake_followers(name)
            return
        wait = job.retry_wait(attempt)
        if wait is None:
            print(clock(self.now), name, "failed on attempt", attempt, "and gives up")
        else:
            print(clock(self.now), name, "failed on attempt", attempt, f"(retry in {wait} min)")
            self.ring_at(self.now + wait, name, attempt + 1)

    def run_until(self, end):
        """Ring every bell up to the minute `end`, running each job as it comes due."""
        for name, attempt in self.due_bells(end):
            self.run(name, attempt)
```
<!-- fmt:on -->

Try two days of baking, with an egg run that goes wrong the first time:

```python
bakery = Scheduler()
bakery.add(Job("bake", at=6 * 60, every=MINUTES_PER_DAY))
bakery.add(Job("ice", after=["bake"]))
bakery.add(Job("fetch-eggs", at=5 * 60, retries=2, delay=15, fails=1))
bakery.run_until(2 * MINUTES_PER_DAY - 1)
```

```text
day 1 05:00 fetch-eggs failed on attempt 1 (retry in 15 min)
day 1 05:15 fetch-eggs worked on attempt 2
day 1 06:00 bake worked on attempt 1
day 1 06:00 ice worked on attempt 1
day 2 06:00 bake worked on attempt 1
day 2 06:00 ice worked on attempt 1
```

The eggs only had to be fetched once, so there's no egg run on day 2.
Baking repeats every day, and the icing follows it each time.

## The Whole Program

Here's everything together, with a demo at the bottom. Save it as
`tiny_scheduler.py` and run `python tiny_scheduler.py`:

<!-- tutorial:program:start -->
```python
import heapq

MINUTES_PER_DAY = 24 * 60


def clock(minute):
    """Turn a minute count into a timetable time like 'day 1 09:00'."""
    day, minute = divmod(minute, MINUTES_PER_DAY)
    return f"day {day + 1} {minute // 60:02d}:{minute % 60:02d}"


class Job:
    """One job on the timetable: when it runs, what it waits for, and how it copes with failure."""

    def __init__(self, name, at=None, every=None, after=(), retries=0, delay=1, fails=0):
        self.name = name
        self.at = at  # the minute of its first run, or None if it only follows other jobs
        self.every = every  # minutes between runs, or None to run just once
        self.after = list(after)  # jobs that must work before this one starts
        self.retries = retries  # how many more tries it gets after a failure
        self.delay = delay  # minutes to wait before the first retry
        self.fails = fails  # pretend trouble: this many of its first attempts fail
        self.attempts = 0
        self.waiting_for = set(self.after)

    def try_once(self):
        """Pretend to do the job's work, and return True if it worked."""
        self.attempts += 1
        return self.attempts > self.fails

    def retry_wait(self, attempt):
        """Return the minutes to wait after a failed attempt, or None if it's out of tries."""
        if attempt > self.retries:
            return None
        return self.delay * 2 ** (attempt - 1)


class Scheduler:
    """A tiny job scheduler on a pretend clock: bells in a heap, followers and retries."""

    def __init__(self):
        self.jobs = {}  # job name -> Job
        self.bells = []  # a heap of (minute, ticket, job name, attempt), earliest on top
        self.tickets = 0  # counts up, so bells for the same minute ring in the order they were set
        self.now = 0

    def ring_at(self, minute, name, attempt=1):
        """Set a bell to start an attempt of a job at a given minute."""
        heapq.heappush(self.bells, (minute, self.tickets, name, attempt))
        self.tickets += 1

    def due_bells(self, end):
        """Pop each bell that rings by the minute `end`, earliest first, moving the clock along."""
        while self.bells and self.bells[0][0] <= end:
            minute, _, name, attempt = heapq.heappop(self.bells)
            self.now = minute
            yield name, attempt
        self.now = end

    def add(self, job):
        """Put a job on the timetable, setting its first bell if it has a start time."""
        self.jobs[job.name] = job
        if job.at is not None:
            self.ring_at(job.at, job.name)

    def order(self):
        """Return the job names in an order where every job comes after the ones it waits for."""
        needs = {name: set(job.after) for name, job in self.jobs.items()}
        ordered = []
        while needs:
            ready = sorted(name for name, waiting in needs.items() if not waiting)
            if not ready:
                raise ValueError(f"these jobs can never start: {sorted(needs)}")
            for name in ready:
                ordered.append(name)
                del needs[name]
            for waiting in needs.values():
                waiting.difference_update(ready)
        return ordered

    def wake_followers(self, name):
        """Tell the jobs waiting for `name` that it worked, and start any that are ready."""
        for follower in self.jobs.values():
            if name in follower.waiting_for:
                follower.waiting_for.discard(name)
                if not follower.waiting_for:
                    follower.waiting_for = set(follower.after)
                    self.ring_at(self.now, follower.name)

    def run(self, name, attempt):
        """Run one attempt of a job, then set its next bell, a retry, or its followers going."""
        job = self.jobs[name]
        if attempt == 1 and job.every is not None:
            self.ring_at(self.now + job.every, name)
        if job.try_once():
            print(clock(self.now), name, "worked on attempt", attempt)
            self.wake_followers(name)
            return
        wait = job.retry_wait(attempt)
        if wait is None:
            print(clock(self.now), name, "failed on attempt", attempt, "and gives up")
        else:
            print(clock(self.now), name, "failed on attempt", attempt, f"(retry in {wait} min)")
            self.ring_at(self.now + wait, name, attempt + 1)

    def run_until(self, end):
        """Ring every bell up to the minute `end`, running each job as it comes due."""
        for name, attempt in self.due_bells(end):
            self.run(name, attempt)


if __name__ == "__main__":
    bakery = Scheduler()
    bakery.add(Job("deliver", after=["ice", "check-orders"]))
    bakery.add(Job("ice", after=["bake"]))
    bakery.add(Job("bake", at=6 * 60, every=MINUTES_PER_DAY))
    bakery.add(Job("check-orders", at=6 * 60, every=MINUTES_PER_DAY, retries=2, delay=5, fails=1))
    bakery.add(Job("phone-miller", at=7 * 60, retries=2, delay=10, fails=9))
    bakery.add(Job("restock", after=["phone-miller"]))
    print("order:", bakery.order())
    bakery.run_until(2 * MINUTES_PER_DAY - 1)
    print("restock is still waiting for", sorted(bakery.jobs["restock"].waiting_for))
```
<!-- tutorial:program:end -->

<!-- tutorial:output:start -->
```text
order: ['bake', 'check-orders', 'phone-miller', 'ice', 'restock', 'deliver']
day 1 06:00 bake worked on attempt 1
day 1 06:00 check-orders failed on attempt 1 (retry in 5 min)
day 1 06:00 ice worked on attempt 1
day 1 06:05 check-orders worked on attempt 2
day 1 06:05 deliver worked on attempt 1
day 1 07:00 phone-miller failed on attempt 1 (retry in 10 min)
day 1 07:10 phone-miller failed on attempt 2 (retry in 20 min)
day 1 07:30 phone-miller failed on attempt 3 and gives up
day 2 06:00 bake worked on attempt 1
day 2 06:00 check-orders worked on attempt 1
day 2 06:00 ice worked on attempt 1
day 2 06:00 deliver worked on attempt 1
restock is still waiting for ['phone-miller']
```
<!-- tutorial:output:end -->

On day 1 the order check failed at 06:00, so delivery waited even though
the icing was done. Five minutes later the retry worked and the van went
out. The miller never answered the phone: after waits of 10 and then 20
minutes the scheduler gave up, and `restock`, which needed that call,
never started. On day 2 everything worked first time, and because
`bake` and `check-orders` repeat, the whole chain ran again by itself.

## Make It Better

Your scheduler works, but real ones have a lot more to think about. Here
are some things to try, with the PyScheduler pages that show how it does
them:

- Ring bells with real dates and times. Instead of "every 1440 minutes",
  write "at 9:00 on weekdays" with a five-dial cron expression. See
  [cron expressions](concepts/cron.md), then
  [calendars and run dates](concepts/calendars-and-run-dates.md) for bank
  holidays and working out which business day a run is for.
- Say what should happen when an upstream job fails. Your `restock` just
  waits forever. PyScheduler marks it `blocked`, and a job can also wait
  for a failure (a clean-up job for bad days) or for any ending at all.
  See [dependencies](concepts/dependencies.md) and
  [runs and states](concepts/runs-and-states.md).
- Stop the waits growing forever with a `max_delay`, and stop a job that
  runs too long with a `timeout`. See
  [retries and backoff](concepts/retries-and-backoff.md).
- Only let a few jobs run at once, with smaller limits for scarce things
  like a database. See [pools and limits](concepts/pools-and-limits.md).
- Run real commands without the loop stopping to wait for each one. See
  [the minder](concepts/the-minder.md) and
  [concurrency](concepts/concurrency.md).
- Write everything down before acting, so a crash loses nothing and the
  scheduler can catch up on what it missed. See
  [recovery and catch-up](concepts/recovery-and-catch-up.md).
- Catch loops and other mistakes in the whole config before anything
  runs. See [validation](concepts/validation.md).
- Swap your pretend clock for a real one without changing the rest of
  the engine. See [clocks and launchers](concepts/clocks-and-launchers.md).

Or install PyScheduler and compare it with yours:
`pip install fromscratch-pyscheduler`.

<!-- series:next-tutorial:start -->
## What's Next

Want to go deeper? The [PyScheduler docs](index.md) explain every idea from this tutorial in more detail and show what the full project can do.

Next tutorial: [PyCPU](https://robcox2910.github.io/pycpu/tutorial/): you'll build a tiny 16-bit CPU that runs instructions stored as numbers, and an assembler that turns words into them.

Or pick any other tutorial from the [Build It Yourself](https://robcox2910.github.io/tutorials/) page. Each one stands on its own, so you can start wherever you like.
<!-- series:next-tutorial:end -->
