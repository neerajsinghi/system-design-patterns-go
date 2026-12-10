# Backpressure

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the backpressure pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## The service that ate its memory
<!-- show: title -->
**Arjun:** Maya, our log shipper got killed by the out of memory killer last night. It reads events, puts them in a slice, and a goroutine sends them to storage. Storage got slow, the slice kept growing, and then the process died and took every buffered event with it.

**Maya:** That's the textbook failure. A producer is faster than its consumer, and the buffer between them is unbounded. Latency climbs, memory fills, nobody notices, and then the process dies at the worst possible moment. The fix is backpressure: make the buffer bounded, and decide in advance what happens when it's full.

**Arjun:** Decide what, exactly?

**Maya:** There are three basic choices. Block the producer until there's room. Drop the extra items and count them. Or signal the producer to slow down and let it decide. Every bounded queue needs one of those, chosen on purpose.

## Block, drop or signal
<!-- show: diagram 1 -->
**Maya:** This diagram shows all three on one small queue: capacity four, high water mark three. The producer offers items one and two, and gets back Accepted.

**Arjun:** Then items three and four get SlowDown. They're still accepted?

**Maya:** Yes. SlowDown means accepted, but the length has reached the high water mark of three. It's an early warning, so the producer increases its delay. Then it offers item five, and the queue is full, so it gets Rejected.

**Arjun:** And the bottom half is blocking?

**Maya:** Right. The slow consumer takes item one with Get. Then the producer calls Put for item five, and that call just waits. When the consumer takes another item and frees a slot, Put returns. Blocking pushes the slowness upstream until it reaches something that can absorb it, like a client that waits or a TCP window that closes.

**Arjun:** So when do I pick each one?

**Maya:** Block for internal pipelines and batch jobs, where losing nothing matters. Drop for metrics, telemetry, or live video frames, where fresh beats complete. Signal for APIs: a four twenty-nine or five oh three with a Retry After header, so clients back off.

## Each one has a failure mode
<!-- show: points -->
- Block: a stuck consumer stalls every producer
- Always pair Block with a context deadline
- Drop: silent loss unless you watch the drop counter
- Signal: only works if producers cooperate
**Arjun:** Blocking sounds safest. Nothing gets lost.

**Maya:** Lossless, but a stuck consumer stalls every producer behind it. Always pair it with a context deadline. And services that block on each other in a cycle can deadlock.

**Arjun:** Dropping?

**Maya:** Bounded latency and memory, but silent data loss unless you monitor the drop counter. Also choose drop newest versus drop oldest deliberately. And signalling only works if producers cooperate. A client that ignores four twenty-nines still needs a rate limiter.

**Arjun:** How big should the queue be? Bigger feels safer.

**Maya:** Think of capacity as a latency budget. Queue length divided by consumer throughput is how long the newest item waits. A huge queue just hides overload for longer. Small queues are usually better.

## Fan-out and the slowest client
<!-- show: points -->
- One shared buffer lets the slowest client set the pace
- Give each connection its own bounded send queue
- Policies: Block, Drop Oldest, Drop Newest, Disconnect
- Memory cost: capacity times message size times connections
**Arjun:** We also have a WebSocket hub pushing prices to thousands of clients. Same idea?

**Maya:** Same idea, one twist. If the publisher writes to each socket in turn, or uses one shared buffer, the slowest client sets the pace for everyone. So give every connection its own bounded send queue and a writer goroutine that drains it. The publisher only pushes into memory.

**Arjun:** And when one client's queue is full?

**Maya:** Pick a policy. Block waits up to a deadline, then drops, but every subscriber feels that wait. Drop Oldest evicts the oldest message, so the slow client skips ahead and always has the latest. Drop Newest discards the incoming message, so it keeps a stale backlog. Disconnect closes the client, which then reconnects and resyncs.

**Arjun:** Disconnect sounds harsh.

**Maya:** It's clean, but the client needs a way to resume, like sequence numbers or a replay log. And if you cut many clients at once, they can all reconnect together in a storm.

## What the Go demo does
<!-- show: points -->
- Queue: Put blocks, Try Put drops, Offer signals
- Get drains remaining items after Close
- Send Queue: Push and Pop with an overflow policy
- Stats counts pushed, popped, dropped, disconnected
**Arjun:** What's in the repo?

**Maya:** A generic Queue backed by a buffered channel. Put blocks until there's room, the context ends, or the queue closes. Try Put is non-blocking and counts drops. Offer returns Accepted, SlowDown or Rejected. Get keeps draining after Close, so no accepted item is lost on shutdown.

**Arjun:** And the per-connection piece?

**Maya:** New Send Queue takes a capacity and a policy. Push returns an error saying whether the message timed out, was dropped, or the subscriber was disconnected. Drop Oldest evicts under a small mutex so concurrent pushers don't evict too much. With On Disconnect runs once so the hub can unregister the socket.

**Arjun:** What does the example show?

**Maya:** It fans twenty messages to two fast subscribers and one that reads one message per four published. The fast pair get all twenty every time. The slow one gets seven and loses thirteen under Block, Drop Oldest and Drop Newest, and is disconnected at message four under Disconnect. Under Block, the publisher also stalled thirteen times two milliseconds.

## A simplification worth knowing
<!-- show: points -->
- The fan-out example runs in a single goroutine
- So Block loses exactly what Drop Newest loses there
- A real writer goroutine lets some waits end early
- Production hubs add socket write deadlines too
**Arjun:** Wait, Block lost the same thirteen as Drop Newest? Then why block at all?

**Maya:** Because the example runs in one goroutine, so the slow reader can never make room while the publisher waits. With a real writer goroutine, some waits end early and fewer messages drop, at the cost of a slower publisher. Production hubs also cap each socket write with a deadline, and often treat repeated Block timeouts as a reason to disconnect.

## Across the network
<!-- show: points -->
- This code is in-process backpressure
- Across a network, use protocol flow control
- TCP windows, HTTP two and gRPC flow control
- Reactive Streams request n, Kafka consumers pull
**Arjun:** This is all inside one process. What about between services?

**Maya:** Across a network, backpressure comes from flow control in the protocol. TCP shrinks its receive window and the sender stops. HTTP two and gRPC have flow control. Reactive Streams consumers request n items. Kafka consumers pull at their own pace. Fluent Bit can pause inputs or drop when its buffers fill.

**Arjun:** And is an unbounded queue ever OK?

**Maya:** Only when the input is provably bounded, like a fixed batch, and it fits in memory. Everywhere else, put a bounded queue with an explicit policy at each boundary between stages running at different speeds.

## What to remember
<!-- show: points -->
- Every buffer between stages must be bounded
- Choose block, drop or signal on purpose
- One send queue per subscriber in a fan-out
- Alert on drop counts: they are the early warning
**Arjun:** So the summary is: bound the buffer, pick block, drop or signal on purpose, and give every subscriber its own queue so one slow client can't hurt the others.

**Maya:** Yes. And export the counters. A rising drop count for one client is your early warning, long before anything runs out of memory.
