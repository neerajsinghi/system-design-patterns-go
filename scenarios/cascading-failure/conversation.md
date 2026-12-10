# Scenario: One Slow Service Takes Down Every Product Page

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the cascading failure scenario. This is the script of the narrated video; [the main page](README.md) has the full incident write-up and the Go code.*

## A sticker took down the shop
<!-- show: title -->
**Arjun:** Maya, yesterday afternoon product pages started failing. Not a few, more than half of them. Catalog, pricing and inventory were green the whole time. The only thing wrong was one of four recommendations instances, answering in about three seconds instead of forty milliseconds.

**Maya:** Recommendations is the "you might also like" strip? The page can render without it?

**Arjun:** Exactly, it's optional. And an hour later a bad recommendations deploy made the whole service slow, and the shop was effectively offline for two minutes. How does a nice-to-have strip take down the entire product page?

**Maya:** That's a cascading failure. An optional dependency quietly became a hard one. Let's walk the evidence.

## The symptoms
<!-- show: points -->
- Product service workers 100 per cent busy, nearly all waiting on recs
- One bad instance out of four failed 55 per cent of pages
- Requests per page rose from 1.0 to 2.2, then 3.0
- The service kept working on requests the gateway had abandoned
**Arjun:** The first thing I saw was the worker pool pinned at a hundred per cent.

**Maya:** And what were those workers doing?

**Arjun:** Almost all of them were waiting on recommendations. That's what confused me. One bad instance is a quarter of recommendation calls, but fifty-five per cent of pages failed.

**Maya:** That gap is the clue. Failures far beyond the bad instance's share mean healthy requests are failing too, because they can't get a worker. And did requests per page change?

**Arjun:** They went from one to two point two, and then to three during the full outage.

**Maya:** That's the gateway retrying. More traffic arriving exactly when the service can handle less.

## Root cause: no timeouts, one shared pool
<!-- show: points -->
- No timeouts: a slow call holds its worker for as long as it takes
- Four hundred pages a second, a quarter taking three seconds, needs 300 workers
- The pool has 200, shared by every page
- Pages needing only core services queue behind recs and fail
**Maya:** Do the arithmetic. There's no timeout, so a call to the slow instance holds its worker for the full three seconds. At four hundred pages a second, a quarter of them taking three seconds needs about three hundred workers just for those calls.

**Arjun:** And the pool has two hundred.

**Maya:** One shared pool, with nothing reserved. Once every worker is waiting on recommendations, pages that only need catalog, pricing and inventory queue behind them and fail too. That's how one slow instance fails pages that were never going to touch it.

## Root cause: nothing stops the calls
<!-- show: points -->
- No circuit breaker: every page keeps calling a failing service
- Round robin keeps sending a quarter of traffic to the bad instance
- The gateway retries timeouts and 503s twice, immediately
- With no deadline, the service finished thirteen thousand abandoned requests
**Arjun:** And then it just kept going for minutes.

**Maya:** Because nothing stopped the calls. No breaker, so every page kept calling a recommendations service that had been failing for minutes. Round robin kept sending a quarter of traffic to the one bad instance. And the gateway retried every timeout twice.

**Arjun:** But the original requests were dead by then.

**Maya:** The gateway had given up on them, but the product service didn't know. It had no deadline, so it finished the original request anyway, about thirteen thousand times in this run, as well as handling the retry. That's pure wasted work at the worst possible moment.

## The fix: five patterns, five jobs
<!-- show: points -->
- Timeouts: propagate the 2 second budget, 150 milliseconds for recs
- Bulkhead: at most 40 of 200 workers inside a recs call at once
- Circuit breaker: opens after 20 failures in a row, probes every 5 seconds
- Outlier detection ejects the one slow instance; fallback shows popular items
**Arjun:** So what's the fix? Just add a timeout?

