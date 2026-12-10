# Write-Behind (Write-Back) Cache

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the write-behind cache pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## The counter that melts the database
<!-- show: title -->
**Arjun:** Maya, our page view counter is killing the database. Every view does an update on the same few rows, and on a busy day the writes queue up and everything slows down. But honestly, we only care about the latest count per page.

**Maya:** That last sentence is the key. If only the newest value per key matters, you don't need to send every update to the store. You can keep the value in memory, acknowledge right away, and write it to the database later in batches. That's a write-behind cache, sometimes called write-back.

**Arjun:** Later meaning when?

**Maya:** Either on a timer, say every few seconds, or as soon as enough keys have changed to fill a batch. Whichever comes first.

## How the flow works
<!-- show: diagram 1 -->
**Maya:** Look at the diagram from the left. The app calls Set with a key and value, and it returns immediately. The value goes into the in-memory cache, and the key is marked dirty.

**Arjun:** What's the dirty set for?

**Maya:** It's the list of keys that changed since the last flush. Notice it says last write wins. If page one changes five hundred times between flushes, it's still one entry in the dirty set, holding the newest count. That's coalescing.

**Arjun:** And the flusher at the bottom?

**Maya:** A background goroutine. It wakes up on the ticker or when the batch is full, takes up to a maximum number of dirty keys, and sends them to the store with one Put Batch call. One round trip for many keys.

**Arjun:** The dotted line says on error, re-queue unless a newer write exists. Why the exception?

**Maya:** Say the batch held page one equals ten, and the store failed. Meanwhile someone set page one to eleven. If you blindly put ten back in the dirty set, you'd overwrite eleven with an older value. So only keys that weren't written again get re-queued.

## The durability caveat
<!-- show: points -->
- Acknowledged but unflushed writes die with the process
- Other readers of the store see stale data until a flush
- The caller never learns a later flush failed
- A long store outage grows memory without bound
**Arjun:** Hang on. If the process crashes between flushes, what happens to those writes?

**Maya:** They're gone. You told the client OK, and then lost the data. That's the price. Write-behind trades durability for write latency and throughput. For view counts, losing a few seconds of increments is fine. For a payment, it's a disaster.

**Arjun:** Anything else that bites?

**Maya:** Three things. Other services reading the database directly see stale values until the next flush. Errors are deferred, so the caller that wrote the value never learns its write ultimately failed. And if the store is down for a long time, the dirty set keeps growing in memory. You need backpressure to bound it.

**Arjun:** So the store load stays flat even when traffic spikes?

**Maya:** Roughly, yes. With coalescing, the store sees at most one write per dirty key per flush, no matter how many updates happened in between. A hot key updated ten thousand times costs the same as one updated twice. That's why it smooths write spikes so well.

## What the Go demo does
<!-- show: points -->
- New starts a flusher goroutine driven by a ticker or a kick
- Set writes to the read map and the dirty set
- Flush sends batches in order, one flush at a time
- Crash reports how many acknowledged writes were lost
**Arjun:** What does the repo's code look like?

**Maya:** New takes a store and a config and starts a flusher loop. It wakes on a ticker, or on a test channel so tests stay deterministic, and on a kick that Set sends once the dirty set reaches Max Batch. Set writes into the data map for reads and into dirty, and counts a coalesce whenever it overwrites an unflushed value.

**Arjun:** How does it keep batches in order?

**Maya:** Flush takes up to Max Batch keys, releases the main lock, and calls Put Batch. A separate flush mutex lets only one flush run at a time. It repeats until nothing is dirty. Close stops new writes, stops the goroutine so it doesn't leak, and does one final flush.

**Arjun:** And the example?

**Maya:** It simulates ten thousand page views across twenty pages. They collapse into twenty dirty keys and one batched write. Then the store fails a flush, keys get re-queued, and the retry succeeds. Finally it writes seven new keys and calls Crash, which reports seven acknowledged writes lost.

## Making it safe enough
<!-- show: points -->
- Export the dirty count as a metric: it is data at risk
- Pair it with a write-ahead log to survive crashes
- Use write-through when every write must be durable
- Add backpressure when the store can't keep up
**Arjun:** Can I make it safer without giving up the speed?

**Maya:** A few ways. First, watch the Dirty function and export it as a metric. It tells you exactly how much data is at risk right now. Second, append each write to a write-ahead log first, and flush to the store from the log. Then a crash replays the log instead of losing data.

**Arjun:** At that point, why not just use write-through?

**Maya:** If every write must be durable and you can afford store latency on each one, you should. Write-through is simpler to reason about. The log approach is for when you need both durability and the batching.

## When to use it and when not to
<!-- show: points -->
- Good for counters, presence, analytics, leaderboards
- Good when the data can be rebuilt or replayed
- Avoid for payments, orders and user content
- OS page caches and RAID controllers work this way
**Arjun:** So what's a clean rule for when to reach for it?

**Maya:** High frequency writes that are loss tolerant or rebuildable. Counters, analytics, presence, last seen timestamps, leaderboards, caches of derived state. Avoid it for anything that must survive a crash once acknowledged, like payments, orders or user content.

**Arjun:** Does anything I use every day work this way?

**Maya:** Your operating system. A write call returns once the data is in the page cache, and the kernel flushes dirty pages later. Fsync exists precisely because of this caveat. CPU caches and RAID controllers in write-back mode do the same, and the controllers add battery or flash backed cache to survive power loss. Hazelcast and Oracle Coherence offer it too.

## What to remember
<!-- show: points -->
- Acknowledge in memory, flush dirty keys in batches
- Coalescing turns many updates into one write per key
- Re-queue failed keys unless a newer write exists
- Unflushed writes are lost on crash: choose data carefully
**Arjun:** Let me play it back. Writes land in memory and return immediately. Dirty keys get flushed in batches on a timer or when the batch fills, and repeated writes to one key collapse into one. The cost is that a crash loses whatever wasn't flushed.

**Maya:** Exactly. Re-queue failures carefully so newer values win, bound the dirty set, and only use it for data you can afford to lose or can rebuild. For everything else, look at write-through or a write-ahead log.
