# Materialized View

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the materialized view pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The dashboard that scans everything
<!-- show: title -->
**Arjun:** Maya, our revenue dashboard runs a group by customer, with a count and a sum, over the whole orders table on every page load. It scans millions of rows to produce a handful, and it fights with checkout traffic.

**Maya:** Have you tried caching it?

**Arjun:** We did. It goes stale. Then we recomputed it every ten minutes, and now it's stale and still expensive.

**Maya:** That's the classic case for a materialized view. Store the query result as its own table, and keep it current incrementally from the base table's change stream. Each change costs constant work, no matter how big the table gets.

## Deltas from a change stream
<!-- show: diagram 1 -->
**Maya:** In this diagram, the app writes to the orders table. Change data capture emits every change with a log sequence number, the operation, and the row before and after. The Apply step looks at the sequence number first. If it's less than or equal to the last one applied, skip it. If it jumps ahead by more than one, that's a gap error.

**Arjun:** Why is a gap an error rather than a warning?

**Maya:** Because a silently missed change corrupts the view forever. Duplicates are harmless, so at-least-once delivery is fine. Holes are not. Then the delta: retract the before row with minus one, assert the after row with plus one. The dashboard reads the view. And the dotted line is a full recompute, used as a test oracle or to rebuild from scratch.

**Arjun:** Where does that change stream come from in real life?

**Maya:** In the demo, the table emits each change in the same critical section as the write, so the log is exactly the commit order. In production it would be a Debezium, Kafka or logical replication consumer.

## Insert, update, delete
<!-- show: points -->
- Insert: add the new row's contribution
- Delete: subtract the old row's contribution
- Update: subtract the old, add the new
- Covers moves between groups and filter changes
**Arjun:** Walk me through an update. That seems like the tricky one.

**Maya:** It's just a delete plus an insert. Say an order moves from acme to globex. Retracting the before row takes one order and its amount off acme. Asserting the after row adds them to globex. Cancelling an order works the same way: the revenue only sums non-cancelled orders, so the after row contributes zero revenue.

**Arjun:** Does that work for every aggregate?

**Maya:** No, and that's a common trap. Sum, count, and average through sum and count are easy. Min, max and distinct need extra state, because when you delete the current maximum, you don't know what the next one is without keeping more data.

## What the Go demo does
<!-- show: points -->
- Ten thousand orders across three customers
- Four live changes, four deltas, recompute matches
- A redelivered change is ignored
- A skipped change triggers a gap error
**Maya:** The example bulk loads ten thousand orders across three customers into a Table, and the View catches up. Then four live changes arrive: a new order for acme, a cancellation, a move from acme to globex, and a delete. The view applies only four deltas, and a full Recompute scanning all ten thousand rows gives the same answer.

**Arjun:** And the failure cases?

**Maya:** Re-applying the last change is ignored, the view stays at the same sequence number. A consumer that skips one event and delivers the next gets a change stream gap error. The test suite also runs three thousand random inserts, updates and deletes and checks the incremental view always equals the recompute.

## Feeds without joins
<!-- show: diagram 2 -->
**Arjun:** Does this only apply to aggregates?

**Maya:** It applies to joins too. Look at the second diagram. On top, the normalised path: a home feed joins users, posts, follows and likes on every read. In the demo, one fan's twenty item feed costs forty-seven lookups and over two thousand rows. Most of those are like rows being counted.

**Arjun:** And the bottom path?

**Maya:** The Feed View consumes the change stream and keeps one row per viewer and post, sorted newest first, with the author's name, avatar and like count embedded. Reading the feed is one lookup and twenty rows. The join happens once per write instead of once per read. But look at the labels on that arrow: a post writes one row per follower, and a rename writes posts times followers rows.

## The write amplification bill
<!-- show: points -->
- A new post writes one row per follower: one thousand rows
- A rename rewrote thirty-one thousand rows
- Embedded likes: one like rewrites a thousand rows
- Embed what rarely changes, reference what changes often
**Arjun:** Thirty-one thousand rows for a rename? That's a one-row update in the normalised tables.

**Maya:** That's the bill you sign up for. In the demo, the chef has thirty-one posts and a thousand followers, so the rename rewrites thirty-one thousand rows. Likes are worse. With the like count embedded, every like rewrites a thousand copies. Building the view wrote over three million rows embedded, against eighty-three thousand with likes referenced.

**Arjun:** So reference the like count instead?

**Maya:** Yes. Keep one counter row per post and look it up by key at read time. The feed read becomes twenty-one lookups and forty rows, still no join. The rule of thumb: embed what's read often and changes rarely, like a name, and reference what changes often, like likes.

## When not to use it
<!-- show: points -->
- Asynchronous views lag behind the base table
- Skip it if the query is already cheap
- Must be exact inside the transaction: compute it there
- Huge accounts: pull at read time instead of fanning out
**Arjun:** Any reason not to do this everywhere?

**Maya:** Several. Asynchronous views are eventually consistent, so readers see a lag, and during a big fan-out like a rename, some feeds show the old name and some the new one. If the query is already cheap, you're paying extra storage and write work for nothing. If results must be exact within the writing transaction, compute them in the transaction or use the database's synchronous indexed views.

**Arjun:** And for celebrities?

**Maya:** One post becomes millions of row writes. Real feeds pull those posts at read time instead, which the fan-out feed pattern covers.

## What to remember
<!-- show: points -->
- Store the query result, update it with deltas
- Skip duplicates, refuse gaps
- Feed rows move join cost from reads to writes
- Keep a full recompute as your safety net
**Arjun:** Let me sum up. Keep the answer as a table, feed it from an ordered change stream, retract the old row and assert the new one. Ignore duplicates, stop on gaps. And with feed rows, I trade a join on every read for fan-out on every write.

**Maya:** Exactly. And because the view is derived, you can always rebuild it with a full recompute. CQRS and the fan-out feed, linked from the main page, take this further.
