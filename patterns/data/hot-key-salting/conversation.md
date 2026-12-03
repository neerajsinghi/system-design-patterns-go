# Hot-Key Salting

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the hot-key salting pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## One viral post
<!-- show: title -->
**Arjun:** Maya, a celebrity posted last night and our likes table started throttling. The weird part is the table had plenty of spare capacity. We even raised provisioned throughput and nothing changed. And likes on completely unrelated posts were rejected too.

**Maya:** That's a hot key. Stores like DynamoDB, Cassandra, Bigtable, or a Kafka topic hash each partition key to exactly one partition, and each partition has its own ceiling. DynamoDB documents roughly a thousand write units per second per partition. Every like for that post hashes to the same place.

**Arjun:** So adding capacity doesn't help because the key still lands on one partition.

**Maya:** Right. And any other key unlucky enough to share that partition gets throttled with it. In the repo's example, about twelve hundred ordinary writes are rejected alongside the hot post's.

## Splitting one key into many
<!-- show: points -->
- Append a suffix: post, post one, post two, up to K minus one
- Each suffix hashes independently to its own partition
- Writes pick one suffix at random or round robin
- Reads fetch all K suffixes and merge them
**Maya:** The fix is to split the one logical key into K physical keys by adding a suffix, a salt. Post, post hash one, post hash two, and so on. Each suffix hashes independently, so the writes spread over up to K partitions, and each one sees about one Kth of the load.

**Arjun:** But then how do I read the like count?

**Maya:** You scatter-gather. Read all K suffixes and combine them with a merge function. Sum for counters, append or union for lists, max for a latest timestamp. The merge has to be associative, and you must not care about the order the suffixes are merged in.

**Arjun:** Isn't this just sharded counters with a different name?

**Maya:** It's the general version. Sharded counters split one known counter into N rows up front. Salting works for any value with an associative merge, like a list of recent likers, and it decides per key, at runtime, which keys need splitting. It's also a pure client-side change: the table schema stays exactly the same, and a key's write ceiling rises to about K times one partition's.

## Only salt the hot keys
<!-- show: diagram 1 -->
**Maya:** The diagram shows the adaptive version. Writes to the post go through a detector that asks: has this key crossed the threshold in this window? If not, the write goes to the plain key, here on partition three. Once it's over, the write picks a suffix, which could be the plain key, post one on partition zero, or post two on partition six.

**Arjun:** And the read merges all three.

**Maya:** Yes, sum or append. Notice the cold key at the bottom: one partition, one lookup. That's the point. If you salted everything, every read would cost K lookups. Adaptive salting means only hot keys pay the fan-out.

**Arjun:** What happens to writes that went to the plain key before it was promoted?

**Maya:** Nothing has to move. Suffix zero is the original, unsalted key, so those early writes are already one of the K keys every read fetches. The transition is lossless.

## What the Go demo does
<!-- show: points -->
- Eight partitions, one thousand writes per second each
- No salting: forty-two per cent of writes throttled
- Salt everything: zero throttles, but every read costs eight lookups
- Adaptive: under half a per cent throttled, cold reads stay at one
**Maya:** The example simulates a Table with eight partitions of a thousand writes per second each. The workload is two thousand five hundred writes per second to one celebrity post, plus fifteen hundred per second over three hundred other posts, for ten seconds. Without salting, forty-two per cent of writes are throttled and the hot post loses about sixty-three per cent of its likes.

**Arjun:** And with the Salter in front?

**Maya:** Salting every key with K of eight removes all throttling, but reading all three hundred and one posts takes about twenty-four hundred lookups instead of three hundred and one. Adaptive mode, with a threshold of five hundred writes a second, throttles just zero point four per cent, and reading every post takes three hundred and eight lookups. In every run, the merged reads exactly equal the accepted writes.

## Where the rough edges are
<!-- show: points -->
- Detection lags: early writes still hit one partition
- Hashed suffixes can collide on the same partition
- Every app server must know which keys are salted
**Arjun:** Why any throttles at all in adaptive mode?

**Maya:** Detection lag. All of them happen in the first simulated second, when the first five hundred writes went to the plain key before the detector promoted it. Also, suffixes are hashed like any key. With eight suffixes over eight partitions, two landed on partition zero and partition three got none. So the spread is uneven unless K is larger than the hot factor.

**Arjun:** And with many app servers?

**Maya:** That's the big simplification in the demo. The hot key set lives in one Salter's memory. In production, a reader that still thinks the key is cold reads only suffix zero and under-counts. Real systems keep the salted key list in shared config, a marker item, or a naming convention.

## When not to salt
<!-- show: points -->
- No conditional writes like stock must stay above zero
- Read-heavy hot keys need replication, not splitting
- Salting gives up per-key ordering
- Fix a bad key design before salting
**Arjun:** Could I use this for flash-sale inventory?

**Maya:** Not for the stock check. You can't enforce stock greater than or equal to zero on one suffix, because no suffix sees the whole value. The same goes for unique constraints. And if the key is hot for reads rather than writes, use a two-tier cache and replicate the key for reads instead.

**Arjun:** What about a Kafka topic with one huge tenant?

**Maya:** You can salt the key, but you trade per-key ordering for spread. And if the skew comes from bad key design, like a date or a status flag as the whole partition key, fix the key first. Salting is for skew that's inherent in the traffic.

## What to remember
<!-- show: points -->
- One key hashes to one partition with one ceiling
- Salt hot keys into K suffixes, merge on read
- Suffix zero is the original key, so promotion is free
- Reads cost K lookups, so salt adaptively
**Arjun:** So: a hot key is capped by one partition. I split it into K suffixes, spread writes, and merge on read. I only salt keys that cross a threshold, and suffix zero makes promotion free.

**Maya:** Exactly. Just remember the read fan-out and the shared knowledge of which keys are salted. Sharded counters and scatter-gather, linked from the main page, are the close relatives.
