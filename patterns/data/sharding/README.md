# Sharding (Hash vs Range Partitioning)

> **Watch:** [Maya and Arjun talk it through](https://github.com/neerajsinghi/system-design-patterns-go/releases/download/videos/patterns--data--sharding.mp4) (video, 6 min) · [read the conversation](conversation.md)

## Explain it like I'm 5

One bookshelf got too full, and one helper couldn't fetch fast enough. So the books moved to several shelves, and each book lives on exactly one. But which?

By first letter: A to G here, H to P there. Finding all the D books is easy, and a stuffed shelf can split in two. But if most titles start the same way, one shelf groans. Or use a scramble rule on the title: books spread evenly, but finding all the D books means checking every shelf.

*For grown-ups:* Shelves are shards, letters are range sharding with splits, the scramble rule is hash sharding, and checking every shelf is scatter-gather; hash slots limit how much moves when shelves are added.

## Problem

One database node can no longer hold the data or absorb the write rate. Read replicas don't help, because every replica still stores everything and every write still goes to a single leader. You need to split the data so that each node owns a part of it.

## Solution

Partition the keyspace into **shards** and route each key to exactly one shard. The routing function is the key design decision:

- **Hash sharding:** `shard = hash(key) % N`. Keys spread evenly regardless of their pattern, but ordering is destroyed. A range query has to ask every shard, and changing `N` remaps most keys.
- **Hash-slot sharding:** hash keys into a fixed number of slots (16,384 in Redis Cluster), and keep a table mapping slots to shards. Spreading is as even as plain hashing, but resharding moves whole slots: adding a fifth shard moves only the ~20% of slots it takes over. Hash tags (`{user:42}:cart`) let related keys share a slot.
- **Range sharding:** each shard owns a contiguous key range (`[g, p)`). Range scans touch only the shards that overlap the range, and a hot range can be **split**, which moves only that range's data. Skewed or sequential keys (timestamps, auto-increment IDs) pile onto one shard.

**Resharding** (changing the layout) means moving data. How much moves depends on the strategy, so measure it before you choose.

## Diagram

```mermaid
flowchart TB
    subgraph Hash["Hash sharding: hash(key) % 4"]
        HK[order:000001..] --> H0[(S0)] & H1[(S1)] & H2[(S2)] & H3[(S3)]
    end
    subgraph Range["Range sharding"]
        RK[order:000001..] --> R0[("S0 [ , 010000)")]
        RK --> R1[("S1 [010000, 020000)")]
        RK --> R2[("S2 [020000, 030000)")]
        RK --> R3[("S3 [030000, ∞) ← every new order")]
        R3 -. "Split(040000)" .-> R4[("S4 [040000, ∞)")]
    end
```

## How this implementation works

- `Router` is the routing interface: `ShardFor`, `ShardsForRange`, and `NumShards`.
- `HashRouter` uses FNV-1a modulo N. Its `ShardsForRange` returns every shard, because hashing destroys key order.
- `SlotRouter` (in `hashslot.go`) computes `KeySlot(key)` as CRC16-XMODEM modulo 16,384 (the same function and test vector as Redis Cluster), honouring `{hash tags}`. `NewSlotRouter(n)` assigns contiguous slot ranges; `AddShard()` returns a new router in which every existing shard hands its excess slots to the new shard, so the cluster ends up balanced and nothing moves between old shards. The tests check that 4 → 5 moves about 20% of keys, against about 80% for `hash % N`.
- `RangeRouter` keeps sorted `starts` and the owning shard of each range. `ShardFor` is a binary search. `Split(at)` returns a **new** router (copy-on-write) in which the range containing `at` is cut in two, with the upper half going to a new shard. Existing shard indexes don't change, so only the upper half's keys move.
- `Cluster` is an in-process store with one map per shard. `Scan` reports how many shards it had to query. `Reshard(newRouter)` moves every key whose shard changed and returns the count. It's stop-the-world for clarity. Production systems copy in the background, dual-write, then cut over, but they move the same amount of data.
- The tests check that hash 4→5 moves about 80% of keys, and that splitting one of four range shards in half moves exactly 12.5%.

## Trade-offs

| | Hash sharding | Range sharding |
| --- | --- | --- |
| Load balance | Even for almost any key distribution | Depends on the key distribution. Sequential keys create a hot tail shard |
| Range scans | Scatter-gather to every shard | Only the overlapping shards |
| Adding capacity | `% N` moves ~`N/(N+1)` of keys. Hash slots or [consistent hashing](../consistent-hashing) move only ~`1/(N+1)` | Split a range and move only that range |
| Routing metadata | None for `% N`; a slot table (16,384 entries) for hash slots | A range map that must be stored and kept consistent |

Shared costs: cross-shard transactions and joins become distributed problems, a hot *single key* can't be split by either scheme, and resharding needs careful online migration.

## When to use / when not to

**Use it** when data volume or write throughput exceeds one node, and most queries can be answered by one shard (choose a shard key such as `tenant_id` or `user_id` that most queries filter by).

**Don't shard yet** if vertical scaling, read replicas, caching, or archiving old data would do. Sharding is hard to undo, and it makes cross-entity queries, uniqueness constraints, and transactions much harder.

## Real-world examples

- **MongoDB** supports both *hashed* and *ranged* shard keys and splits chunks as they grow.
- **Google Bigtable**, **Apache HBase**, and **CockroachDB** use range partitioning (tablets/regions/ranges) and split hot or large ranges automatically.
- **Vitess** (used to scale MySQL at YouTube) shards by *keyspace ID* ranges and supports online resharding by splitting shards.
- **Cassandra** and **DynamoDB** hash the partition key to spread data.
- **Redis Cluster** uses exactly the hash-slot scheme here: 16,384 slots, CRC16 keys, hash tags, and `CLUSTER ADDSLOTS` / slot migration for resharding.

## Run it

```sh
go run ./patterns/data/sharding/example
go test ./patterns/data/sharding/
```

## Related patterns

- [Consistent hashing](../consistent-hashing): hash sharding without the mass reshuffle
- [Read replicas](../read-replicas): scale reads within each shard
- [Scatter-gather](../../architecture/scatter-gather): how cross-shard queries are executed
- [Sharded counters](../../architecture/sharded-counters): splitting a single hot key, which shard keys can't fix
- [Two-phase commit](../../distributed/two-phase-commit) and [saga orchestration](../../distributed/saga-orchestration): transactions that span shards

## Further reading

- Khyati Jha, [High Level System Design Day-8: Caching (Part 3)](https://medium.com/high-level-system-desgin-interview-prep/high-level-system-design-day-8-caching-part-3-e3c7a27b7235), which covers Redis Cluster's hash slots vs Memcached's client-side sharding
