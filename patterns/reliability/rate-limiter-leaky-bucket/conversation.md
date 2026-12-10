# Rate Limiter: Leaky Bucket

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the leaky bucket rate limiter pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## A provider that hates bursts
<!-- show: title -->
**Arjun:** Maya, our SMS provider allows four requests per second, strictly. We put a token bucket in front of it at four per second, and we still get throttled. The average is fine. What's going on?

**Maya:** A token bucket caps the average, but it lets saved-up tokens go out together. If the bucket has ten tokens, ten requests can leave in the same millisecond. Your provider doesn't want an average of four, it wants them evenly spaced. For that you need smoothing, and that's the leaky bucket.

**Arjun:** Same picture, a bucket, but different behaviour?

**Maya:** Very different. Requests pour into a bucket and drip out of a hole in the bottom at a constant rate. However bursty the input is, the output is one request every quarter of a second.

## Pour in, drip out
<!-- show: diagram 1 -->
**Maya:** Follow the diagram from the top. Bursty arrivals come in. The first check is: are fewer requests queued than the capacity? If not, the request overflows and gets an error called err overflow. It's rejected straight away.

**Arjun:** And if there's room?

**Maya:** It joins the queue, and its slot is the last release time plus one over the rate. Then they leave one every one over the rate, so the downstream sees a smooth, constant flow. At four per second that's one every two hundred and fifty milliseconds, no matter how they arrived.

**Arjun:** The queue box says virtual. Is there no real queue?

**Maya:** Right, there's no channel and no ticker goroutine. Each admitted request is simply told when it may proceed. The spacing is identical to a real queue drained by a ticker, but it's cheaper, and with a fake clock it's completely deterministic in tests.

## How the virtual queue works
<!-- show: points -->
- Next slot is the later of now, or last release plus the interval
- Queue length is how far the last slot lies in the future
- Reserve returns the wait, or overflow if the queue is full
- Allow admits only if the request can go right now
**Arjun:** If there's no queue, how does it know when the queue is full?

**Maya:** It derives the length. The limiter remembers the release time of the most recent admitted request. Divide how far that lies in the future by the interval, round up, and that's how many are waiting. If the new request would have to wait and that number has reached capacity, it overflows.

**Arjun:** And the three entry points?

**Maya:** Reserve admits the request and returns how long to wait. Allow is pure pacing with no queue: yes only if you can go right now. Wait reserves a slot and sleeps until it, but if the context deadline lands before the slot, it fails fast instead of sleeping pointlessly.

## What the Go demo does
<!-- show: points -->
- Four sends per second, with up to four requests allowed to wait
- A burst of seven: one goes now, four queue, two overflow
- Six hundred milliseconds later, two more fit as the queue drains
**Arjun:** What does the example in the repo show?

**Maya:** It paces outbound SMS sends at four per second with a capacity of four. A burst of seven arrives at once. The first goes immediately. The next four are queued for two hundred and fifty, five hundred, seven hundred and fifty, and one thousand milliseconds. Sends six and seven find the queue full and overflow.

**Arjun:** Then?

**Maya:** Six hundred milliseconds later, two more arrive. By then the queue has partly drained to two waiting, so both fit, at twelve fifty and fifteen hundred milliseconds. Look at the output column: evenly spaced, every time, regardless of how lumpy the input was.

## No credit for being idle
<!-- show: points -->
- An idle leaky bucket banks no credit at all
- After an hour of silence, two requests are still one interval apart
- A token bucket would let a full burst through after idle time
**Arjun:** Here's my pushback. If the provider has been idle for an hour, why make the next request wait? It could clearly take a few at once.

**Maya:** That's the key behavioural difference from a token bucket, and it's deliberate. An idle leaky bucket doesn't bank credit. After an hour of silence, the next two requests are still spaced one interval apart. That's exactly what a strict downstream wants. A token bucket would have refilled and let a whole burst through.

**Arjun:** So it wastes capacity sometimes.

**Maya:** Yes. No bursts, even when the downstream could take them. You're trading throughput at the edges for a guarantee of smoothness.

**Arjun:** And what if I set the capacity to zero?

**Maya:** Then it's pure pacing. A request is admitted only if it can go right away, otherwise it's rejected. That's what Allow gives you. It suits callers who would rather drop the work or try another path than wait in line at all.

## Trade-offs and gotchas
<!-- show: points -->
- Queued requests wait up to capacity times the interval
- Keep capacity small for interactive traffic
- Abandoned reservations still consume their slot
- Per process only, like any in-memory limiter
**Arjun:** What bites people in production?

**Maya:** Latency, first. A queued request waits up to capacity times the interval. With a capacity of four at four per second, that's up to a second. If a user is waiting on the other end, keep the capacity small, or the queue just becomes hidden latency.

**Arjun:** What if a caller gives up while waiting?

**Maya:** Its slot is still consumed. That's conservative on purpose: the downstream never sees more than the rate, even if some callers walk away. And remember it's in memory, per process. Three replicas each pacing at four per second send twelve per second in total.

## When to use it
<!-- show: points -->
- Pace outbound calls to strict third-party limits
- Shape writes or traffic into a fragile system
- Prefer a token bucket for user-facing API quotas
**Arjun:** So when do I pick this over a token bucket?

**Maya:** Use a leaky bucket to pace outbound calls to strict third-party limits, to shape writes into a database that degrades if they arrive in clumps, or to meter work into a fragile system. For user-facing API quotas, bursts are normal and latency matters more than smoothness, so a token bucket fits better.

**Arjun:** Is this something real systems use?

**Maya:** Everywhere. NGINX documents its limit request module as a leaky bucket, where burst sets the queue size. Network equipment and Linux traffic control shape packets this way. And the Generic Cell Rate Algorithm from ATM networks is a variant of it.

## What to remember
<!-- show: points -->
- Leaky bucket smooths output to one request per interval
- A bounded queue absorbs bursts; overflow is rejected
- Idle time banks no credit, unlike a token bucket
- Small capacity keeps the added latency bounded
**Arjun:** So: token bucket caps the average and allows bursts. Leaky bucket spaces every request evenly and makes bursts wait or fail.

**Maya:** Exactly. Same long-run rate, different shape. And the queue-full error is a backpressure signal: callers should slow down or retry later, not hammer the limiter in a loop.
