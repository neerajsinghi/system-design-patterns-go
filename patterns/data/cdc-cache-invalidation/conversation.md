# CDC Cache Invalidation

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the CDC cache invalidation pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The price that wouldn't update
<!-- show: title -->
**Arjun:** Maya, finance repriced a thousand products last night with a batch job, and the site kept showing old prices for an hour. Our code always updates the database and then deletes the cache key. How did that fail?

**Maya:** Because the batch job doesn't run your code. App-driven invalidation only covers writers that know about the cache. An admin script, a batch job, another service sharing the table, a backfill or a migration all write the database directly. Their keys stay stale until the T T L expires, and nothing tells you which ones.

**Arjun:** So I add invalidation to the batch job too?

**Maya:** That fixes this writer, not the next one. And there's a second weak spot that no amount of discipline fixes: a race.

## The delete-then-stale-set race
<!-- show: points -->
- Reader misses and reads version 1, then stalls
- Writer commits version 2 and deletes the key
- Reader wakes up and stores version 1
- The delete already happened, so stale data lives until TTL
**Arjun:** What race?

**Maya:** A reader misses the cache and reads version one from the database. Then it stalls, a garbage collection pause or a slow network. Meanwhile a writer commits version two and deletes the cache key. Now the reader wakes up and stores version one in the cache.

**Arjun:** And the delete has already happened.

**Maya:** Right, so nothing will ever remove that stale value. It's served until the T T L runs out. In the example, with a sixty second T T L and one read per second for two minutes, sixty of one hundred and twenty reads serve the old price. Lowering the T T L only shortens the damage while costing hit rate.

## Following the change log
<!-- show: diagram 1 -->
**Maya:** This diagram shows the fix. Start at the top. The reader misses, reads one hundred dollars at version one from the database, and stalls. Then any writer, app, batch job or script, updates the price to one hundred and twenty.

**Arjun:** The writer doesn't touch the cache?

**Maya:** No. The database appends the change, with version two, to its own change log. A CDC invalidator tails that log and calls invalidate on the cache with version two. And the cache doesn't just delete the key: it leaves a tombstone that says version two.

**Arjun:** So when the stalled reader finally tries to set the old price at version one?

**Maya:** Rejected, because version one is older than tombstone two. The next Get misses and refills one hundred and twenty at version two. In the example, that's zero of one hundred and twenty stale reads.

## Why this design holds up
<!-- show: points -->
- Every committed write is in the log, whoever made it
- Set is a compare-and-set on the row version
- Tombstones reject late sets of older versions
- Duplicates and replays are no-ops, so at-least-once is fine
**Arjun:** Why is the log the right source of truth?

**Maya:** Every committed change already goes into the database's log, in commit order: the MySQL binlog, the Postgres write-ahead log. So any write, from any path, is seen. Then the versioning makes it safe. Each entry carries the row version it was read at, and Set is a compare-and-set that's rejected if the cache already holds that version or newer.

**Arjun:** What about duplicates? Change streams redeliver after restarts.

**Maya:** That's the nice part. Because every operation compares versions, a duplicate or replayed change can never move an entry backwards. So the invalidator needs no exactly-once machinery. The row version is the dedup key.

## What the Go demo does
<!-- show: points -->
- An in-memory DB appends every write to a log under one lock
- The cache stores value, version, tombstone and expiry
- The invalidator polls the log and keeps its position
- A Scheduler replays the race in a fixed order, every run
**Arjun:** How is it built in the repo?

**Maya:** NewDB is an in-memory table. Write and Delete change the row and append a change record under the same lock, so the log order is the commit order and the version is a log sequence number. ChangesSince is the CDC feed. The cache stores value, version, tombstone and expiry, and an option turns versioning off to show the broken before picture.

**Arjun:** And the invalidator?

**Maya:** It keeps the last version it applied, and Poll applies a batch of changes. Delete mode tombstones changed keys. Update mode writes the new value at its version, so readers keep hitting. Rewind replays from an earlier offset, like after a restart. And a Scheduler runs scripted steps strictly in order, so the race reproduces identically every run instead of hoping goroutines interleave badly.

## The batch job and lag
<!-- show: points -->
- App-driven invalidation left 1,000 stale keys; CDC left 0
- Delete mode needed 1,050 database reads to refill; update mode none
- Poll every 100 ms: max lag 90 ms
- A consumer slower than the write rate falls further behind
**Arjun:** Does it fix my batch job?

**Maya:** The example has five thousand cached products. The app updates fifty through its own code, and a batch job reprices a thousand directly. App-driven invalidation leaves one thousand stale keys. The CDC invalidator applies all one thousand and fifty changes and leaves zero.

**Arjun:** So staleness is gone?

**Maya:** Not zero, bounded. Staleness is now the consumer's lag. Polling every hundred milliseconds gives a max lag of ninety milliseconds. Polling every second, about a second. A consumer capped at fifty changes a second, against one hundred writes a second, falls behind to about five seconds, and keeps getting worse. The oldest stale read always stayed within the lag metric. So alert on lag, and you have bounded staleness.

## Costs and when not to use it
<!-- show: points -->
- Another moving part: connector, topic, consumer, offsets
- The version check must run inside Redis or Memcached atomically
- Row changes need mapping to derived keys like lists or pages
- Bad: one owner with a short TTL, or read-your-own-writes needs
**Arjun:** What's the price?

**Maya:** Another moving part: a connector like Debezium, a topic in Kafka, a consumer with offsets and monitoring. Every cached value must carry its row version, and in Redis or Memcached the check must run server-side, with a Lua script or memcached's CAS. Tombstones expire too, so their T T L must comfortably exceed your slowest read-then-set.

**Arjun:** And derived data?

**Maya:** The log speaks in rows, so lists, aggregates or rendered pages need a mapping from row to keys. Skip this when one service owns the data and a short T T L is fine. And CDC is asynchronous, so if a writer must see its own update immediately, invalidate synchronously too, or read from the database.

## What to remember
<!-- show: points -->
- Writers forget, and invalidation races; the commit log doesn't
- Version every entry; Set is a compare-and-set
- Tombstones block the late stale set
- Staleness equals consumer lag, so monitor it
**Arjun:** Let me summarise. Let the commit log drive invalidation so every writer is covered, version every cache entry, and leave tombstones so a late stale set gets rejected.

**Maya:** Yes. Duplicates are harmless because versions only move forward, and your staleness window is exactly the invalidator's lag.

**Arjun:** Facebook did something like this, right?

**Maya:** They ran McSqueal, which read MySQL commit logs and issued memcache deletes, and their memcache leases solved the stale set race. Tombstone versions here do the same job.
