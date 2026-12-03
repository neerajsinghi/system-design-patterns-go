# Load Shedding

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the load shedding pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, during the flash sale our API was at a hundred per cent CPU, yet almost every request timed out. The servers were working flat out and completing nothing. How is that even possible?

**Maya:** That's goodput collapse. Every server has a capacity. Past it, queues grow, and latency climbs for everyone. Requests time out after they've already consumed CPU and memory, clients retry, and the useful work completed collapses, even though the server is fully busy.

**Arjun:** We have rate limits, though. Why didn't they protect us?

**Maya:** Rate limits cap clients against fixed numbers. They know nothing about how the server is actually coping right now. If a dependency slows down, your real capacity drops, but the rate limit stays the same.

## Reject at the door
<!-- show: points -->
- Reject surplus work cheaply, before it uses resources
- Accepted requests then finish fast
- Cap in-flight requests: Little's law caps queueing delay
- Shed load is better than everyone waiting and timing out
**Arjun:** So what should the server do instead?

**Maya:** Reject surplus work at the door, cheaply, before it consumes resources, so the requests you do accept finish fast. Turning away ten per cent of users with a quick error beats making a hundred per cent wait and time out.

**Arjun:** How do I decide what's surplus?

**Maya:** The simplest version is a concurrency limit: admit at most some number of in-flight requests. By Little's law, capping concurrency caps queueing delay. If you never have more than a fixed number in flight, the queue can't grow without bound.

**Arjun:** Why does the rejection have to be cheap? A rejection is a rejection.

**Maya:** Because under overload, every bit of work counts. If you parse the body, hit the database and then give up, you've spent the same resources as serving it. A shed request should cost almost nothing, so the capacity goes to the requests you accepted.

## Adaptive limits and priorities
<!-- show: diagram 1 -->
**Maya:** This flowchart shows the full loop. A request arrives with a priority. The first check: is in-flight below the limit times that priority's share? If not, it's shed straight away with a five oh three or four twenty nine, which is cheap. If yes, it's handled.

**Arjun:** And then the bottom half adjusts the limit?

**Maya:** Right. When the request is done, we measure its latency. If latency is over target, and this is the first slow response in this episode, the limit is multiplied by a backoff factor, a sharp cut. If latency is fine and the limit is actually in use, the limit grows by one over the limit, a small step. Both paths feed back into the admission check.

**Arjun:** That's TCP congestion control.

**Maya:** Exactly, it's AIMD: additive increase, multiplicative decrease. You don't hand-tune the limit. The server discovers it from latency.

## Priority shedding
<!-- show: points -->
- Critical may use 100 per cent of the limit
- Normal may use 80 per cent
- Sheddable may use 50 per cent
- Prefetches and batch work go first
**Arjun:** And what's the share in that check?

**Maya:** Each priority may only fill part of the limit. Critical can use all of it. Normal can use eighty per cent. Sheddable can use fifty per cent. So as the server fills up, prefetches and batch work are dropped first, then normal traffic, and critical paths like checkout keep headroom.

**Arjun:** What stops every team from marking their calls critical?

**Maya:** Nothing technical. That's a real trade-off: priorities must be assigned honestly. If everything is critical, nothing is.

## What the Go demo does
<!-- show: points -->
- Acquire checks in-flight against the priority's capacity
- It returns Err Shed or an idempotent done callback
- Release applies AIMD on each completion
- Bad config is sanitised, and the limit is clamped
**Arjun:** How does the repo implement this?

**Maya:** Acquire takes a priority, checks in-flight against capacity for that priority under a mutex, and returns either Err Shed or a done callback. Calling done twice is harmless. When done runs, release applies AIMD.

**Arjun:** Anything subtle in release?

**Maya:** Two things. It decreases at most once per congestion episode: slow responses from requests admitted before the last cut are ignored, as TCP does, so one slow batch of forty requests doesn't cut the limit forty times. And it only increases when at least half the limit is in use, so an idle server doesn't inflate its limit without evidence it can cope.

**Arjun:** And the example?

**Maya:** It simulates a server that handles about twenty concurrent requests comfortably, with each extra one adding ten milliseconds of queueing for everyone. The limit starts at forty with a hundred millisecond target. As load ramps up, sheddable traffic is shed first, then normal, critical keeps getting through, and the limit settles near the real capacity.

## The pitfalls
<!-- show: points -->
- Clients must retry shed requests with backoff
- Latency targets need care with mixed workloads
- In-process shedding still pays for parsing the request
- Shedding at the load balancer is cheaper but less informed
**Arjun:** Couldn't shedding make the retry storm worse?

**Maya:** It can. Shedding turns overload into explicit errors, and clients must treat them as retryable with backoff. Otherwise shedding just generates retry load.

**Arjun:** What else catches people?

**Maya:** The latency target has to mean something. If you have cheap and expensive endpoints mixed together, one target doesn't fit both, so you may need a separate shedder per endpoint class. And in-process shedding still pays for accepting the connection and parsing the request. Shedding at the load balancer is cheaper but has less context about priority.

## How it relates to other patterns
<!-- show: points -->
- Bulkheads: static limits per dependency
- Rate limiters: fairness between clients
- Backpressure: push the slowdown upstream
- Load balancing: spread load before anyone sheds
**Arjun:** How is this different from a bulkhead?

**Maya:** A bulkhead uses static limits per dependency. Load shedding uses an adaptive limit per server. A token bucket rate limiter is about fairness between clients, not capacity. They complement each other.

**Arjun:** When wouldn't I shed?

**Maya:** Offline batch systems, where queueing is fine. There, backpressure on producers is the better tool. But most online services can be overloaded by spikes, retry storms or slow dependencies, so most of them need this. Netflix's concurrency limits library, Google's SRE book and the AWS Builders' Library all describe it.

## What to remember
<!-- show: points -->
- Past capacity, goodput collapses for everyone
- Reject early and cheaply with a concurrency limit
- Let AIMD find the limit from latency
- Shed low priorities first; clients retry with backoff
**Arjun:** Let me sum it up. Overload kills goodput, so reject surplus at the door. Cap in-flight requests, and let AIMD find the cap from latency.

**Maya:** Yes. Cut once per episode, grow only when the limit is used, and shed sheddable work before normal before critical.

**Arjun:** And make sure clients back off when they get shed.

**Maya:** Exactly. The bulkhead, backpressure and retry with backoff pages, linked from the main page, cover the neighbours of this pattern.
