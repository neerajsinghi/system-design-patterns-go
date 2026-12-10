# Scenario: Order Events Arrive Out of Sequence

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the out-of-order events scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## Shipped before it was paid
<!-- show: title -->
**Arjun:** Maya, customers are getting your order is on its way emails for orders whose payment hasn't gone through. The fulfilment dashboard shows hundreds of rejected transitions, and over forty per cent of today's orders are stuck in created or paid, even though the warehouse already dispatched them.

**Maya:** How do the events get from the order service to fulfilment?

**Arjun:** The order service publishes three events per order: Order Created, Payment Captured, Order Shipped. A pool of workers consumes them from a topic, and each order follows a strict state machine: created, then paid, then shipped.

**Maya:** And what's the partition key?

**Arjun:** I'm not sure anyone chose one.

## Reading the symptoms
<!-- show: points -->
- Rejected transitions: shipped while still created
- Payment captured for an order that doesn't exist yet
- A rejected event is dropped and never applied again
- More workers make it worse; one consumer can't keep up
**Maya:** The state machine is rejecting things like Order Shipped while still created, or Payment Captured for an order that doesn't exist yet. Those events aren't wrong, they're early.

**Arjun:** And once rejected, they're dropped. So the order never catches up.

**Maya:** Right, which is why orders end the day in the wrong state. Here's another clue: adding workers makes it worse. Going down to one consumer would fix the races, but it can't keep up with the traffic. When more parallelism means more errors, you're looking at an ordering problem.

## Root cause: three gaps
<!-- show: points -->
- No partition key: round-robin spreads an order over partitions
- A fast Order Shipped overtakes a slow Payment Captured
- Second-region retries reach the broker after later events
- No sequence numbers, so the consumer can't tell an event is early
**Maya:** Nobody chose a partition key, so the producer spreads events round robin. An order's three events land on different partitions, each with its own worker. Whichever finishes first wins, so a quick Order Shipped can overtake a slow Payment Captured.

**Arjun:** So we partition by order ID and we're done?

**Maya:** That's half of it. The investigation found a second cause. When a publish from the primary region times out, the producer in the second region retries it, and that copy reaches the broker tens of milliseconds after the order's later events. Even a perfectly ordered consumer sees them wrong, because the broker already has them wrong. And with no sequence numbers, the consumer can't even tell an event is early.

## The fix: per-key ordering
<!-- show: points -->
- Partition by order ID, one sequential worker per partition
- Different orders still run in parallel
- Producer stamps a per-order sequence number
- A resequencer releases each order's events only in sequence
**Maya:** The fix is the per key ordering pattern, in three layers. First, partition by order ID, with one sequential worker per partition. An order's events are handled by one worker in broker order, while different orders still run in parallel.

**Arjun:** And for the retries?

**Maya:** The producer stamps a per order sequence number, and a resequencer sits in front of each partition's worker. It releases events only in sequence. If event three arrives before event two, it waits in the buffer until two shows up. That puts the second region retries back in order before the state machine sees them.

**Arjun:** Where does that sequence number come from?

**Maya:** From the entity itself: the order's version column, incremented in the same transaction that changes the order and written through a transactional outbox. Not a timestamp, because clocks across regions disagree, and not a global counter, which becomes a bottleneck.

## When an event is truly lost
<!-- show: points -->
- Gap timeout of 100 milliseconds, then skip the hole
- Repair: read the missing state from the order service
- A lost event holds back only its own order
- A late duplicate is ignored after the repair
**Arjun:** What if event two never arrives? Does the order wait forever?

**Maya:** No. The resequencer has a gap timeout of a hundred milliseconds. After that it skips the hole, and the consumer repairs by reading the missing state from the order service, the source of truth. A lost event holds back only its own order.

**Arjun:** And if the missing event turns up later?

**Maya:** It's ignored as a duplicate. The repair already read the real state, so it has nothing left to change. The demo's cost run loses one Payment Captured on purpose. The resequencer holds that order's Order Shipped for a hundred and two milliseconds, the timeout plus one five millisecond tick, then repairs. The order still ends shipped with no invalid transition, and no other order waits longer.

## What the Go demo does
<!-- show: points -->
- 300 orders, 900 events, 150 retried from the second region
- Broken: event k goes to worker k mod 8
- Fixed: Partition For, then a Resequencer on a simulated clock
- Broken: 208 invalid transitions. Fixed: none
**Arjun:** How does the repo show this?

**Maya:** A seeded generator starts an order every three milliseconds, for three hundred orders and nine hundred events. A hundred and fifty events are retried from the second region, and ninety three of those reach the broker after a later event. Broken hands the kth arriving event to worker k mod eight. Fixed routes each event with Partition For, by order ID, through a Resequencer ticked every five milliseconds.

**Arjun:** And the numbers?

**Maya:** Broken made two hundred and eight invalid transitions, sent a hundred and thirty three shipped emails for unpaid orders, and left a hundred and thirty three orders in the wrong state. Fixed: zero, zero, zero, and it finished within six milliseconds of the broken pool.

## The cost and the alternatives
<!-- show: points -->
- Longest lag: 81 milliseconds fixed, 13 broken
- Partitioning alone: still 131 invalid transitions from retries
- Single global consumer: correct, but 3.6 seconds behind
- Persist each order's next expected sequence with the offsets
**Arjun:** What does correctness cost?

**Maya:** Latency for early events. The longest broker to applied lag went from thirteen milliseconds to eighty one, because an event that arrives before its predecessor waits for it instead of being applied and rejected at once.

**Arjun:** Did the demo try the simpler options?

**Maya:** Two of them. Key partitioning without the resequencer still made a hundred and thirty one invalid transitions, all from the retries. A single global consumer with a resequencer was correct, but events arrive about five times faster than one worker can handle, so it ended three point six seconds behind. One caution for production: the resequencer state lives in memory here. A real consumer must persist each order's next expected sequence number with its offsets, and still apply events idempotently.

## What to remember
<!-- show: points -->
- Customers need each order in order, not all events in order
- Partition by the entity key for per-key ordering
- Sequence numbers from the producer catch upstream reordering
- Gap timeout plus repair from the source of truth
**Arjun:** So partitioning fixes our own race, and sequence numbers fix the races that happen before the broker.

**Maya:** Exactly. Only the producer knows the true order, so it has to write it down. Pick a gap timeout longer than your normal retry delay, here sixty milliseconds against a hundred, but short enough to notice a stuck order. And if you ever change the partition count, drain first, or rely on the sequence numbers to catch the overlap.

**Arjun:** Key by order, number every event, buffer the early ones, repair the lost ones.

**Maya:** That's it. The main page links to the per key ordering pattern in Go.
