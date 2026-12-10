# Sharded Counters

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the sharded counters pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The viral post
<!-- show: title -->
**Arjun:** Maya, a post went viral last night and the likes endpoint fell over. Each like is just an update that adds one to a row. The database wasn't even busy overall, but that one row was a disaster.

**Maya:** That's a hot spot. Every increment of that row serialises on its row lock, or lands on one partition. Many stores even cap writes per key or per document. So throughput hits a ceiling, and adding hardware doesn't help, because all the writes are fighting over one thing.

**Arjun:** And it's not just databases?

**Maya:** No. In memory, every core fights over the same cache line. Same disease, smaller scale.

## Split one counter into many
<!-- show: diagram 1 -->
**Maya:** The fix is in this diagram. Instead of one likes row, you keep N shards: likes number zero, likes number one, likes number two. Each writer adds one to a random shard. Notice two writers happen to pick shard one, and that's fine. Mostly, writes are spread out and don't contend.

**Arjun:** And reading the total?

**Maya:** The arrows at the bottom: a read sums all the shards to get total likes. So you trade cheap, parallel writes for reads that cost N lookups.

**Arjun:** Is the sum accurate?

**Maya:** Approximately, while writes are in flight. You read shard zero, then shard one, and meanwhile someone added to shard zero. So it's not a point-in-time snapshot. For likes, nobody cares if the number is off by a few for a second.

## What the Go demo does
<!-- show: points -->
- Counter: in-process shards, each an atomic padded to 64 bytes
- Distributed: shards are rows named name, hash, index, in any RowStore
- Value fails if any shard read fails, rather than undercount
- MemStore makes each row write hold a lock to model contention
**Arjun:** What's in the repo?

**Maya:** Two flavours. The first is called Counter, for in-process use. Each shard is an atomic integer padded to sixty four bytes, so shards sit on separate cache lines and cores don't false-share. Add picks a shard with the lock-free random function from the standard library, and Value sums the shards.

**Arjun:** Why does padding matter?

**Maya:** Without it, two shards can share a cache line. Then two cores writing different shards still invalidate each other's cache, and you've rebuilt the contention you were trying to remove.

**Arjun:** And the second flavour?

**Maya:** Distributed. Shards are rows named after the counter plus a hash sign and the shard number, in any store that offers an atomic increment and a get. Its Value reads every row and returns an error if any shard can't be read. A silently low count would be worse than an error.

## The speedup
<!-- show: points -->
- 20 concurrent writers, rows that take 2 ms per update
- 100 increments: about 250 ms on 1 shard
- The same 100 increments: about 29 ms on 20 shards
**Arjun:** Does it actually help that much?

**Maya:** The example makes contention real. A store called MemStore holds each row for a write cost, two milliseconds in the demo. Twenty concurrent writers do one hundred increments in total. On one shard, that takes about two hundred and fifty milliseconds, because every write waits its turn. On twenty shards, it takes about twenty nine milliseconds.

**Arjun:** Twenty shards, but it's only about eight or nine times faster. Why not twenty?

**Maya:** Because each write picks a shard at random. With twenty writers and twenty shards, some writers land on the same shard at the same moment and wait for each other, like the two writers on shard one in the diagram. Random spreading removes most contention, not all of it. That's why the README says roughly.

**Arjun:** So write throughput scales roughly with shard count.

**Maya:** Roughly, yes. There's a test that checks the speedup, and benchmarks that compare a single atomic with the padded sharded counter.

## What it costs you
<!-- show: points -->
- Reads cost N lookups: cache them or roll them up
- No exact limits like stop at 100 without reading every shard
- Growing shards is easy; shrinking means merging rows
- Too many shards waste storage and slow reads
**Arjun:** What's the catch on the read side?

**Maya:** Every read is N lookups. With twenty shards, showing a like count is twenty reads. So you cache the total, or roll it up periodically into a materialized total.

**Arjun:** Could I use this for an API quota? Stop at one hundred requests?

**Maya:** Only roughly. You can't enforce a limit exactly without reading every shard, and by the time you've summed them, more writes have landed. Rough quotas are fine. Hard limits are not.

**Arjun:** And changing the shard count later?

**Maya:** Growing is easy, because old rows keep their values and new writes just spread wider. Shrinking means merging rows. And don't go overboard: too many shards waste storage and make every read slower.

## When not to use it
<!-- show: points -->
- Good: likes, views, downloads, metrics, rough quotas
- Bad: inventory you must not oversell, account balances
- Bad: modest write rates that one row handles fine
- Huge analytics volume: batch in memory and flush instead
**Arjun:** So when should I avoid it?

**Maya:** When you need exact, strongly consistent reads tied to the write. Inventory you must not oversell, or balances. Also when your write rate is modest enough for one row: then sharding is pure overhead.

**Arjun:** And for really massive analytics counts?

**Maya:** Batching increments in memory and flushing periodically, which is write-behind, can be cheaper still. You do one write for thousands of increments, at the cost of losing whatever was buffered if the process dies.

**Arjun:** Can I combine ideas? Shard the writes, but keep reads cheap?

**Maya:** That's the usual setup. Writes go to the shards, and a periodic job sums them into a materialized view. The like count on the page is then one cheap read that lags a little behind, which is exactly the kind of staleness a like count can tolerate.

## Where you've seen it
<!-- show: points -->
- Firestore recommends distributed counters for its write limit
- App Engine Datastore docs popularised sharding counters
- DynamoDB suggests random key suffixes for hot partitions
- Java's LongAdder: striped cells, summed on read
**Arjun:** Is this a real thing people do, or a clever trick?

**Maya:** Very real. Google Cloud Firestore documents distributed counters as the recommended workaround for its per-document write rate limit. The Google App Engine Datastore docs popularised the name sharding counters. DynamoDB's hot partition guidance recommends write sharding with random key suffixes.

**Arjun:** And in process?

**Maya:** Java's LongAdder is the same idea: striped cells, summed on read. The repo's Counter type is basically that, in Go.

## What to remember
<!-- show: points -->
- One hot counter caps throughput, whatever the hardware
- Write to a random shard, read by summing all shards
- Reads are N lookups and only approximately consistent
- Never use it where an exact count must gate the write
**Arjun:** Let me summarise. One hot row is a ceiling. Spread writes over N shards, sum them on read, and accept a slightly fuzzy total.

**Maya:** Yes. And make the read honest: if a shard can't be read, return an error rather than a low number. Then cache the total, because reads got more expensive.

**Arjun:** Likes, yes. Bank balances, no.

**Maya:** Exactly. If being a little off is fine, shard it. If being off is a bug, don't.
