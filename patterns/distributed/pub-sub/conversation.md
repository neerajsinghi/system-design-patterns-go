# Publish/Subscribe

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the publish/subscribe pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## The checkout that waited for email
<!-- show: title -->
**Arjun:** Maya, our checkout service calls the email service, the dashboard, and a legacy reporting system directly after every order. Last week the legacy system hung, and checkout hung with it. Customers couldn't pay because a report was slow. How do I stop that?

**Maya:** Checkout knows too much. It's coupled to every consumer, and one slow or dead consumer can stall the whole flow. Put a broker in the middle. Checkout publishes to a named topic, say order placed, and every subscriber of that topic gets its own copy. Checkout doesn't know who they are and doesn't wait for any of them.

**Arjun:** But the messages still have to go somewhere. If legacy is slow, don't they pile up in the broker?

**Maya:** That's the part people skip. Each subscriber gets its own bounded buffer, and the broker applies an explicit overflow policy when a subscriber falls behind. So a slow consumer only hurts itself.

## Three slow-subscriber policies
<!-- show: diagram 1 -->
**Maya:** This diagram has three subscribers on order placed. Email has a buffer of ten. Dashboard has a buffer of two with drop oldest. Legacy has a buffer of two with disconnect. Nobody's reading, and the publisher sends order three.

**Arjun:** Email has room, so it just gets number three.

**Maya:** Right. Dashboard's buffer is full, so drop oldest throws away number one and enqueues number three. That's perfect for a current state feed: a dashboard wants the latest, not history. Legacy's buffer is also full, but its policy is disconnect, so the broker evicts it and closes its channel. It must reconnect and resync.

**Arjun:** And the publisher?

**Maya:** Gets a report back: delivered two, dropped one, evicted one. And it never blocks. The third policy, drop newest, keeps what's queued and discards the new message. Each subscriber picked its own trade-off, and checkout didn't wait for any of them.

## What the broker code does
<!-- show: points -->
- Subscribe takes a topic, a buffer size and a policy
- Publish stamps a per-topic sequence for gap detection
- Non-blocking sends under one lock: no send on closed channel
- Dropped and Evicted expose per-subscriber health
**Arjun:** How does the repo's broker work?

**Maya:** Subscribe takes a topic, a buffer size and a policy, and returns a Subscription with a channel. Publish assigns a per-topic sequence number, so subscribers can detect gaps, then does a non-blocking send to each subscriber while holding the broker lock. On a full buffer it applies the policy and reports the outcome.

**Arjun:** Why hold the lock during fan-out?

**Maya:** Because every send and every close happen under the same lock, cancelling, eviction and closing the broker can never cause a send on a closed channel, which would panic in Go. The cost is throughput with very many subscribers. Real brokers shard by topic or partition.

## Limits of in-memory pub sub
<!-- show: points -->
- In memory and at most once: a crash loses messages
- Late subscribers only see messages after they joined
- Never blocks publishers, so slow subscribers lose data
- Need replay or no loss? Use a durable log
**Arjun:** So if the process crashes?

**Maya:** Messages live only in channel buffers, so a crash loses them. And subscribers only see messages published after they subscribed. Durable brokers like Kafka, Google Pub Sub, or SNS fanning out to SQS persist messages and track offsets or acks. Redis Pub Sub and NATS core behave more like this example: they drop or disconnect slow consumers.

**Arjun:** And if losing messages isn't acceptable?

**Maya:** Then you need backpressure, or a durable log that consumers read at their own pace. Also, ordering is per topic for one publisher. With concurrent publishers, it's whatever order they got the lock.

## Events outlive their schema
<!-- show: points -->
- Every event travels in an envelope: type and version
- Upcasters turn version N into N plus one, and chain
- Tolerant reader: ignore unknown fields, default missing
- Breaking changes go through expand and contract
**Arjun:** Different problem. We're changing amount from dollars as a float to amount cents as an integer. During the rollout, old and new checkouts publish at once. How does a consumer cope?

**Maya:** A topic outlives every version of its producers. So every event travels in an envelope naming its type and schema version, and the consumer keeps a registry of upcasters. Each one turns a version N payload into N plus one, and they chain. Business logic only ever handles the newest shape.

**Arjun:** And the amount change specifically?

**Maya:** Expand and contract. Version two adds amount cents and dual writes both fields. Move every consumer to read the new one. Only then does version three remove the old field. Adding a field is safe in both directions with a tolerant reader: old consumers ignore it, new ones default it on old events.

## Upcasting in action
<!-- show: diagram 2 -->
**Maya:** The second diagram shows the consumer side. An old checkout emits version one, a new one emits version two, and an archive replay brings version one events from last year. All land on order placed.

**Arjun:** Then Decode reads the envelope.

**Maya:** And routes by version. A version one event goes through the first upcaster, which defaults the currency and derives amount cents, then through the second, which drops amount. A version two event only needs the second step. A version three event goes straight to the handler.

**Arjun:** And version four at the bottom?

**Maya:** Rejected with an unknown version error. Never downcast. An event newer than the consumer is an error, so the rollout order is consumers first, producers second. Upcasting is also idempotent: an event already at the current version passes through, and an upcaster never overwrites a field the producer set, so the dual written value wins.

## The versioning demo
<!-- show: points -->
- Six events from a v1 and a v2 producer
- Full chain: all six decoded with nine upcast steps
- Missing v1 upcaster: three errors, one per v1 event
- Test the chain against stored samples of every version
**Arjun:** What does the example show?

**Maya:** A version one and a version two producer share a topic and publish six events. The consumer with the full chain decodes all six in nine upcast steps. A consumer that shipped only the version two to three upcaster decodes three and reports three errors, one per version one event. A version four event is rejected.

**Arjun:** That missing upcaster seems easy to ship by accident.

**Maya:** It is, and it fails only when an old event shows up, maybe weeks later during a replay. So test the chain against stored samples of every version. In production the schema history usually lives in a schema registry, like Confluent's, which rejects an incompatible schema at publish time. Protocol Buffers and Avro build the tolerant reader into the format.

## What to remember
<!-- show: points -->
- Publish to a topic; every subscriber gets a copy
- Bounded buffer and explicit policy per subscriber
- Envelope plus upcaster chain keeps old events readable
- Not for one-consumer jobs, replies or replay
**Arjun:** Let me sum up. Producers publish to a topic and every subscriber gets its own copy, with its own bounded buffer and overflow policy, so a slow one only hurts itself. For schema changes, version every event, chain upcasters, and use expand and contract.

**Maya:** Right. And if exactly one consumer should handle each message, use competing consumers. If you need a reply, use request response. If consumers must replay history, use a durable log.