**Maya:** The timeout does most of the work. The gateway's two second budget is propagated, and each hop gets a slice: three hundred milliseconds for core dependencies, one hundred and fifty for recommendations. Queued requests whose deadline has passed are dropped, not started. Then a bulkhead: at most forty of the two hundred workers may be inside a recommendations call at once, so a meltdown still leaves one hundred and sixty for everything else.

**Arjun:** And the other three?

**Maya:** A circuit breaker around recommendations that opens after twenty consecutive failures and probes every five seconds. Outlier detection that ejects an instance after five consecutive errors, for thirty seconds, doubling on repeat. And a fallback, so a failed or skipped call renders "popular items". The page is degraded, not broken.

## Why the breaker stays closed in phase one
<!-- show: points -->
- Three of four instances are fine, so failures are never consecutive
- Tripping the breaker would punish the three good instances
- Per-instance problems need per-instance detection
- The breaker handles the whole service being slow
**Arjun:** Wait, why do we need both a breaker and outlier detection? Won't the breaker trip when one instance goes bad?

**Maya:** It doesn't, and it shouldn't. Three of the four instances are fine, so failures are never consecutive. The breaker sees a mostly healthy service, which is true. Tripping it would throw away the three good instances. Outlier detection is per instance: it ejects the slow one after five timeouts and leaves the rest in rotation.

**Arjun:** And in the second outage, when every instance is slow?

**Maya:** That's the breaker's job. Outlier detection can't help when the whole pool is bad, but the breaker opens and pages stop waiting on recommendations at all.

## What the Go simulation shows
<!-- show: points -->
- One slow instance: broken fails 55 per cent, fixed fails none
- All of recs slow: broken fails 99.8 per cent, fixed degrades every page
- Peak workers: 100 per cent broken, 36 per cent fixed
- Fixed p99 stays near 214 milliseconds; broken hits 4 seconds
**Arjun:** How does the repo show all of this?

**Maya:** It's a discrete-event simulation on a simulated clock: five minutes of traffic at four hundred pages a second, run in well under a second. Every latency is drawn from a generator seeded by page, attempt and dependency, so both designs see identical traffic. All five patterns are the real packages from the repo.

**Arjun:** And the results?

**Maya:** With one slow instance, broken fails fifty-five per cent of pages, fixed fails none. With all of recommendations slow, broken fails ninety-nine point eight per cent, and fixed serves every page, all with the popular items fallback. Workers peak at a hundred per cent in broken and thirty-six in fixed. Worst-phase availability goes from under a fifth of one per cent to a hundred.

## The costs of the fix
<!-- show: points -->
- 1.1 per cent of pages degraded even when healthy: the 150 ms timeout
- Recovery is 13 per cent degraded until the breaker's next probe
- Degraded pages must be counted, alerted on and tested
**Arjun:** Is there a catch? Nothing is free.

**Maya:** Two honest costs. Fixed degrades about one per cent of pages even in the healthy baseline, because one per cent of recommendation calls take two to four hundred milliseconds, past the one hundred and fifty timeout. That's a deliberate trade: a slightly worse strip for a faster page. And after recovery, thirteen per cent of pages stay degraded until the breaker's next probe, up to five seconds later.

**Arjun:** And the gateway retries?

**Maya:** In the fixed run they never fire, because the product service always answers in time. The dangerous combination was retries plus a service with no deadline. Still, the gateway should retry within a budget. And ask the business whether the degraded mode is acceptable, then count those pages separately and alert on them.

## What to remember
<!-- show: points -->
- A slow dependency is worse than a dead one: it holds your workers
- Timeouts and deadline propagation cap how long a worker can be held
- Bulkheads keep optional work from starving required work
- Breakers for whole-service failure, outlier detection for one instance
**Arjun:** So: a slow optional call with no timeout ate the shared pool, retries piled on, and nothing ever stopped calling the bad service.

**Maya:** That's the cascade. Timeouts bound the damage per call, the bulkhead bounds it per dependency, outlier detection removes a bad instance, the breaker removes a bad service, and the fallback means the customer still gets a page.
