# Bulkhead

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the bulkhead pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, our product page went down yesterday, and the root cause was the recommendations service. It wasn't even down. It was just slow. How does a slow, optional widget take out checkout?

**Maya:** Because everything shared one pool. Your service calls payments, search and recommendations from the same goroutines, connections and memory. When recommendations got slow, every call to it held resources for the full timeout. They piled up until there was nothing left for the healthy dependencies.

**Arjun:** So one bad neighbour starves the whole process.

**Maya:** Exactly. And slow is worse than down. A dead service fails fast and frees its resources. A slow one holds them hostage.

**Arjun:** Couldn't we just make the shared pool bigger?

**Maya:** That only delays it. A bigger pool fills up a little later, because the slow dependency keeps absorbing whatever you give it. The problem isn't the size of the pool. It's that one dependency is allowed to take all of it.

## Watertight compartments
<!-- show: points -->
- Each dependency gets its own fixed number of concurrent slots
- Each also gets a small, bounded wait queue
- When a compartment is full, extra calls are rejected at once
- Everything outside that compartment keeps working
**Arjun:** So what's the fix?

**Maya:** Partition the resources, like the watertight compartments in a ship's hull. If one compartment floods, the ship stays afloat. Each dependency gets its own fixed number of concurrent slots and a small bounded wait queue.

**Arjun:** And when the compartment is full?

**Maya:** Extra calls to that dependency are rejected immediately. Not queued forever, not waiting for a timeout. Just a fast error. Every other dependency keeps its own slots, so checkout never notices.

## One bulkhead per dependency
<!-- show: diagram 1 -->
**Maya:** This diagram shows it. Incoming requests go through Group dot Get with the dependency's name, and each name gets its own bulkhead. Payments has two slots and no queue. Search has eight slots and a queue of four. Recommendations has three slots and a queue of one.

**Arjun:** And recommendations is the hung one.

**Maya:** Right. The dotted line shows it slow and full, so new calls get Err Full and are rejected fast. Meanwhile payments and search still flow straight through to their own backends, because the hung recommendations service can only ever tie up its own three slots and one waiter.

**Arjun:** Why does payments have zero queue?

**Maya:** For something like payments, failing fast is often better than waiting. A caller sitting in a queue is holding its own resources upstream. A tiny queue absorbs short bursts, but a big one just recreates the pile-up you were trying to avoid.

## What the Go demo does
<!-- show: points -->
- New builds a counting semaphore from a buffered channel
- Acquire takes a free slot, or queues if the queue has room
- Otherwise it returns Err Full immediately
- Group creates one bulkhead per dependency name
**Arjun:** How is it built in the repo?

**Maya:** New takes a Config and builds a counting semaphore from a buffered channel sized to Max Concurrent. Acquire grabs a free slot without blocking if it can. If not, it joins the wait queue, but only if fewer than Max Waiting callers are already queued. That's tracked with an atomic counter. Otherwise it returns Err Full right away. Queued callers give up when their context is done.

**Arjun:** And release?

**Maya:** Release frees a slot. An unmatched Release is a harmless no-op, not a deadlock or a panic. Execute wraps acquire, call and release. Group lazily creates one bulkhead per name, with per-name overrides, and Stats exposes in-flight, waiting, capacity and rejections for metrics.

**Arjun:** And the example?

**Maya:** It fires six calls at a hung recommendations bulkhead with three slots and one queue spot. Three are in flight, one waits, and two are rejected immediately. Meanwhile checkout calls, in their own bulkhead, keep being served.

## Sizing the limits
<!-- show: points -->
- Too low wastes capacity; too high gives no isolation
- Little's law: limit is roughly peak RPS times p99 latency
- Idle slots in one compartment can't be borrowed
- A semaphore bounds concurrency, not rate
**Arjun:** How do I pick the numbers? Three slots seems arbitrary.

**Maya:** They have to be tuned per dependency. Too low wastes capacity, too high gives no isolation. Little's law helps: the limit is roughly peak requests per second times the ninety ninth percentile latency. So if a dependency takes fifty requests a second and its p99 is a fifth of a second, about ten slots covers normal load.

**Arjun:** What do I lose by partitioning?

**Maya:** Peak utilisation. Idle slots in one compartment can't be borrowed by another. And remember, a semaphore bounds concurrency, not rate. To limit requests per second, you need a rate limiter as well.

## Rejections and friends
<!-- show: points -->
- Rejections are visible errors: pair them with a fallback
- Timeouts bound how long a slot can be held
- A circuit breaker stops calls to a dependency that is failing
- Load shedding protects the whole service
**Arjun:** So users now see errors from recommendations instead of a slow page. Is that better?

**Maya:** It's better, but you shouldn't show the raw error. Rejections are visible errors, so pair the bulkhead with a fallback. For recommendations, show a generic popular list or hide the widget.

**Arjun:** Does a bulkhead replace timeouts and circuit breakers?

**Maya:** No, they work together. A timeout bounds how long a slot can be held. A circuit breaker stops calling a dependency that's failing outright. Load shedding protects the whole service, not just one dependency. The bulkhead just makes sure one dependency's trouble stays in its own compartment.

## Where it shows up
<!-- show: points -->
- Netflix Hystrix used a thread pool or semaphore per dependency
- Resilience4j offers Bulkhead and Thread Pool Bulkhead
- Envoy's per-cluster limits are bulkheads
- Kubernetes limits and Linux cgroups isolate CPU and memory
**Arjun:** Is this something people really build by hand?

**Maya:** Often it comes from a library or proxy. Netflix Hystrix ran each dependency in its own thread pool or semaphore. Resilience4j has Bulkhead and Thread Pool Bulkhead. Envoy's max connections, max pending requests and max requests are per-cluster bulkheads. Even Kubernetes resource limits and Linux cgroups are bulkheads for CPU and memory.

**Arjun:** When is it overkill?

**Maya:** If your service has a single dependency. Then a global concurrency limit or load shedding is simpler. Bulkheads shine with several dependencies that fail independently, or with tenants who must not starve each other.

## What to remember
<!-- show: points -->
- Slow dependencies starve shared pools
- Give each dependency its own slots and a tiny queue
- Reject fast when full, and serve a fallback
- Size limits with Little's law and watch the metrics
**Arjun:** Let me sum it up. Slow is the dangerous failure. Give each dependency its own small pool and a short queue, and reject fast when it fills.

**Maya:** Yes. Size each pool from peak traffic and p99 latency, and serve a fallback when you reject.

**Arjun:** And combine it with timeouts and a circuit breaker, because each solves a different problem.

**Maya:** Exactly. The fallback, timeout and circuit breaker pages, linked from the main page, show how they fit together.
