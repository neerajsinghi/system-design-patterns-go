# Serve-Stale (stale-if-error)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the serve-stale pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The cache that didn't save us
<!-- show: title -->
**Arjun:** Maya, the product catalogue service went down for two minutes yesterday. We have a cache in front of it with a thirty second TTL, so I expected users to barely notice. Instead, product pages were erroring within a minute. Why didn't the cache protect us?

**Maya:** Because a plain cache hides the origin's latency, not its outages. Every entry that expires during the outage turns into an error. The TTL was meant to bound staleness, but it ended up bounding availability. Your service lasted exactly one TTL longer than its origin.

**Arjun:** But the value that expired was fine a moment earlier.

**Maya:** Exactly. For a product page, a few minutes old beats an error page. So keep it, and use it when the origin fails. That's serve-stale, also called stale if error.

## Four simple rules
<!-- show: points -->
- Fresh, younger than the TTL: serve from the cache
- Expired: ask the origin, and store the new value if it answers
- Origin failed but within the grace period: serve old, flagged stale
- Past the grace period, or nothing cached: return the error
**Arjun:** So I just make the TTL longer?

**Maya:** No, that makes every read staler, even when the origin is healthy. Keep the TTL as it is, and add a separate grace period. While fresh, serve from cache. Once expired, ask the origin as normal. Only if the origin fails, and the entry is younger than TTL plus grace, do you serve the old value.

**Arjun:** And the caller knows it's old?

**Maya:** Yes, it's flagged stale, with its age. The UI can show a small banner, or the API can add a header, or you just log it.

## The life of a cache entry
<!-- show: diagram 1 -->
**Maya:** This state diagram follows one entry. It starts fresh after a fetch. When its age reaches the TTL, it's expired. If the refresh succeeds, it's fresh again. If the refresh fails and it's still within TTL plus grace, it moves to serving stale.

**Arjun:** What's the loop on serving stale?

**Maya:** That's the retry interval. After a failed refresh, requests for that key get the stale value without calling the origin again for a short while. That protects the struggling origin. When a retry succeeds, it's fresh again. If the age passes TTL plus grace, it's gone, and the caller gets the error until the origin answers again.

**Arjun:** So recovery is automatic.

**Maya:** Completely. The first successful refresh simply replaces the stale value.

**Arjun:** Why a retry interval per key? Wouldn't a circuit breaker do the same thing?

**Maya:** They complement each other. A circuit breaker stops calling the origin for every key once it's clearly down. The retry interval is the per-key version: it only kicks in for a key that just failed, and it needs no global decision about whether the origin is healthy. Many systems use both.

## What the Go demo does
<!-- show: points -->
- Twenty products, each read once a second, thirty second TTL
- Origin down for two minutes: plain cache returns hundreds of errors
- Serve-stale with five minutes of grace: zero errors
- A ten second retry interval cuts origin calls from 2100 to 220
**Arjun:** Show me the numbers from the repo's example.

**Maya:** Twenty products, each read once a second, a thirty second TTL, and the origin down from forty-five seconds to two minutes forty-five. With a plain TTL cache, once entries expire, every read fails: six hundred errors in each thirty second window.

**Arjun:** And with serve-stale?

**Maya:** With a five minute grace, those same reads all succeed, flagged stale. Zero errors. But the origin still got two thousand one hundred calls during the outage, because every request for an expired key retried it. Add a ten second retry interval and the answers are identical, but the origin gets only two hundred and twenty calls.

## Inside the cache
<!-- show: points -->
- Get returns a Result with the value, a stale flag, its age and the cause
- A stale answer comes with no error: the request succeeded, degraded
- The lock is released while the loader runs
- Stats counts hits, refreshes, stale answers, errors and origin calls
**Arjun:** How does the code expose all this?

**Maya:** New takes a loader, the TTL and the stale if error grace, plus options for the retry interval and a clock. Get returns a Result holding the value, whether it's stale, its age since the last good fetch, and the origin error as the cause. A stale answer returns a nil error, because the request did succeed, just degraded.

**Arjun:** Does a slow origin block everyone?

**Maya:** No, the lock is released while the loader runs, so reads of fresh keys keep flowing. One simplification: several requests for the same expired key can each call the origin once before the first failure sets the retry interval. Add request coalescing to make it exactly one.

## The dangers
<!-- show: points -->
- Users may see data up to TTL plus grace old
- Expired entries use memory for the whole grace period
- Without an alert on the stale count, an outage can go unnoticed
- Never serve stale for not found, deleted or forbidden
**Arjun:** This sounds almost too good. What's the catch?

**Maya:** A few. Users can see data up to TTL plus grace old, possibly a wrong price or stock level. Memory, because expired entries are kept instead of freed. And it hides failures. If you don't alert on the stale count, an origin outage shorter than the grace period can go completely unnoticed.

**Arjun:** What about errors that aren't outages?

**Maya:** That's the subtle one. If the origin says not found, or that a product was deleted, or that access is forbidden, you must not serve the old copy. That's a real answer. Only serve stale on errors that mean "can't answer right now": timeouts, five hundred errors, connection refused.

## When not to use it
<!-- show: points -->
- Good for catalogues, articles, profiles, flags and configuration
- Bad for balances, payment status, stock at checkout and permissions
- Standard in HTTP, CDNs and DNS resolvers
**Arjun:** So where would you never use it?

**Maya:** Anywhere a stale answer is worse than an error. Account balances, payment status, stock at checkout, permissions and revocations. If someone's access was revoked five minutes ago, serving the old permission is a security bug, not graceful degradation.

**Arjun:** And where is it common?

**Maya:** HTTP standardises it as a cache control directive called stale if error, alongside stale while revalidate. Fastly calls it serve stale with a grace period, Varnish and NGINX have their own settings, and CloudFront serves stale objects on origin errors. DNS resolvers can serve expired records too, which kept many sites resolvable through DNS provider outages.

## What to remember
<!-- show: points -->
- A plain TTL makes the cache last only one TTL past the origin
- Keep expired entries for a grace period, used only on origin errors
- Flag stale answers and add a retry interval to spare the origin
- Never mask not found, and alert on the stale count
**Arjun:** So: the TTL controls freshness, the grace period controls availability, and the retry interval keeps us from hammering a dead origin.

**Maya:** Exactly. Two separate knobs instead of one. Pair it with refresh ahead so fewer entries expire during an outage, and with a circuit breaker, which is the version that works for every key at once.
