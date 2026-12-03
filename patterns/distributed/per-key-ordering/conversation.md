# Per-Key Ordering (partition by key + resequencer)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the per-key ordering pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## The order that shipped unpaid
<!-- show: title -->
**Arjun:** Maya, we scaled our order consumer from one worker to a pool of eight, and throughput jumped. But now we see orders marked shipped before paid, and once a late created event reset an order that had already shipped. What broke?

**Maya:** Order. An order produces a short story: created, paid, packed, shipped. When you hand events round robin to a pool, paid and shipped for the same order can run at the same time on different workers, and whichever finishes first wins. Delivery can scramble things too: several producers, retries, multi region replication, or a network that reorders.

**Arjun:** So I go back to one worker?

**Maya:** That gives you a global order nobody needed and throws away all the parallelism. Order only matters within one order, never between two different orders. So you want order per key, and parallelism across keys.

## Partition by key
<!-- show: points -->
- Hash the order ID to one of N partitions
- Each partition has exactly one sequential worker
- One order's events always meet the same worker
- Different orders still run in parallel
**Maya:** The first tool is partitioning by key. Hash the order ID to one of N partitions, and give each partition exactly one sequential worker. All events of one order meet the same worker in the order they were submitted. Different orders run in parallel on different partitions.

**Arjun:** Does it cost much throughput compared to round robin?

**Maya:** Barely. In the repo's simulation, eight key partitions finish in nine hundred twenty-three milliseconds, round robin in nine hundred thirteen, and one global consumer takes five point two seconds. Round robin applied one hundred forty-nine events out of order across one hundred thirty-two orders. Key partitions applied zero.

**Arjun:** What's the catch?

**Maya:** A hot key serialises on one worker. And changing the number of partitions remaps most keys, so events in flight during the move can overtake each other unless you drain or pause first.

## Resequencing what the network scrambled
<!-- show: points -->
- The producer stamps each event with a per-key sequence
- The consumer releases only contiguous runs
- Early arrivals wait in a bounded per-key buffer
- A gap times out, is skipped, and is reported
**Arjun:** But if events arrive out of order before any worker sees them, partitioning can't help.

**Maya:** Right, that's what the resequencer is for. The producer, the single writer for that order, stamps each event with a per-key sequence number: one, two, three. The consumer tracks the next expected number per key, buffers early arrivals, and releases only contiguous runs.

**Arjun:** And if number two never arrives?

**Maya:** The key waits at most a gap timeout. Then the missing number is skipped, and a Gap notification is emitted in its place, so the consumer can alert, re-read the order from its source of truth, or mark it for repair. If the missing event turns up later, it's ignored. For ledgers, halting the key is the better policy. This implementation skips and reports, so one lost message can't freeze an order forever.

## Both together
<!-- show: diagram 1 -->
**Maya:** The diagram combines the two. Producer A sends order seven, sequence one and two. Producer B sends order nine, one to three. Both go through a network with delays and retries.

**Arjun:** Then the hash routes each key.

**Maya:** Order seven goes to partition zero, order nine to partition one, each with one worker. Look at the resequencers. Partition zero says next equals two, holding sequence three. So event three arrived early and is waiting for two.

**Arjun:** And partition one holds nothing.

**Maya:** Because order nine arrived complete. Next is four, nothing buffered, so it applies in order. Partition zero applies once two arrives, or emits a Gap after the timeout. And because buffers and timers are per key, a gap on order seven never delays order nine. No head of line blocking across keys.

## What the Go demo does
<!-- show: points -->
- Partition For: FNV hash modulo N
- Dispatcher: one goroutine and queue per partition
- Resequencer Offer returns items ready to apply
- Tick resolves expired gaps for waiting keys
**Arjun:** What's in the code?

**Maya:** Partition For is an FNV hash modulo N. New Dispatcher starts one goroutine per partition, each draining its own channel. Submit routes by key and blocks while that partition is full, which is backpressure. New Resequencer takes a gap timeout and a max buffer. Offer returns the items you can now apply in order, and duplicates are ignored and counted. Tick resolves expired gaps, and you call it periodically.

**Arjun:** And the simulation?

**Maya:** Three hundred orders, one thousand forty-six events, eight workers. With network delays up to forty milliseconds, key partitions alone apply three hundred ninety events out of order. Add the resequencer and it's zero, with at most twenty-three events buffered. Then it loses four paid events and delays one by three hundred milliseconds. Five gaps are reported just over the hundred millisecond timeout, while the other two hundred ninety-five orders never wait longer than before.

## Sequence numbers, not Lamport clocks
<!-- show: points -->
- A per-key sequence is dense: three after one proves two is missing
- Lamport clocks jump, so they can't detect gaps
- Sequence numbers need a single writer per key
- Production stores next expected sequence durably
**Arjun:** Couldn't I use Lamport clocks instead of sequence numbers?

**Maya:** No. A per-key sequence comes from the one writer that owns the entity, so it's dense. Three after one proves two is missing. Lamport numbers jump, so a receiver can't tell missing from never existed. The flip side: two writers to one order can't share a counter without coordination.

**Arjun:** Anything the demo skips?

**Maya:** Per-key state lives in memory forever. Production stores the next expected sequence durably, with the effects, or a restart starts every key at one. And on Kafka, where a partition is already ordered, consumers usually just compare the event's version with the stored one and drop stale updates.

## When not to bother
<!-- show: points -->
- Independent jobs: plain competing consumers
- Commutative or versioned updates: drop stale ones
- True global order: a single sequencer or log
- Kafka keys, SQS FIFO groups, Kinesis shards, TCP
**Arjun:** When shouldn't I use this?

**Maya:** When events are independent, like sending an email or resizing an image. Competing consumers are simpler and balance better. When handlers are commutative, or state carries its own version so you can drop stale updates. And if you truly need a global order across all keys, you pay for a single sequencer or a consensus log.

**Arjun:** And this is how Kafka works?

**Maya:** Kafka's record key picks the partition, and order is only guaranteed within a partition. SQS FIFO uses the message group ID. Kinesis uses the partition key. And TCP is the original resequencer, though it retransmits instead of skipping gaps.

## What to remember
<!-- show: points -->
- Order per key, parallelism across keys
- Route each key to one sequential worker
- Resequence with dense per-key sequence numbers
- Time out gaps, report them, never block other keys
**Arjun:** Let me sum up. Hash the key to a partition with one worker, so each order's events stay in sequence while different orders run in parallel. If delivery scrambles them, stamp per-key sequence numbers and resequence, with a bounded buffer and a gap timeout that reports what it skipped.

**Maya:** Exactly. And watch for hot keys and partition count changes, because those are where per-key order quietly breaks.
