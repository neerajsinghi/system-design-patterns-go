# Transactional Outbox

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the transactional outbox pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, we have a weird bug. Finance sees an order in the database, but the shipping service never heard about it. The order handler saves the order, then publishes an order placed event to the broker. Somewhere in between, the event vanished.

**Maya:** That's the dual-write problem. You're writing to two different systems, the database and the broker, and there's no transaction that covers both. Your process probably crashed or the publish failed right after the commit. The order exists, but nobody downstream ever hears about it.

**Arjun:** So I'll publish first, then commit.

**Maya:** Then you get the opposite bug. The publish succeeds, the commit fails, and downstream acts on an order that doesn't exist. Either order of the two writes can fail halfway.

## Why not a distributed transaction?
<!-- show: points -->
- Write, then publish: the event can be lost
- Publish, then write: the event can describe a phantom order
- Two-phase commit across DB and broker: rarely available, slow
- The outbox turns two writes into one local transaction
**Arjun:** Can't I use two-phase commit across the database and the broker?

**Maya:** In practice, distributed transactions across a database and a broker are usually unavailable, or too slow to put on every order. The outbox avoids the problem instead of solving it head on.

**Arjun:** How?

**Maya:** You write the event into an outbox table in the same database, in the same local transaction as the business change. Now the order row and its event row are committed atomically. Both exist or neither does. A separate process, the relay, later reads unpublished outbox rows in order, publishes them, and marks them as published.

## Walking through the diagram
<!-- show: diagram 1 -->
**Maya:** Here it is end to end. The order service begins a transaction, inserts the order, inserts outbox row number one, and commits. That's one atomic step against one database.

**Arjun:** And then the relay loop?

**Maya:** Every interval, the relay selects unpublished rows ordered by ID, and publishes number one to the broker. The consumer processes it. Now look at the note: the relay crashes before marking row one as published.

**Arjun:** So on restart it still sees row one as pending.

**Maya:** Exactly. It selects again, finds number one still unpublished, and publishes it again. The consumer sees an ID it already processed and ignores the duplicate. Only then does the relay update the outbox row to published. Nothing was lost, but something was delivered twice.

**Arjun:** Why does the relay sort by ID? Couldn't it publish whatever it finds?

**Maya:** Order matters downstream. If order placed and order cancelled for the same order are published in the wrong order, a consumer could end up with a cancelled order that comes back to life. Reading in ID order, and stopping at the first failure, keeps events in the order they were committed.

## At-least-once is the contract
<!-- show: points -->
- A crash between publish and mark causes a re-publish
- Delivery is at least once, never exactly once
- Consumers deduplicate using the outbox row ID
- Every consumer must be idempotent
**Arjun:** So I traded a lost event for a duplicate event?

**Maya:** Yes, and that's a much better trade. A lost event is silent data corruption. A duplicate is something the consumer can detect. Duplicates are part of the contract: delivery is at least once, and every consumer deduplicates using the outbox row ID.

**Arjun:** What if the broker is just down for ten minutes?

**Maya:** The rows sit in the outbox as pending. The relay keeps trying, and once the broker comes back, it publishes them all in order. Nothing is lost, because the source of truth is the database row.

## What the Go demo does
<!-- show: points -->
- DB With Tx stages writes and discards them on error
- Place Order writes the order and an outbox row together
- Relay Once publishes in ID order, stops at the first failure
- After Publish is a hook to simulate a crash
**Arjun:** How does the repo model this without a real database?

**Maya:** There's an in-memory DB with an orders table and an outbox table. DB dot With Tx runs a function as an all-or-nothing transaction. If the function returns an error, the staged writes are discarded. Place Order calls Put Order and Add Outbox inside one transaction.

**Arjun:** And the relay?

**Maya:** Relay Once publishes pending rows in ID order and stops at the first failure, so a later event is never published before an earlier one. Relay dot Run repeats that on a ticker. After Publish is a fault-injection hook that crashes the relay between publishing and marking. A Dedup Consumer remembers IDs and counts duplicates.

**Arjun:** And the example shows what?

**Maya:** Two orders commit with their outbox rows. A third, duplicate order is rolled back, so there's no row and no event. The first relay pass runs while the broker is down, and nothing is lost. Then a crash after publishing produces a duplicate that the consumer ignores.

## The operational gotchas
<!-- show: points -->
- Latency equals the polling interval
- Change data capture reads the write-ahead log instead
- Two relays can double publish and reorder
- Published rows must be deleted or archived
**Arjun:** What bites people in production?

**Maya:** First, latency equals the polling interval. If you poll every second, events are up to a second late. Change data capture, reading the database's write-ahead log with something like Debezium, avoids polling and lowers latency.

**Arjun:** Can I run three relays for high availability?

**Maya:** Careful. Two relays polling the same rows would double publish and could reorder. Run one active relay with leader election, or use select for update skip locked with per-key ordering, or partition the outbox. Also, the table grows forever unless you delete or archive published rows. And this demo orders globally, when most systems only need order per aggregate key.

## When to use it
<!-- show: points -->
- Use it when a state change and its event must not diverge
- Orders, payments, sign-ups and every saga step
- Skip it if the database is the event log itself
- Skip it for best-effort events like a metrics ping
**Arjun:** So should every event go through an outbox?

**Maya:** Every event where the state change and the announcement must not diverge. Order placed, payment captured, user signed up, and any saga step.

**Arjun:** And when is it overkill?

**Maya:** If you use event sourcing, the database already is the event log. If the event is best effort, like a metrics ping, losing one is fine. And if you have no local transactional store to put the outbox in, the pattern doesn't apply.

## What to remember
<!-- show: points -->
- Write the business change and the event in one transaction
- A relay publishes outbox rows in order and marks them
- Expect duplicates and deduplicate by row ID
- Run one active relay and clean up old rows
**Arjun:** Let me say it back. Never write to the database and the broker separately. Write the event as a row in the same transaction, and let a relay publish it later.

**Maya:** And accept at least once delivery, so consumers deduplicate by ID.

**Arjun:** Plus one active relay, and a cleanup job for old rows.

**Maya:** That's it. The saga pages and the idempotency key page, linked from the main page, show where the outbox fits in a bigger flow.
