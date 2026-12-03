# Refresh-Ahead

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the refresh-ahead pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The spike every sixty seconds
<!-- show: title -->
**Arjun:** Maya, after every deploy our database graph has a strange spike, exactly one minute later, and then again every minute after that. The cache TTL is sixty seconds. Coincidence?

**Maya:** Not at all. A TTL cache has a cliff. The moment an entry expires, the next reader pays the full database latency and the database gets a burst of work. Your deploy warmed thousands of keys in the same second with the same TTL, so they all expire together, every TTL, forever.

**Arjun:** And we also see p99 latency jump on the home page every minute, even though we coalesce misses.

**Maya:** That's the second cliff, a hot key. Cache-aside coalescing turns a hundred misses into one load, but all hundred readers still wait for that load. So you need two fixes: make keys not share a cliff, and refresh hot keys before they fall off it.

## Trick one: TTL jitter
<!-- show: points -->
- Shorten each TTL by a random fraction, for example up to ten per cent
- Keys written together now expire across a window
- The window widens further on every cycle
- Jitter only shortens, so the configured TTL stays the staleness bound
**Maya:** The first fix is a one-liner. When you store an entry, shorten its TTL by a random fraction, say up to ten per cent. Keys warmed together now expire across a six second window instead of one second, and the spread keeps widening on later cycles.

**Arjun:** Why only shorten? Why not plus or minus?

**Maya:** Because then your configured TTL is still the hard bound on staleness. Nobody ever sees data older than sixty seconds. You can use jitter almost always, since synchronised expiry is the default outcome of every restart and bulk warm-up.

## Trick two: roll a die on every hit
<!-- show: diagram 1 -->
**Maya:** The diagram shows the whole read path. On a get, if the entry is missing or expired, check whether a load is already in flight. If yes, wait for it. If no, load from the database and store it with a jittered TTL.

**Arjun:** That's the normal cache-aside part. What's on the right?

**Maya:** The fresh hit path. Every reader rolls a die, the XFetch test. Take now, subtract delta times beta times the natural log of a random number, and compare with the expiry. Delta is how long the value took to compute last time, and beta tunes eagerness. If the test fails, return the cached value. If it passes, that one reader reloads now, stores, and returns the new value.

**Arjun:** And the dotted line?

**Maya:** If that early reload fails, the reader just returns the cached value. The entry isn't stale yet, so there's no harm.

## Why the formula works
<!-- show: points -->
- Minus log of a random number is exponentially distributed
- Refresh chance is tiny far from expiry, rising near it
- Expensive values start refreshing earlier
- Only one early refresh per key at a time
**Arjun:** Explain the log part. Why not just refresh at ninety per cent of the TTL?

**Maya:** A fixed threshold would bring back synchronisation. Minus the log of a random number is exponentially distributed, so the chance of refreshing is tiny far from expiry and climbs smoothly as expiry approaches. Multiplying by delta means slow-to-compute values start earlier. A paper at VLDB in twenty fifteen proved this rule optimal for stampede prevention.

**Arjun:** But a hot key with thousands of readers would roll the die thousands of times near expiry.

**Maya:** That's why the code only runs the test if no load for that key is already in flight. A hot key gets one early refresh, not hundreds. No locks, no background threads, no coordination between servers.

## What the Go demo does
<!-- show: points -->
- A thousand keys, sixty second TTL, each read once a second
- Fixed TTL: worst second has one thousand loads
- Jitter: worst second about one hundred and seventy
- Jitter plus XFetch: four waiting reads instead of two thousand
**Maya:** The example warms a thousand keys at time zero, with a sixty second TTL, and reads every key once per second. With a fixed TTL, the worst second sees a thousand database loads, at sixty and a hundred and twenty seconds. Two thousand reads wait on the database.

**Arjun:** And with jitter?

**Maya:** The worst second drops to about a hundred and seventy loads. But here's the surprise: reads that waited went up to almost three thousand, because average TTLs are shorter. Then jitter plus early refresh, with each load costing five seconds of database time. Worst second, seventy-six loads, and only four reads ever waited on the database.

**Arjun:** What did that cost?

**Maya:** More total loads, about four thousand three hundred against three thousand for the fixed TTL. Entries get refreshed before their TTL is used up. The Stats type tracks misses separately from early refreshes, because misses are what users feel.

## Costs and when not to use it
<!-- show: points -->
- Early refresh spends extra loads to save waits
- Cold keys still expire normally
- Needs a decent estimate of recompute cost
- TTL tricks bound staleness, they don't invalidate on write
**Arjun:** So should I turn on early refresh everywhere?

**Maya:** No. Use it for keys that are hot and expensive: home pages, product pages, dashboards, config read on every request. If database capacity is your constraint and keys are mostly cold, it spends loads you can't afford. Cold keys never get read near expiry anyway, so they gain nothing.

**Arjun:** And if a user edits something and must see it right away?

**Maya:** Then you need invalidation or write-through. TTL tricks only bound staleness. The repo's Invalidate deletes the entry and marks any in-flight load as stale, so a load that started before the write can't cache the old value.

## Relatives
<!-- show: points -->
- Caffeine refresh after write: serve old value, reload in background
- HTTP stale while revalidate does the same at the CDN
- Facebook's memcache used leases against thundering herds
**Arjun:** The reader that refreshes early still pays the latency, right?

**Maya:** Yes. The demo refreshes on the reader's goroutine, as in the paper. Java's Caffeine library offers refresh after write, which serves the old value and reloads asynchronously, hiding even that one reader's latency, at the cost of a background executor. HTTP has the same idea with stale while revalidate on a CDN.

**Arjun:** And before XFetch, how did people stop herds?

**Maya:** Facebook's memcache paper used leases, where the cache hands one client the right to refill a missing key. Jittered expiries are also standard advice in the Redis and ElastiCache caching guides.

## What to remember
<!-- show: points -->
- Jitter every TTL so keys don't expire together
- XFetch refreshes hot keys before they expire
- One early refresh per key, no coordination needed
- You pay with extra loads, not waiting users
**Arjun:** Let me sum up. Jitter TTLs so a bulk warm-up doesn't become a recurring spike. Use probabilistic early refresh on hot, expensive keys, so one reader reloads them before they expire and nobody waits. And accept more total loads in exchange.

**Maya:** Exactly. And if the refresh fails after expiry, serve-stale and load shedding on the main page are your next lines of defence.
