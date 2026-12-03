# Hedged Requests

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the hedged requests pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, our key value lookups are fast, a few milliseconds at the median. But the p99 is terrible, sometimes eighty milliseconds. And our search page fans out to dozens of these lookups, so the page is slow far more often than any single lookup is. What's going on?

**Maya:** That's tail latency, and in a large system the occasional slow response is a certainty. Garbage collection pauses, cold caches, noisy neighbours, a disk compaction. If one replica is slow one per cent of the time, a page that fans out to a hundred backends is slow most of the time.

**Arjun:** So I should add retries with a timeout?

**Maya:** Retrying after a timeout is far too late. If your timeout is two hundred milliseconds, you've already blown the latency budget before the retry even starts. You need to act much earlier.

**Arjun:** Why does the tail matter so much? The median looks great.

**Maya:** Because users feel the tail. A page that waits on many lookups is only as fast as the slowest one, so the p99 of a single backend quickly becomes the typical experience of the page.

## The idea
<!-- show: points -->
- Send the request to one replica
- If no answer by about the p95 latency, send it to another
- Take whichever answers first, cancel the other
- Only around 5 per cent of requests get hedged
**Arjun:** Act earlier how?

**Maya:** Send the request to one replica. If no answer has arrived after a short delay, typically the ninety fifth percentile latency, send the same request to a different replica. Take whichever answers first, and cancel the other.

**Arjun:** Doesn't that double my load?

**Maya:** No, and that's the clever part. Ninety five per cent of requests finish before the delay, so they're never hedged. Only the slowest five per cent or so get a second copy, so extra load is around five per cent. Meanwhile the tail collapses from slow path latency to roughly the p95 plus a normal response time.

## The sequence
<!-- show: diagram 1 -->
**Maya:** This diagram shows one hedged request. The client sends attempt zero to replica one. Then it waits the hedge delay, the p95. No answer, so it sends attempt one, the hedge, to replica two.

**Arjun:** And replica two answers first.

**Maya:** Right, replica two responds fast, because its slowness is independent of replica one's. The client takes that answer, and the last arrow is the crucial one: it cancels the context for replica one, so the loser stops working instead of wasting capacity on an answer nobody will read.

**Arjun:** What if replica one answers a moment later anyway?

**Maya:** The answer is simply discarded. The caller already has its result. What matters is that the losing goroutine doesn't get stuck trying to deliver a result nobody's waiting for.

## What the Go demo does
<!-- show: points -->
- Do launches attempt zero, then another after each delay
- A failed attempt triggers the next one immediately
- The losers' context is cancelled once there's a winner
- A buffered channel means losing goroutines never leak
**Arjun:** How does the repo implement that?

**Maya:** Do takes a context, a Config, and a function. It launches attempt zero, then another attempt each time the delay passes without a success, up to Max Attempts. If an attempt fails outright, the next one starts immediately instead of waiting out the delay.

**Arjun:** How does the function know which replica to hit?

**Maya:** It receives the attempt number, so it can pick a different replica, and a context that's cancelled as soon as there's a winner. Results go into a channel buffered to Max Attempts, so a losing goroutine never blocks on send and always exits. No leaks. And with a delay of zero or less, it becomes send to N and take the fastest.

## Choosing the delay
<!-- show: points -->
- Latency Tracker keeps a ring buffer of recent latencies
- Quantile at 0.95 gives the hedge delay
- The delay follows reality, not a guess from months ago
- The example: 300 reads, 4 per cent hitting a slow path
**Arjun:** How do I pick the delay? Our p95 changes all day.

**Maya:** That's what Latency Tracker is for. It keeps a ring buffer of recent latencies, and you ask it for the zero point nine five quantile, with a fallback for when it's empty. So the hedge delay follows reality instead of a constant someone guessed months ago.

**Arjun:** And the example?

**Maya:** It sends three hundred concurrent reads to a replicated store where four per cent of replica responses hit an eighty millisecond slow path, against a normal three milliseconds. It compares p50 and p99 without hedging and with a hedge fired at the observed p95. It uses real short sleeps, so the numbers vary a little each run.

## The dangers
<!-- show: points -->
- During overload, hedging can double load
- Cap hedges with a budget, or disable them under stress
- Only for idempotent operations
- Cancellation must reach the server
**Arjun:** So what goes wrong with hedging?

**Maya:** Overload. Hedging only stays cheap if the delay is at a high percentile. When everything is slow, every request crosses the delay, and hedging can double your load exactly when you can least afford it. So cap hedges with a budget, say at most five per cent of requests, or turn them off when the load shedder or a circuit breaker reports trouble.

**Arjun:** And for writes?

**Maya:** Only idempotent operations. Two replicas may both execute the request. Reads are fine. Writes need an idempotency key. And cancellation must actually propagate to the server, or the losers keep consuming resources there.

## When it doesn't help
<!-- show: points -->
- It helps with independent slowness on one replica
- It does nothing for a hot key or a slow shared dependency
- Avoid it for expensive requests or a single backend
- Good for key value lookups, search leaves and DNS
**Arjun:** Would it fix a hot key? That's one of our slow cases.

**Maya:** No. Hedging helps when slowness is independent, one replica having a bad moment. If the slowness is shared, like a hot key or a slow common dependency, the second replica is just as slow, and you've only added load.

**Arjun:** Where does it fit best?

**Maya:** Latency-critical reads against replicated stateless services or storage. Key value lookups, search leaves, DNS. Dean and Barroso's paper The Tail at Scale describes Google doing this, deferring the hedge until the p95. gRPC has a hedging policy, and Cassandra's speculative retry does the same. Don't use it for non-idempotent writes, expensive requests, or a single non-replicated backend.

## What to remember
<!-- show: points -->
- Retries fight failure; hedges fight slowness
- Hedge at about p95, so extra load stays near 5 per cent
- Cancel the loser and never leak its goroutine
- Idempotent operations only, with a hedge budget
**Arjun:** Let me sum it up. Retries react to failures, hedging proactively targets latency. Send the request, wait about the p95, send a copy elsewhere, take the first answer, cancel the rest.

**Maya:** Yes. Track the p95 live, cap hedges with a budget, and only hedge idempotent requests.

**Arjun:** And it only helps when the slowness is on one replica, not shared.

**Maya:** Exactly. The scatter-gather, timeout and idempotency key pages, linked from the main page, show where hedging fits in.
