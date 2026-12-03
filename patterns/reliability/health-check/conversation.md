# Health Check

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the health check pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, our database had a two-minute blip yesterday, and Kubernetes restarted every single API pod. When the database came back, all of them reconnected at once and knocked it over again. Our health endpoint checks the database. Isn't that what a health check is for?

**Maya:** That's the trap. A single health endpoint mixes two questions with very different remedies. Restarting every pod can't fix the database, and it adds a thundering herd of reconnects on recovery.

**Arjun:** But if the health check ignores the database, traffic keeps flowing to pods that can't serve anything.

**Maya:** Also true. So you split the question in two: is the process stuck beyond repair, and should it get traffic right now?

## Liveness versus readiness
<!-- show: diagram 2 -->
**Maya:** This diagram is the whole idea. The orchestrator watches the live endpoint. If liveness fails, it restarts the container. The load balancer watches the ready endpoint. If readiness fails, it stops routing to that instance, but keeps it running.

**Arjun:** So what goes in each one?

**Maya:** Liveness checks the process only: deadlocks, a wedged event loop, things a restart actually fixes. Readiness checks dependencies, warm-up and draining. In your incident, the database blip should have failed readiness, so pods stopped getting traffic, and liveness should have kept passing, so nothing restarted.

**Arjun:** Wouldn't readiness then remove every pod at once, since they all share the database?

**Maya:** It can, and that's a real trade-off. Consider failing readiness only for dependencies this instance truly can't work without, and serving degraded responses otherwise.

## What the Go demo does for probes
<!-- show: points -->
- Add Liveness and Add Readiness register named checks
- Ready runs both sets: a stuck process is not ready
- Checks run concurrently, each with its own timeout
- Set Draining fails readiness while liveness passes
**Arjun:** How does the repo implement the probes?

**Maya:** A Checker. Add Liveness and Add Readiness register named check functions. Ready runs both sets, because a stuck process isn't ready either. All checks run concurrently, each with its own timeout. A check that ignores its context can't stall the probe, and its result goes into a buffered channel so its goroutine exits whenever it finishes.

**Arjun:** And the handlers?

**Maya:** Live Handler and Ready Handler return two hundred or five oh three with a JSON report, and no-store caching. Set Draining true fails readiness while liveness keeps passing. You call it on SIGTERM, wait for the load balancer to notice, then shut down.

## Peers without an orchestrator
<!-- show: diagram 1 -->
**Arjun:** What about clusters with no orchestrator, like a database cluster? Who decides a node is dead?

**Maya:** The nodes themselves, with a heartbeat failure detector. This state diagram shows it. A node starts unknown. Its first heartbeat makes it alive. After suspect-after of silence, it becomes suspect. Another heartbeat brings it back to alive. If the silence reaches dead-after, it's dead. And a dead node that heartbeats again rejoins as alive.

**Arjun:** Why bother with suspect? Just call it dead.

**Maya:** Because declaring a node dead triggers expensive recovery, like re-replication or leader election. A suspect peer might just be slow or partitioned, or paused for garbage collection. Callers can route around it without starting recovery yet. The repo's Detector stores the last heartbeat per node and derives the state from the silence using an injected clock, so nothing runs in the background.

## Long-lived client connections
<!-- show: points -->
- A phone that loses signal sends no FIN
- Its socket stays open, holding memory and a fan-out slot
- Miss K consecutive intervals and the connection is dead
- Heartbeats also stop NATs dropping idle flows
**Arjun:** We have a WebSocket gateway with thousands of connections. Is that a health check problem too?

**Maya:** Yes, a third kind. A phone that loses signal sends no FIN, so its socket stays open and keeps its memory and fan-out slot until something notices. So you use a per-connection heartbeat. The server pings and expects a pong, or the client beats on its own. Miss K consecutive intervals, and the connection is declared dead and closed.

**Arjun:** Doesn't TCP keepalive already do that?

**Maya:** Not well enough. Linux defaults are two hours idle plus nine probes seventy five seconds apart. A client whose TCP stack still acknowledges while its app is frozen looks healthy. And NATs and proxies usually drop idle flows after a few minutes. Application heartbeats are traffic, so they keep those middleboxes from timing out.

## The heartbeat monitor in the demo
<!-- show: points -->
- New Heartbeat Monitor takes an interval and max misses
- Beat records a heartbeat or pong
- Sweep removes every connection past its allowance
- On Dead closes the socket; On Late sends an extra ping
**Arjun:** And how is that built in the repo?

**Maya:** New Heartbeat Monitor takes an interval and a maximum number of misses. Beat records a heartbeat or pong and registers new connections. Remove forgets one on a clean close. Sweep, called from a ticker, removes and returns every connection that missed too many intervals. With On Dead you close the socket, and With On Late you can send an extra ping to connections that are behind but within their allowance.

**Arjun:** And the example?

**Maya:** Three connections, a one-second interval, and K of three. A mobile client that misses two beats survives. A half-open connection whose last beat was at one second is reaped by the sweep at four seconds.

## Tuning and costs
<!-- show: points -->
- Fixed timeouts trade detection speed for false positives
- Phi-accrual detectors adapt to observed intervals
- A million connections at 30 seconds: about 33,000 beats a second
- A detector is only a local opinion
**Arjun:** How fast should detection be?

**Maya:** Fixed-timeout detectors trade speed against false positives from GC pauses and network jitter. Adaptive detectors like phi-accrual adjust to the intervals they observe. Cassandra and Akka use that.

**Arjun:** And for connection heartbeats?

**Maya:** They cost bandwidth and wakeups. At a million connections, a thirty-second interval is about thirty three thousand beats a second. Short intervals detect faster but drain mobile batteries and misfire on flaky networks, so mobile clients get longer intervals and a K of two or three. And remember, any detector is only a local opinion. Clusters combine opinions through gossip or a quorum before acting.

## What to remember
<!-- show: points -->
- Liveness: is the process stuck? Failure means restart
- Readiness: should it get traffic? Failure means stop routing
- Never check dependencies in liveness
- Peers: alive, suspect, dead; connections: miss K beats
**Arjun:** Let me sum it up. Liveness asks if the process is stuck, and only checks the process. Readiness asks if it should get traffic, and checks dependencies and draining.

**Maya:** Yes. And never put a dependency check in liveness, or one outage restarts your whole fleet.

**Arjun:** For peers, a heartbeat detector with a suspect state. For client connections, a per-connection heartbeat with K misses.

**Maya:** Exactly. The graceful shutdown, gossip and WebSocket hub pages, linked from the main page, show where each of these plugs in.
