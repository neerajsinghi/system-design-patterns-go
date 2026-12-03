# Scenario: The Cache Takes Down the Database

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the cache stampede scenario. This is the script of the narrated video; [the main page](README.md) has the full incident write-up and the Go code.*

## One minute after the deploy
<!-- show: title -->
**Arjun:** Maya, I was on call for the catalogue deploy. We even ran a warm-up job that loaded all one thousand product pages into the cache, so the new servers would start hot. Everything was fine for exactly one minute. Then database connections spiked, queries timed out, and product pages started failing.

**Maya:** Exactly one minute? What's the cache TTL?

**Arjun:** Sixty seconds. And it happened again a minute later, and again after that, each time a bit smaller. The cache hit ratio dropped to almost zero during each spike, even though nothing had been evicted.

**Maya:** That pattern is a fingerprint. Periodic spikes exactly one TTL apart, starting one TTL after a deploy, almost always mean a cache stampede.

## Reading the symptoms
<!-- show: points -->
- Database spikes exactly one TTL apart, starting one TTL after deploy
- Cache hit ratio collapses during a spike with no evictions
- The same key is queried many times in the same second
- Errors linger for seconds after each spike
**Arjun:** Walk me through how you'd investigate it.

**Maya:** Start with the timing. Spikes one TTL apart tell you keys are expiring together. The hit ratio collapsing without evictions confirms it: entries aren't being pushed out, they're timing out. Then look at the database query log. If you see the same product queried many times within the same second, there's no coalescing.

**Arjun:** We did see that. Product forty-two queried five times in one second.

**Maya:** And the errors lingering for several seconds after each spike tell you failed loads aren't being cached, so those keys miss again on the next second.

## Root cause one: synchronised expiry
<!-- show: points -->
- The warm-up job wrote every key in the same second
- Same TTL means every key expires in the same second
- A thousand keys reload at once against three hundred queries a second
**Arjun:** So the warm-up job caused this? It was supposed to help.

**Maya:** It did help, for one minute. The problem is that it wrote every key in the same second, all with the same sixty second TTL. So every key expires in the same second. A thousand keys need reloading at once, against a database that can serve three hundred queries a second.

**Arjun:** Even without a warm-up job, wouldn't keys spread out naturally?

**Maya:** Only if they were written at random times. Any fixed TTL keeps keys written together in lockstep forever. The warm-up just made it perfectly synchronised.

## Root cause two: no coalescing
<!-- show: points -->
- Each product is read five times a second
- Under load a query takes about a second, so all five reads miss
- A thousand keys times five reads is five thousand queries
- Failed queries don't fill the cache, so the herd repeats
**Arjun:** But a thousand queries is only about three times capacity. Why did it hit five thousand?

**Maya:** That's the second problem compounding the first. Each product is read five times a second. Under load a query takes about a second, so while the first read's query is still running, the other four reads also miss and fire their own query. That's a herd per key. A thousand keys times five reads is five thousand queries in one second.

**Arjun:** And the database rejects most of them.

**Maya:** Right, and failed queries don't populate the cache. So the next second, every key that failed is still missing, and the herd repeats. That's why each spike decays over several seconds instead of clearing.

## The fix: refresh-ahead
<!-- show: points -->
- TTL jitter: up to ten per cent shorter, spreading expiry over six seconds
- Early refresh: one reader refreshes a hot key before it expires
- Request coalescing: concurrent misses share a single query
**Arjun:** So what's the fix? A longer TTL?

**Maya:** No, that just moves the spike. Any fixed TTL synchronises keys written together. The fix is the refresh-ahead pattern, which combines three defences. First, TTL jitter: each TTL is up to ten per cent shorter at random, so keys written together expire across a six second window, and drift further apart every cycle.

**Arjun:** And the other two?

**Maya:** Probabilistic early refresh, called X fetch. A hot key is refreshed by one reader shortly before it expires, so readers never wait on the database. And request coalescing: concurrent misses for one key share a single query. Five reads, one query.

**Arjun:** Doesn't early refresh mean more database queries overall?

**Maya:** Slightly more, since a hot key is reloaded a little before it would have expired. But it's one reader doing it, so it's one query per key per cycle, spread out in time, instead of a herd at the exact moment of expiry. That's a trade the database is happy to make.

## What the Go simulation shows
<!-- show: points -->
- Broken: busiest second 5,000 queries, 16 seconds over capacity
- Broken: about 49,000 reads waited and 39,000 failed
- Fixed: busiest second about 150 queries, never over capacity
- Fixed: zero reads waited on the database, zero failed
**Arjun:** How does the repo demonstrate this?

**Maya:** The scenario has a Broken function and a Fixed function, with identical traffic and an identical database that rejects anything past three hundred queries a second. Simulated time ticks one second at a time, and every product is read five times per tick. Broken uses a fixed TTL and no coalescing.

**Arjun:** How does a one-second tick model a slow query?

**Maya:** In the broken run, query results land at the end of the tick, which models a query taking a second under load. That's what lets every read in that second miss. The fixed run's reads are sequential, so coalescing has nothing to wait for, but with real concurrency it gives the same one query per key, and the refresh-ahead package's own tests check that.

**Arjun:** And the numbers?

**Maya:** Broken: the busiest second hits five thousand queries, sixteen seconds are over capacity, about forty-nine thousand reads wait on the database and about thirty-nine thousand fail. Fixed: the busiest second is about one hundred and fifty queries, never over capacity, and not a single read waits or fails. The test asserts exactly that invariant, and checks that the broken version breaks it.

## Follow-up questions
<!-- show: points -->
- Staggered warm-up helps once; jitter at write time helps every cycle
- If the database is already down, serve the stale value
- A key too hot even for one query needs an in-process cache
- Alert on periodic database load and hit ratio dips
**Arjun:** Couldn't we just stagger the TTLs in the warm-up job?

**Maya:** That helps the first cycle only. Jitter at write time keeps keys apart on every later cycle too, including after restarts. And if the database is already down when keys expire, serve the stale value instead of an error.

**Arjun:** And how do we catch this next time before customers do?

**Maya:** Alert on periodicity in database queries per second, on cache hit ratio dips, and on duplicate queries per key per second. For a key so hot that even one query per TTL per server is too much, add an in-process cache in front.

## What to remember
<!-- show: points -->
- Keys written together with a fixed TTL expire together
- Without coalescing, every reader of an expired key hits the database
- Jitter TTLs, refresh hot keys early, and coalesce misses
- A longer TTL only moves the spike
**Arjun:** So: the warm-up synchronised every key, missing coalescing turned each expiry into a herd, and failed loads kept the herd coming back.

**Maya:** That's the story. Jitter breaks the synchronisation, early refresh means hot keys rarely expire at all, and coalescing caps it at one query per key. Together, the database never notices the cache is turning over.
