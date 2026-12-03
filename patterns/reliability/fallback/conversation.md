# Fallback

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the fallback pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, our product page calls a dozen services: pricing, reviews, recommendations, inventory. Last week recommendations had a blip and the whole page returned a five hundred. Users couldn't even see the price. That feels absurd.

**Maya:** It is. If any one dependency failing breaks the page, your availability is the product of every dependency's availability. Twelve services, each pretty reliable, multiply into something much worse. And most of those features are optional.

**Arjun:** So what should the page have done?

**Maya:** Served the best answer it could. A slightly old answer, or a generic one, is far better than an error. That's fallback, also called graceful degradation.

## The chain of answers
<!-- show: points -->
- Primary: the live, fresh value
- Stale: the last known good value, if younger than Max Stale
- Default: a static safe answer, like bestsellers
- Only then, an error, and every result reports its source
**Arjun:** What does the best available answer mean in practice?

**Maya:** An ordered chain. First, the primary: the live value. If that fails, the stale tier: the last known good value for this key, if it's younger than Max Stale. If there's nothing recent enough, a static default, like bestsellers, an empty review list, or price unavailable. Only after all that do you return an error.

**Arjun:** How does the UI know it got something degraded?

**Maya:** Every result carries its Source, and the primary's error as the Cause. The UI can label degraded content, and dashboards can count how often you're degraded.

## Walking through the tiers
<!-- show: diagram 1 -->
**Maya:** This diagram is the Get call. If the primary is ok, store it as last known good and return it with source primary. If not, the next diamond is the important one: should we fall back on this error at all?

**Arjun:** Why wouldn't we?

**Maya:** Look at the left branch: not found, forbidden, cancelled. Those go straight to returning the error. Serving a cached value for a deleted or forbidden resource would be a bug, not resilience. If the error is a real failure, we check the cache. If the value is cached and its age is within Max Stale, return it as stale, with its age and cause. Otherwise, if there's a default, return that. Otherwise, the error.

**Arjun:** So the cache is only read on failure.

**Maya:** Exactly. It's like cache-aside, except the cache is only consulted when the primary fails.

## What the Go demo does, part one
<!-- show: points -->
- New wraps any primary function; it is generic over key and value
- Remember stores each success with a timestamp
- The store is bounded by Max Entries
- Should Fallback filters errors; Result Age reports staleness
**Arjun:** How does the repo build the tiers?

**Maya:** New wraps any primary function that takes a context and a key and returns a value or an error. It's generic over both types. Get calls the primary, and on success, remember stores the value with a timestamp. The store is bounded by Max Entries and evicts the oldest entry. A production version would use an LRU list.

**Arjun:** And the error filter?

**Maya:** Should Fallback. By default everything except context canceled falls back, so override it to let not found and permission denied propagate. Result dot Age reports how stale the value is, and the clock is injectable. The example renders recommendations, then the service goes down, and the page keeps rendering from the stale tier and then the default.

## When the alternatives are providers
<!-- show: diagram 2 -->
**Arjun:** What about OTP codes? There's no stale answer for a one-time code.

**Maya:** Right, there the alternatives are interchangeable providers, so you use a failover chain. This second diagram shows it. A request first asks: is sms A cooling down? If not, call it with its own timeout. If it succeeds, done.

**Arjun:** And if it fails?

**Maya:** It depends how. A non-retryable error, like invalid number, stops the chain and returns the error, because that number will be invalid at the next provider too. A retryable failure moves on to sms B, with the same cooling down check. If sms B also fails, call voice. If voice fails or the overall deadline is gone, return all the failures joined together.

**Arjun:** What does cooling down mean?

**Maya:** After a few consecutive failures, a provider is skipped for a while, so requests stop paying its timeout. After the cooldown, one probe request decides whether it's back.

## What the Go demo does, part two
<!-- show: points -->
- New Chain validates named, unique providers
- Do walks them in order, each with its own timeout
- One circuit breaker per provider: 3 failures, 30 second cooldown
- Permanent marks an error as non-retryable
**Arjun:** How is the chain built?

**Maya:** New Chain takes a list of providers, each with a Name, a Call function and an optional Timeout. Do walks them in order. Each attempt gets the smaller of its own timeout and the time left in the overall deadline. Health tracking reuses the circuit breaker: one per provider, tripped by three consecutive retryable failures by default, open for a thirty second cooldown.

**Arjun:** And the error rules?

**Maya:** Permanent marks an error as non-retryable, and that counts as a healthy response: the provider answered, the input was bad. Chain Result tells you which provider served, every attempt, and the joined errors. The example shows that without the chain, every OTP during sms A's six-minute outage fails. With it, all are delivered.

## The costs
<!-- show: points -->
- Stale data can be wrong: set Max Stale per feature
- Fallback paths rot unless you test them
- Secondary providers cost more: voice is 6x an SMS
- A failed primary may have delivered: users get two codes
**Arjun:** This sounds like free availability. What's the catch?

**Maya:** Stale data can be wrong. A stale recommendation is fine, a stale account balance is dangerous, and stale authorisation is never acceptable. Fallback paths also rarely run, so they rot. Test them with forced failures, and alert on the source metrics so hiding a failure doesn't delay detecting it.

**Arjun:** And for the OTP chain?

**Maya:** It costs money. In the example, voice costs six times an SMS, and the outage run costs thirteen dollars twenty five versus five eighty five. Worse, a primary that timed out may actually have delivered, so the user gets two codes. Send an idempotency key where supported, and make the OTP tolerate it.

## When not to use it
<!-- show: points -->
- Good for optional features and stale-tolerant reads
- Never for writes or strongly consistent reads
- Never for security decisions: fail closed
- Payments: retry a soft decline, never a stolen card
**Arjun:** So where shouldn't I use fallback?

**Maya:** Writes, strongly consistent reads like balances or inventory decrements, and security decisions. Fail closed there. Payment orchestration is a nice example of the rule: a timed-out charge can go to a second gateway, but a hard decline like stolen card never does.

**Arjun:** And where it shines?

**Maya:** Optional enrichment features, read paths that tolerate staleness, and anything with a sensible generic answer. CDNs serving stale if error, and DNS failover routing, are the same idea.

## What to remember
<!-- show: points -->
- Serve the best available answer: primary, stale, default
- Don't fall back on not found, forbidden or cancelled
- Failover chains: per-provider timeouts and cooldowns
- Label degraded results and alert on them
**Arjun:** Let me sum it up. For optional data: fresh, then stale within a limit, then a default, then an error. For interchangeable providers: a chain with per-provider timeouts, cooldowns and an overall deadline.

**Maya:** And never fall back on errors that mean the request itself is wrong.

**Arjun:** Plus always record the source, so degradation is visible.

**Maya:** Exactly. The circuit breaker, idempotency key and hedged requests pages, linked from the main page, pair naturally with this one.
