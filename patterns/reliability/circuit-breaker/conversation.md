# Circuit Breaker

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the circuit breaker pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, the payments provider had an outage this morning, and our whole checkout API slowed to a crawl. Even requests that didn't touch payments got slow. And when payments came back, it fell over again straight away. What went wrong?

**Maya:** Every call to payments waited for a full timeout. Each one tied up a goroutine, a connection and memory. So your callers slowed down too, and the failure cascaded up the call graph. Then, when payments tried to recover, you hit it with all that backed-up traffic at once.

**Arjun:** So we made it worse by continuing to call it.

**Maya:** Yes. If a dependency is clearly down, the kindest thing for both sides is to stop calling it for a while. That's a circuit breaker.

**Arjun:** Couldn't we just lower the timeout so calls fail faster?

**Maya:** That helps, and you want a sensible timeout anyway. But every request still pays that timeout, and every request still lands on a struggling service. A breaker notices the pattern and skips the call entirely, so the cost of a known outage drops to almost zero.

## Three states
<!-- show: points -->
- Closed: calls flow normally, consecutive failures are counted
- Open: calls are rejected immediately, the dependency isn't touched
- Half-open: after a timeout, a few probe calls are let through
- Success closes the breaker; any failure re-opens it
**Arjun:** Like the electrical kind?

**Maya:** Same idea. It wraps calls to the dependency in a small state machine. Closed is normal: calls flow through, and consecutive failures are counted. After a threshold of failures, the breaker trips to open, and every call is rejected immediately with Err Open, without touching the dependency at all.

**Arjun:** And how does it ever close again?

**Maya:** After the open timeout, it moves to half-open and lets a small number of probe calls through. If they succeed, it closes. If any fails, it goes back to open and the timer restarts.

## The state diagram
<!-- show: diagram 1 -->
**Maya:** This diagram is the whole machine. Start in closed. A success loops back to closed and resets the failure count. When failures reach the failure threshold, it moves to open.

**Arjun:** And open just loops on itself?

**Maya:** Right. Every call in open is rejected with Err Open, which costs almost nothing. Once the open timeout has elapsed, it moves to half-open. From there, if the success threshold number of probes succeed, back to closed. If any probe fails, straight back to open.

**Arjun:** Why only let a few probes through? Why not just flip back to closed?

**Maya:** Because the dependency might still be fragile. If you flip straight to closed, all your traffic arrives at once, which is exactly how you knocked payments over this morning. A few probes tell you whether it's really back without a stampede.

## What the Go demo does
<!-- show: points -->
- New fills defaults; the clock is injectable for tests
- Execute is the simple API; Allow returns a done callback
- Open to half-open happens lazily, with no background goroutine
- The example trips after 3 failures and probes after 5 seconds
**Arjun:** How does the repo implement it?

**Maya:** New takes Settings and fills in defaults. The Now function is injectable, so tests move a fake clock instead of sleeping. Execute takes a function and is the simple API. Allow is the two-phase form: it returns a done callback that you call with the error later, which helps when the outcome is only known after, say, reading a response body.

**Arjun:** Is there a timer goroutine for the open timeout?

**Maya:** No. Current State does the open to half-open transition lazily, when someone asks, so there's nothing to leak. The example uses a failure threshold of three and an open timeout of five seconds with a simulated clock. Payments goes down, three calls fail, the breaker opens, later calls are rejected fast, and after five seconds a probe succeeds and closes it.

## The subtle bug it avoids
<!-- show: points -->
- Every state transition bumps a generation number
- Results from a stale generation are dropped
- Half-open probes are capped: Err Too Many Probes otherwise
- Is Failure lets you ignore caller errors like 4xx
**Arjun:** What's the trickiest part to get right?

**Maya:** Slow calls. Imagine a call starts while the breaker is closed, takes thirty seconds, and meanwhile the breaker trips and moves to half-open. When that old call finally succeeds, should it close the breaker? No. It says nothing about the dependency now.

**Arjun:** So how does the code handle that?

**Maya:** Every transition bumps a generation number. When a result comes in, record checks its generation, and drops it if it's stale. Two more details: Half Open Probes caps concurrent probes, returning Err Too Many Probes otherwise. And Is Failure lets you ignore errors that are the caller's fault, like a four hundred bad request, so a buggy client can't trip your breaker.

## Tuning and trade-offs
<!-- show: points -->
- Consecutive failures are simple, but ignore error rate
- Busy services often trip on error rate over a rolling window
- While open, some calls that would succeed are rejected
- Use one breaker per dependency or host, not one global breaker
**Arjun:** Three consecutive failures seems fragile for a busy service.

**Maya:** It's simple and predictable, but it ignores error rate. High-volume services often trip on error rate over a rolling window, with a minimum request count so a few early errors don't trip it.

**Arjun:** And picking the open timeout?

**Maya:** It's a balance. Too short and you keep hammering a broken dependency. Too long and recovery is slow. Also, while open, some requests that would have succeeded are rejected, so pair it with a fallback. And use one breaker per dependency or host. A single global breaker lets one bad endpoint block healthy ones.

## Where it fits
<!-- show: points -->
- Use around remote calls: databases, services, third-party APIs
- Retries handle blips; the breaker handles outages
- Timeouts turn slow failures into countable failures
- Less useful for purely local work
**Arjun:** Do I still need retries if I have a breaker?

**Maya:** Yes, they cover different things. Retries with backoff handle brief blips. The breaker handles real outages and stops retries from piling on. And timeouts matter too: they turn a slow failure into a countable failure the breaker can see.

**Arjun:** Is there anywhere it doesn't help?

**Maya:** Purely local work. And it's less useful when every request needs a fresh answer and there's no fallback, although failing fast still protects your own resources. In practice, Resilience4j, Envoy, Istio and the sony gobreaker library in Go all give you this model.

## What to remember
<!-- show: points -->
- Stop calling a dependency that is clearly down
- Closed, open, half-open: probes decide when to recover
- Drop stale results with a generation counter
- One breaker per dependency, paired with a fallback
**Arjun:** Let me sum it up. Count failures, trip open, fail fast, then let a few probes test the water before closing.

**Maya:** Yes. Ignore stale results from before the last transition, and don't count caller errors as failures.

**Arjun:** And one breaker per dependency, with a fallback for when it's open.

**Maya:** Exactly. The retry, timeout and fallback pages, linked from the main page, are the natural companions.
