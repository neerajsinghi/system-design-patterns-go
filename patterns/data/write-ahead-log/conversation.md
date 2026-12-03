# Write-Ahead Log (WAL)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the write-ahead log pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## The crash that lost a payment
<!-- show: title -->
**Arjun:** Maya, I'm building a small key value store for our balances. It keeps everything in memory and writes pages to disk now and then. Yesterday someone pulled the plug in testing, and we lost a balance update that we had already told the client was saved. How do real databases avoid that?

**Maya:** They write down what they're about to do before they do it. That's the write-ahead log. Your problem has two halves. Memory vanishes on a crash, and pages on disk can be half updated. So some committed changes disappear, and some uncommitted ones are half applied.

**Arjun:** Why not just force every data page to disk on every change?

**Maya:** Because those writes land all over the disk. Random writes are slow, and doing one per change would crush your throughput. The log turns that into one cheap sequential append.

## The write path and recovery
<!-- show: diagram 1 -->
**Maya:** Follow the diagram from the top. The client says set balance to seventy. The store appends a record to the log file. Each record has a length, a checksum, a sequence number and the payload. Then it calls fsync, which forces the bytes from the operating system buffer onto the disk.

**Arjun:** And only after the fsync does it touch memory?

**Maya:** Right. Once the log says durable up to sequence N, the store applies the change to memory or pages and replies OK. The order is the whole pattern: log, sync, then apply and acknowledge.

**Arjun:** Then the note says crash. What happens on restart?

**Maya:** The store reads records from the start until it hits a bad checksum, an impossible length, or a gap in sequence numbers. Everything before that point is valid. Anything after it is a torn tail, so it truncates it, and then replays records one through N to rebuild state.

**Arjun:** What's a torn write exactly?

**Maya:** The power went while a record was half written. Some bytes reached the disk, the rest didn't. Its checksum won't match, so recovery knows to throw it away. That's fine, because that record was never fsynced and never acknowledged.

## Group commit and fsync cost
<!-- show: points -->
- Every committed write waits for an fsync
- Group commit: one fsync covers many records
- Acknowledge clients only after their record is durable
- A failed fsync: crash and recover, don't retry
**Arjun:** If every write waits for fsync, isn't commit latency now just disk latency?

**Maya:** Yes, fsync latency bounds commit latency. The fix is group commit. Ten clients append records, then one fsync makes all ten durable, and you acknowledge all ten together. You pay for the sync once and spread it across many writers.

**Arjun:** What if the fsync itself fails? Can I just call it again?

**Maya:** That's the trap. After a failed fsync, the operating system may have already thrown away the dirty pages, so a second call can succeed while your data is gone. The safest response is to crash and recover from the log. And never advance your durable sequence on a failed sync.

## What the Go demo does
<!-- show: points -->
- Encode writes a sixteen byte header, then the payload
- Mem Storage simulates a page cache, a crash and a torn write
- With Sync Every chooses per-append fsync or group commit
- Open truncates the torn tail and replays the rest
**Arjun:** Walk me through the repo's code.

**Maya:** Encode writes a sixteen byte header: length, a CRC thirty-two C checksum, and a sequence number, then the payload. Decode reads until the first bad record and returns the valid prefix. It also rejects lengths above Max Record Size, so a corrupt length can't make it allocate gigabytes.

**Arjun:** How do you test crashes without pulling plugs?

**Maya:** Mem Storage. Write goes into a volatile buffer, Sync makes it durable, and Crash drops unsynced bytes except a partial prefix, which models a torn write. Flip Byte simulates bit rot. The example builds a tiny key value store with group commit. Batch one gets synced, batch two doesn't, then the power is cut with twenty-five bytes half written.

**Arjun:** And after restart?

**Maya:** Open decodes, truncates the torn tail, fsyncs that truncation, replays batch one through the apply function, and resumes numbering at the last sequence plus one. Batch two is gone, but nobody was ever told it was saved.

## The costs
<!-- show: points -->
- Every committed write is stored twice: log and data
- The log grows forever without checkpoints
- Recovery time grows with log since last checkpoint
- The log doubles as a replication stream
**Arjun:** So what does it cost me?

**Maya:** Every committed write is stored twice, once in the log and once in the data. And the log grows forever unless you checkpoint: flush the data pages, record that point, and truncate the log before it. Without that, restarts get slower and slower, because recovery replays everything since the last checkpoint.

**Arjun:** Any upside I'm missing?

**Maya:** A big one. The log is a perfect stream of changes, so it doubles as a replication feed. Postgres uses its log for streaming replication and point in time recovery. Followers just replay the same records.

## Where it shows up, and where it doesn't
<!-- show: points -->
- Databases, brokers, consensus logs, durable queues
- Postgres, SQLite, RocksDB, etcd, Kafka, ext4
- Skip it for ephemeral or rebuildable caches
- Skip it if another system already provides durability
**Arjun:** Where else is this used?

**Maya:** Almost everywhere durability matters. Postgres and SQLite in WAL mode. RocksDB and LevelDB log each update before the memtable. Etcd and other Raft systems persist their log entries this way. Kafka partitions are, in effect, segmented logs with checksummed batches. Even file systems like ext4 and NTFS journal their metadata.

**Arjun:** And when shouldn't I bother?

**Maya:** For a cache you can rebuild, or data that's purely temporary. And if an external system already provides durability, write straight to it rather than adding a second log in front.

## One subtle point
<!-- show: points -->
- This code treats any bad record as the end of the log
- That is right for a torn tail at the end
- Production systems detect corruption in the middle
- Mid-log corruption should stop, not silently drop data
**Arjun:** You said any invalid record ends the log. What if a byte flips in the middle, not at the end?

**Maya:** Good catch. This implementation would truncate from the corruption onward, which is right for a torn tail but dangerous mid-log, because it silently drops later records that were acknowledged. Production systems tell the two apart and stop with an error on media failure, so a human can decide.

## What to remember
<!-- show: points -->
- Log first, fsync, then apply and acknowledge
- Checksums and sequence numbers find the valid end
- Group commit makes fsync affordable
- Checkpoint so the log and recovery time stay bounded
**Arjun:** Let me summarise. Append the change to a sequential log, fsync it, and only then apply and acknowledge. On restart, read until the checksum or sequence breaks, cut the tail, and replay.

**Maya:** That's it. Add group commit to make fsync affordable, checkpoints to keep the log bounded, and treat a failed fsync as a crash. The related pages on LSM trees and the write-behind cache show the log protecting other designs.
