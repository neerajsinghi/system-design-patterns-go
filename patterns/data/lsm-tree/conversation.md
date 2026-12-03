# LSM Tree

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the LSM tree pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Writes are killing the disk
<!-- show: title -->
**Arjun:** Maya, our metrics service writes millions of small data points, and the database is drowning. The disks are busy doing random reads and writes, and the write latency keeps climbing.

**Maya:** That's what happens with a B-tree under a write-heavy load. B-trees update pages in place, so every random write turns into a random read, modify, write on disk. For time series, event logs, metrics and messaging, that hurts badly.

**Arjun:** So what do write-heavy databases do instead?

**Maya:** Many of them use a log-structured merge tree. The core rule is simple: never modify data in place. Make writes sequential and batched, and still keep point reads and range scans reasonably fast.

## The write path and the read path
<!-- show: diagram 1 -->
**Maya:** Follow the diagram from the top. A put or delete goes to the write-ahead log for durability, and into the memtable, a sorted structure in memory. When the memtable is full, it's sorted and frozen into an immutable segment, an SSTable. That's one sequential write.

**Arjun:** And segments pile up, newest first?

**Maya:** Yes, segment three is the newest, segment one the oldest. Now look at the read path. Get k checks the memtable first. On a miss, it checks segment three, then two, then one. The first version found wins, because newer data shadows older data.

**Arjun:** And the arrow at the bottom?

**Maya:** That's compaction. In the background, segments are merged into one, a merge of sorted runs. The newest version of each key wins, and tombstones are dropped once nothing older remains. That keeps reads from checking an ever growing stack.

**Arjun:** Why write to the log at all, if the memtable gets flushed anyway?

**Maya:** Because the memtable lives in memory. If the process crashes before a flush, every write since the last segment is gone. The write-ahead log is appended sequentially, which is cheap, and on restart you replay it to rebuild the memtable. Once the memtable is safely flushed into a segment, that part of the log can be thrown away.

## Deletes are writes too
<!-- show: points -->
- A delete writes a tombstone, it doesn't erase anything
- A tombstone shadows older values in older segments
- Full compaction can drop tombstones safely
- Partial compaction must keep them until the bottom level
**Arjun:** How do you delete something if files are immutable?

**Maya:** You write a tombstone, a marker that says this key is gone. During a read, hitting a tombstone ends the search with not found, even though an older segment still holds the old value.

**Arjun:** When does the old value actually disappear?

**Maya:** At compaction. And here's a classic bug. The repo drops tombstones only during a full compaction, because that includes the oldest data. If you compact just a few newer segments and drop the tombstone, the old value in an older segment comes back to life. Leveled or partial compaction must keep tombstones until they reach the bottom level.

## What the Go demo does
<!-- show: points -->
- Memtable flushes every four keys
- Three segments, newest first
- Banana is hidden by a tombstone after two probes
- Compaction leaves one segment with six live entries
**Maya:** The example builds a Tree whose memtable flushes every four keys. Three puts stay in memory. The fourth triggers a flush into the first segment. Then an overwrite, a delete and more puts create a second and third segment.

**Arjun:** What do the reads show?

**Maya:** Get apple finds the new value, golden, in the newest segment after one probe. Get banana stops after two probes, because a tombstone in a newer segment hides the older value. Cherry needs three probes, and a missing key like zucchini checks all three. The Stats type counts those segment probes, so read amplification is visible.

**Arjun:** And compaction?

**Maya:** After it, there's one segment with six live entries, and cherry is found in a single probe. Inside, the merge function walks two sorted runs, and the newer entry wins on equal keys. A model based test also runs five thousand random puts, deletes and compactions against a plain map.

## How reads stay fast enough
<!-- show: points -->
- Fence check: skip a segment if the key is outside its range
- Binary search inside each sorted segment
- Bloom filters let point reads skip most segments
- Scans merge every run into one sorted, shadow free view
**Arjun:** Checking every segment on a miss sounds slow.

**Maya:** It is the main weakness, called read amplification. The repo uses two tricks. A fence check looks at each segment's minimum and maximum key and skips it if the key can't be there. Inside a segment, it's a binary search because the data is sorted. Real engines also keep a Bloom filter per segment, so most misses skip the segment entirely.

**Arjun:** And range scans?

**Maya:** Scan merges the memtable with each segment's sub-range the same way compaction does, newest wins, tombstones hide. So you get a consistent, sorted view.

## The three amplifications
<!-- show: points -->
- Read amplification: a miss may check many segments
- Write amplification: compaction rewrites data many times
- Space amplification: stale versions linger until compaction
- Compaction competes with foreground I/O
**Arjun:** So what's the catch overall?

**Maya:** Three kinds of amplification. Read amplification, which we covered. Write amplification, because compaction rewrites the same data many times over its life. And space amplification, because stale versions and tombstones linger until compaction runs. On top of that, compaction competes with foreground I O, so you can see latency spikes. Compact too rarely and reads slow down; compact too eagerly and you burn disk bandwidth rewriting data. In the repo, a max segments setting triggers compaction automatically.

**Arjun:** What do I get in return?

**Maya:** Very high write throughput from sequential, batched I O. Immutable files make caching, backups and replication simple. Sorted immutable blocks compress well. And range scans stay ordered.

## When to pick it
<!-- show: points -->
- Great for time series, logs, metrics and big key value stores
- Used by LevelDB, RocksDB, Pebble, Cassandra, HBase, Bigtable
- Avoid for read-heavy random point lookups with few writes
**Arjun:** So should we move everything to an LSM engine?

**Maya:** For write-heavy or append-mostly data, yes, it's the standard choice. LevelDB, RocksDB, CockroachDB's Pebble, Cassandra, ScyllaDB, HBase and Bigtable all use memtables flushed to SSTables with compaction.

**Arjun:** And when would a B-tree win?

**Maya:** Read-heavy workloads dominated by random point reads with few writes, or when predictable latency matters more than throughput and you can't tune compaction.

## What to remember
<!-- show: points -->
- Writes go to a memtable, then flush to immutable segments
- Reads check newest to oldest, first answer wins
- Deletes are tombstones, removed by compaction
- You trade read and space cost for write speed
**Arjun:** Let me recap. Writes land in a memtable backed by a log, then flush as sorted immutable segments. Reads go newest to oldest. Deletes are tombstones. Compaction merges it all back down.

**Maya:** Exactly. The write-ahead log and Bloom filter patterns on the main page are the two pieces that make this production ready.
