# Graceful Shutdown

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the graceful shutdown pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, every time we deploy, our error dashboard shows a little spike of five hundreds and connection resets. It lasts a few seconds and then goes away. The team calls it deploy noise. Is that just normal?

**Maya:** It's common, but it isn't normal. Every deploy, scale-in and node drain stops processes. A process that simply exits when told to takes its work down with it. In-flight requests get a connection reset, and retries only help if the request is idempotent and the client retries at all.

**Arjun:** But we call http Server Shutdown. Doesn't that drain requests?

**Maya:** It drains what's already in flight. It doesn't fix the bigger gap: the load balancer is late. Removing an instance from rotation is asynchronous, so for a few seconds after you start exiting, new requests keep arriving at a port that is closing.

## Everything that breaks
<!-- show: points -->
- In-flight requests get a connection reset
- The load balancer keeps sending traffic for a few seconds
- SSE and WebSocket clients all reconnect at the same moment
- Queue consumers abandon the message in hand
**Arjun:** What else goes wrong besides the requests?

**Maya:** Long-lived connections, like server-sent events, WebSockets and gRPC streams, drop without warning. Every client notices at the same moment and reconnects at once, sometimes to the same dying instance.

**Arjun:** And our queue consumers?

**Maya:** They abandon the message in hand. With at-least-once delivery it's redelivered, which is a duplicate if the side effect already happened. With auto-commit, it can be lost entirely. So shutdown has to be a sequence, triggered by SIGTERM and bounded by a deadline.

## The sequence
<!-- show: diagram 1 -->
**Maya:** This diagram is that sequence. The orchestrator sends SIGTERM. The first thing the process does is set readiness to failing. The load balancer polls the ready endpoint, gets a five oh three, and removes this instance from rotation.

**Arjun:** But it's still running at that point?

**Maya:** Yes, and that's the key. Look at the note: deregistration delay, still serving. Liveness keeps passing so the orchestrator doesn't kill it early, and the process keeps serving normally while the load balancer catches up. Only then does it call Shutdown, closing the listener and idle connections.

**Arjun:** Then the long-lived stuff.

**Maya:** Right. It sends server-sent event clients a reconnect event, and cancels the worker context so consumers finish their current message and stop pulling. Then it drains in-flight work up to a deadline, calls Close to cut whatever's left and reports it, runs stop hooks in reverse order, each with a timeout, and exits zero before the termination grace period runs out.

## Why the order matters
<!-- show: points -->
- Fail readiness first, while everything still works
- Wait long enough for the load balancer to notice
- Stop hooks run in reverse startup order
- Don't reuse the cancelled signal context for the drain
**Arjun:** Why reverse order for the stop hooks?

**Maya:** Because things that use the database must stop before the database pool closes. You started the pool first, so you close it last.

**Arjun:** Any classic bug in this code?

**Maya:** A very common one. In main, your context comes from signal Notify Context, and it's cancelled the moment SIGTERM arrives. If you reuse that cancelled context for the drain, the drain aborts the instant it starts. The repo uses context dot Without Cancel for the shutdown itself, so the deadline, not the signal, bounds it.

## What the Go demo does
<!-- show: points -->
- New wraps an http Server and tracks in-flight requests
- Run serves until the context ends, then runs the sequence
- Go starts workers; On Stop registers hooks with timeouts
- The Report names exactly what was cut
**Arjun:** Walk me through the repo's Drainer.

**Maya:** New wraps an http Server. It installs a tracking wrapper around the handler, so it knows which requests are in flight and can name the ones that get cut. Options set readiness, a deregistration delay of five seconds by default, and a drain timeout of twenty seconds by default. Run serves until the context is done, then shuts down.

**Arjun:** And the hooks for workers and streams?

**Maya:** Long-lived handlers select on Draining, which closes when the listener closes, and On Drain runs a callback for things like a WebSocket hub. Go starts a worker whose context is cancelled when draining starts. On Stop hooks run last registered first, each with its own timeout. The Report has a timeline, what was forced, and what was cut, like get slash export.

## What the example showed
<!-- show: points -->
- Naive close: from 4 to about 40 failed requests per run
- With the Drainer: no normal or slow request failed
- The SSE client got a reconnect hint
- The 400 millisecond export was cut and named in the report
**Arjun:** Does it actually make a difference?

**Maya:** The example runs two backends behind a simulated load balancer. Backend A gets SIGTERM while it has steady traffic, three slow requests, a four hundred millisecond export, an SSE stream and a queue consumer. Naively closing A failed anywhere from four to about forty requests across runs, dropped the stream silently, and abandoned a message mid-processing.

**Arjun:** And with the Drainer?

**Maya:** No normal or slow request failed. The stream client got a reconnect hint, and the consumer finished its message and left the rest in the queue. The export was cut at the deadline and named in the report. It fails either way: no drain saves a request longer than the deadline.

## Budgets and Kubernetes
<!-- show: points -->
- Kubernetes default grace period is 30 seconds, then SIGKILL
- Endpoint removal runs in parallel with SIGTERM
- preStop sleep plus delay plus drain plus hooks must fit
- Reconnect hints need jitter to avoid a stampede
**Arjun:** How does this map onto Kubernetes?

**Maya:** When a pod is deleted, two things start in parallel. The kubelet runs the preStop hook and sends SIGTERM, while the endpoints controller removes the pod and every proxy has to catch up. The termination grace period, thirty seconds by default, covers all of it. When it runs out, the container gets SIGKILL.

**Arjun:** So the numbers have to add up.

**Maya:** Yes. The preStop sleep, plus the deregistration delay, plus the drain timeout, plus the hooks, must fit inside the grace period with margin. And when you tell WebSocket or SSE clients to reconnect, add jitter, so thousands don't come back in the same millisecond.

## The limits
<!-- show: points -->
- Every shutdown takes at least the deregistration delay
- SIGKILL, OOM kills and power loss skip every step
- Consumers still need idempotency; clients still need retries
- A hook that ignores its context can only be abandoned
**Arjun:** Is there any downside?

**Maya:** Every shutdown takes at least the deregistration delay, which slows rollouts. Requests longer than the deadline are still cut, so they need resumability or async jobs. And Go can't kill a goroutine, so a worker or hook that ignores its context can only be abandoned.

**Arjun:** So I can stop worrying about idempotency now?

**Maya:** No. Don't rely on this for crash safety. SIGKILL, out of memory kills, kernel panics and power loss skip every step. Consumers still need idempotency, and clients still need retries.

## What to remember
<!-- show: points -->
- Fail readiness, wait, then stop accepting
- Drain to a deadline, force-close, and report the cut
- Stop hooks in reverse order, each with a timeout
- Fit everything inside the orchestrator's grace period
**Arjun:** Let me sum it up. On SIGTERM, fail readiness and keep serving until the load balancer notices. Then close the listener, hint long-lived clients, let workers finish their message, and drain to a deadline.

**Maya:** Then force-close what's left, report it, and run stop hooks in reverse order.

**Arjun:** And make the whole budget fit the grace period.

**Maya:** Exactly. The health check and idempotent consumer pages, linked from the main page, cover the pieces on either side of this one.
