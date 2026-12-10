# Rate Limiter: Token Bucket

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the token bucket rate limiter pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## One script, everyone suffers
<!-- show: title -->
**Arjun:** Maya, last night one customer's buggy script hammered our public API and everyone else's requests slowed to a crawl. I want a rate limit, but our own web app fires eight API calls at once on every page load. A naive limit would block our own users.

**Maya:** That's exactly the problem a token bucket solves. You want to cap the sustained rate per client, while still tolerating the natural burstiness of real traffic. A page load that fires eight calls should pass. A script sending thousands a minute should not.

**Arjun:** How does one mechanism do both?

**Maya:** With two numbers instead of one: a rate and a burst. Let me show you.

## The bucket and the refill
<!-- show: diagram 1 -->
**Maya:** On the left, tokens refill at a steady rate per second into a bucket that holds between zero and burst tokens. When a request arrives, we check: are there at least n tokens? If yes, spend them and allow the request.

**Arjun:** And if the bucket is empty?

**Maya:** Then it depends on how you called it. With Allow, the request is rejected, which for an HTTP API means a four twenty-nine, too many requests. With Wait or Reserve, the caller sleeps until enough tokens have accrued.

**Arjun:** So an idle client fills its bucket and can burst, and a busy client is held to the rate.

**Maya:** Exactly. If the bucket holds ten and refills at five per second, a quiet client can fire ten at once. After that, it gets five per second on average, one every two hundred milliseconds.

**Arjun:** How do I pick the two numbers?

**Maya:** The rate is the sustained load you're willing to accept from one client. The burst is the biggest legitimate spike, like your page load of eight calls, with a little headroom. Burst must be at least one, and a request for more tokens than the burst can never succeed, so don't make it smaller than your largest single request.

## Lazy refill, no ticker
<!-- show: points -->
- Tokens are added only when the limiter is used: elapsed time times rate
- No ticker goroutine, so idle buckets cost only memory
- AllowN is all or nothing: it never partially spends
- The clock is injected, so tests run on simulated time
**Arjun:** Does something tick in the background adding tokens?

**Maya:** No, and that matters at scale. Refill is lazy. When the limiter is used, it looks at how much time has passed since the last use, multiplies by the rate, adds that many tokens, and caps at the burst. Millions of idle buckets cost nothing but memory.

**Arjun:** What about a request that needs three tokens when only two are left?

**Maya:** Allow N is all or nothing. It never takes two and leaves you short. Either all three tokens are there and spent, or the request is refused and the bucket is unchanged.

## Reserve and Wait
<!-- show: points -->
- Reserve lets the balance go negative and returns the delay
- Its cancel function refunds the tokens
- Wait gives up at once if the deadline is sooner than the delay
- A request bigger than the burst can never succeed
**Arjun:** How does Reserve know how long to wait?

**Maya:** It lets the balance go negative. If you take three tokens from a bucket holding one, the balance is minus two. At five per second, that debt is repaid in four hundred milliseconds, and that's the delay it returns. It also hands back a cancel function that refunds the tokens if you change your mind.

**Arjun:** And Wait sleeps for that delay?

**Maya:** It builds on Reserve, with one clever check. If the context's deadline is sooner than the required wait, it cancels and returns immediately, because sleeping would be pointless. And asking for more tokens than the burst size fails straight away with an error called err exceeds burst, since the bucket could never hold that many.

## What the Go demo does
<!-- show: points -->
- Rate five per second, burst ten: fifteen at once gives ten ok, five rejected
- Six hundred milliseconds later, three tokens: three ok, the fourth fails
- A steady five per second is always allowed
- Keyed buckets: a noisy client can't starve a quiet one
**Arjun:** What does the example program show?

**Maya:** It runs on a fake clock. A limiter at five per second with a burst of ten gets fifteen requests at once. The first ten pass and the last five get four twenty-nine. Six hundred milliseconds later, the bucket has earned three tokens, so three requests pass and the fourth is refused.

**Arjun:** And the per-client part?

**Maya:** Then a steady one request every two hundred milliseconds, all ten allowed. Finally the Keyed type, one bucket per client key, at one per second with a burst of three. The noisy client sends twenty and gets three through. The quiet client sends two and both pass. Its bucket was never touched by the noisy one.

## Trade-offs and the replica trap
<!-- show: points -->
- Bursts of up to burst requests still reach the downstream
- N replicas each allowing rate means N times rate overall
- Distributed limits need shared state or a per-replica share
- A burst set too large weakens the protection
**Arjun:** We run six replicas behind the load balancer. Does each one get its own bucket?

**Maya:** Yes, and that's the classic trap. In-memory limits are per process. Six replicas each allowing a hundred per second means six hundred per second overall. For a true global limit you need shared state, like Redis or a dedicated rate-limit service, or you give each replica its share of the global limit.

**Arjun:** And memory for one bucket per key? We have a lot of API keys.

**Maya:** The Keyed type has a Sweep method that evicts buckets idle for a while. Nothing is lost, because an evicted bucket would have refilled to full anyway. The other gotcha is the burst itself. Two parameters are easy to reason about, but a burst that's too large weakens protection.

## When not to use it
<!-- show: points -->
- Good for per-user, per-key or per-IP API quotas
- Good for client-side throttling to respect a vendor's limit
- Use a leaky bucket when the downstream needs a perfectly smooth rate
- A rate limit is not overload protection: use load shedding too
**Arjun:** So is a token bucket my overload defence?

**Maya:** Not on its own. A rate limit doesn't know whether the server is actually struggling. All clients can be within their limits and the server can still be overloaded. Load shedding reacts to real load. And if a downstream can't take bursts at all, like a strict SMS provider, use a leaky bucket instead.

**Arjun:** Who uses this design in practice?

**Maya:** Go's x time rate package is a token bucket with Allow, Reserve and Wait, which is the API this one mirrors. AWS API Gateway throttling is a steady rate plus a burst, and Envoy's local rate limit filter is a token bucket too.

## What to remember
<!-- show: points -->
- Two knobs: rate is the sustained limit, burst is the allowed spike
- Lazy refill means no background work per bucket
- Keep one bucket per client so a noisy one can't starve the rest
- In-memory limits multiply by your replica count
**Arjun:** So: tokens drip in at the rate, the bucket caps the burst, each request spends a token, and empty means four twenty-nine or wait.

**Maya:** That's it. And tell clients what to do with that four twenty-nine. Well-behaved clients retry with backoff, which is the next pattern to look at.
