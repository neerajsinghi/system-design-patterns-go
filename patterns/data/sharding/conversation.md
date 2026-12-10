# Sharding

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the sharding pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## One node isn't enough
<!-- show: title -->
**Arjun:** Maya, our orders database is running out of disk, and the write rate is more than the primary can absorb. We already added read replicas. They didn't help at all.

**Maya:** They can't. Every replica still stores everything, and every write still goes to one leader. Replicas scale reads, not data size or writes. For that you need to split the data so each node owns only a part of it. That's sharding.

**Arjun:** So I split by something and route each key to a shard. What's the hard part?

**Maya:** The routing function. It decides your load balance, what range queries cost, and how much data moves when you add capacity. There are three common choices: plain hashing, hash slots, and ranges.

## Hash versus range, side by side
<!-- show: diagram 1 -->
**Maya:** Look at the top half of the diagram. Hash sharding takes the hash of the key modulo four. Sequential order IDs get scattered evenly across all four shards, whatever their pattern.

**Arjun:** And the bottom half?

**Maya:** Range sharding. Each shard owns a contiguous slice: shard zero up to order ten thousand, shard one from ten to twenty thousand, and so on. Shard three owns everything from thirty thousand up to infinity, and the arrow label says it: every new order lands there.

**Arjun:** Because order IDs only go up.

**Maya:** Exactly. Sequential keys like timestamps or auto-increment IDs pile onto the tail shard. The dotted arrow shows the fix: split shard three at forty thousand, and only the upper half moves to a new shard four.

## Range queries and hotspots
<!-- show: points -->
- Hash spreads evenly but destroys key order
- A range scan on hash shards asks every shard
- Range shards answer scans from overlapping shards only
- Sequential keys turn the last range shard into a hotspot
**Arjun:** So hash sharding wins on balance. What does it lose?

**Maya:** Ordering. If you ask for orders twelve thousand to twelve thousand one hundred, hash sharding has no idea where they are, so it scatter-gathers to every shard. Range sharding knows they all live on one shard and asks only that one.

**Arjun:** So it's balance versus scans.

**Maya:** And it depends on your queries. If most queries filter by one tenant or one user, choose that as the shard key, and each query hits one shard either way. If you do time range scans, ranges are attractive, but beware the hot tail. Plain modulo hashing also needs no routing metadata at all, while ranges need a range map that every router agrees on.

## Adding a shard
<!-- show: points -->
- Hash mod N: going from four to five moves about eighty per cent
- Hash slots: move whole slots, about twenty per cent
- Range split: move only the split range
- Measure data movement before you choose
**Arjun:** What happens when I add a fifth shard?

**Maya:** With hash modulo N, almost everything moves. Going from four to five remaps about N over N plus one of the keys, so roughly eighty per cent. That's a mass reshuffle.

**Arjun:** That sounds terrible. How does Redis Cluster avoid it?

**Maya:** Hash slots. Keys hash into a fixed sixteen thousand three hundred and eighty-four slots, and a table maps slots to shards. Adding a shard means each existing shard hands over its excess slots, so only about twenty per cent of keys move, and none move between old shards. Hash tags, a part of the key in curly braces, let related keys like a user's cart and profile share a slot. Consistent hashing gets a similar result another way.

## What the Go demo does
<!-- show: points -->
- Forty thousand sequential orders on four shards
- Scan of one hundred keys: four shards versus one
- Ten thousand new orders all hit the last range shard
- Fifth shard: eighty, twenty and twenty per cent moved
**Maya:** The example loads forty thousand orders with sequential IDs into a Cluster, once with a Hash Router and once with a Range Router. Both start perfectly balanced at ten thousand per shard. A scan of one hundred keys queries four shards with hashing and one shard with ranges.

**Arjun:** Then new orders arrive?

**Maya:** Ten thousand more. Hash stays balanced at twelve and a half thousand each. Range puts all ten thousand on the last shard, which now holds twenty thousand. Then it adds a fifth shard. Hash modulo N moves about forty thousand of fifty thousand keys. The Slot Router moves about ten thousand. And splitting the hot range shard at forty thousand moves exactly ten thousand, leaving five shards of ten thousand each.

**Arjun:** And Split doesn't mutate the router?

**Maya:** No, it returns a new router, copy on write, so existing shard numbers never change and only the upper half's keys move. Reshard then moves every key whose shard changed.

## Costs that come with any scheme
<!-- show: points -->
- Cross-shard transactions and joins become distributed problems
- A single hot key can't be split by either scheme
- Online resharding needs copy, dual write, then cut over
- Routing metadata must be stored and kept consistent
**Arjun:** Once I've picked a scheme, am I done?

**Maya:** Not quite. Some costs come with any sharding. Transactions and joins across shards become distributed problems, needing two-phase commit or sagas. Uniqueness constraints get harder. And a single hot key, like one viral product, still lives on one shard whatever scheme you pick. That needs sharded counters or salting.

**Arjun:** And moving data live?

**Maya:** The demo's Reshard is stop-the-world for clarity. Production systems copy in the background, dual-write, then cut over. They move the same amount of data, just without downtime. Range routing also needs its range map stored and kept consistent.

## Don't shard yet
<!-- show: points -->
- Try vertical scaling, replicas, caching or archiving first
- Sharding is hard to undo
- MongoDB, Bigtable, CockroachDB, Vitess and Redis all shard
**Arjun:** So when should we actually do it?

**Maya:** When data volume or write throughput truly exceeds one node, and most queries can be answered by one shard. Before that, try a bigger machine, replicas, caching, or archiving old data. Sharding is hard to undo, and it makes cross-entity queries much harder.

**Arjun:** Who does it well?

**Maya:** MongoDB supports both hashed and ranged keys. Bigtable, HBase and CockroachDB split ranges automatically. Vitess shards MySQL at YouTube. Cassandra and DynamoDB hash the partition key, and Redis Cluster uses exactly the hash slot scheme from the demo.

## What to remember
<!-- show: points -->
- Hash for even load, range for cheap scans
- Sequential keys make range shards hot at the tail
- Hash slots move only what the new shard takes
- Pick a shard key most queries filter by
**Arjun:** Let me sum up. Hashing balances load but scatters range scans. Ranges keep scans cheap but sequential keys pile up on the tail, so you split. Never use plain modulo N if you'll grow; use hash slots or consistent hashing. And pick a shard key most queries already filter by.

**Maya:** That's it. Consistent hashing and scatter-gather, linked on the main page, are the natural next steps.
