# Redis vs Memcached (and Valkey)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between Redis, Memcached and Valkey. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, our product pages hit the database on every request. I want a cache, and also a rate limiter and a leaderboard later. Everyone says just use Redis. But we already run Memcached for one old service. And what is this Valkey thing?

**Maya:** Good questions. Memcached is a cache and nothing else. Redis is a data-structure server that happens to be an excellent cache. Valkey is the Linux Foundation fork of Redis seven point two point four, created in March twenty twenty-four after Redis left the BSD licence. For most application code it is a drop-in replacement. So the real choice is usually Redis or Valkey, with Memcached still right for a large, simple cache.

## How Memcached works
<!-- show: diagram 1 -->
**Maya:** Look at the left side first. Memcached servers do not know about each other. The client library hashes each key to pick server A, B or C.

**Arjun:** So if server B dies?

**Maya:** You lose its share of the cache, and adding a server moves keys too. Inside one server, worker threads share one hash table through locks, so a single process uses every core. Memory is carved into fixed-size chunks per slab class, and each class has its own LRU split into hot, warm and cold, so one-off reads do not push out popular items.

**Arjun:** No persistence, no replication?

**Maya:** None. A restart empties the cache. That is the point: very little to configure or get wrong.

## How Redis and Valkey work
<!-- show: diagram 2 -->
**Maya:** Redis and Valkey run every command on one main thread. I O threads can take socket reads, parsing and writes off that thread, but they never execute commands. The main thread owns the in-memory data structures, appends to the append-only file, forks a child to write snapshots, and streams changes to replicas asynchronously.

**Arjun:** One thread sounds like a bottleneck.

**Maya:** It caps one instance at roughly one core of command work, so you run several instances as a cluster. But it is also why every command is atomic without locks. The danger is one slow command, like KEYS in production or a huge set union, which stalls every client until it finishes.

## Structures and atomicity
<!-- show: points -->
- Memcached: read, modify in the app, compare-and-set, retry
- Redis: INCR, ZADD, LPUSH are one atomic round trip
- Rate limiters, leaderboards and queues land on Redis
- Some commands are O of N; on one thread they block everyone
**Arjun:** Why can't I build the leaderboard on Memcached?

**Maya:** You can increment a number atomically there, but anything richer means read the value, modify it in your app, write it back with compare-and-set, and retry on conflict. In Redis, adding to a sorted set or incrementing a hash field is one round trip and atomic. For rate limiters, leaderboards and job queues, the data structure is the feature.

## Persistence, replicas and clusters
<!-- show: points -->
- AOF with everysec can lose about a second of writes
- Forking for snapshots needs memory headroom
- Async replication can drop acknowledged writes on failover
- Cluster: 16,384 slots; multi-key commands need one slot
**Arjun:** If Redis persists to disk, can we store sessions there safely?

**Maya:** Safely enough for sessions, not for money. The append-only file with everysec, the usual compromise, can lose about a second of writes on a crash. Snapshots and rewrites fork the process, and copy-on-write during a busy fork can need a lot of extra memory. And replication is asynchronous, so a primary can die after acknowledging a write the replica never got.

**Arjun:** And clustering?

**Maya:** Redis Cluster splits keys into sixteen thousand three hundred eighty-four slots. A multi-get across two keys fails if they land in different slots. Put a hash tag in both, like user brace forty-two brace, so they share a slot.

## Eviction traps
<!-- show: points -->
- Redis defaults to noeviction with no memory limit
- For a cache, set maxmemory and an allkeys policy
- Memcached slab classes can starve when value sizes change
- Redis LRU and LFU sample keys; close enough for skewed access
**Arjun:** We tried Redis once and writes started failing with out of memory errors. Why?

**Maya:** The default policy is noeviction, which is right for a store and wrong for a cache. Set maxmemory with headroom for replication and fork buffers, and choose allkeys LRU or allkeys LFU.

**Arjun:** Does Memcached have a similar trap?

**Maya:** A sneakier one. Memory pages are assigned to slab classes and kept there. If a release makes values larger, they fall into a class with few pages while memory sits idle in the old classes. Hit rate drops. Per-class eviction stats show it, and you rebalance or tune the growth factor.

## Where each one sits
<!-- show: diagram 3 -->
**Maya:** This chart shows data model richness left to right, and durability and replication bottom to top. Memcached and an in-process cache sit in the plain-cache corner: fast, cheap and fine to lose.

**Arjun:** Redis and Valkey sit together top right.

**Maya:** With Redis slightly further right, because Redis eight bundles search, JSON and vector sets into the core distribution. DynamoDB is there for contrast: durable and replicated by design, but with far fewer in-place data operations.

## How to decide
<!-- show: diagram 4 -->
**Arjun:** Walk me through it.

**Maya:** First: only caching recomputable values? For the product pages, yes. Then, need atomic ops on structures? If yes, Redis or Valkey. If no, check the licence. If you need OSI open source with no copyleft, Memcached or Valkey.

**Arjun:** And for the rate limiter, which is not just cache?

**Maya:** Then the other branch: must the data survive restarts or failover? If it is the system of record, neither: use a database. If not, Redis or Valkey with the append-only file and replicas. If it need not survive, plain Redis or Valkey. On licences: Redis seven point four onwards was RSAL or SSPL, and Redis eight added AGPL, which is open source but copyleft.

## What to remember
<!-- show: points -->
- Memcached: pure cache, many threads, nothing to persist
- Redis and Valkey: atomic data structures on one command thread
- Set maxmemory and an eviction policy when Redis is a cache
- Neither is a system of record
**Arjun:** So Redis or Valkey for a new service?

**Maya:** Whichever your platform runs as a managed service. Same protocol, same commands. Check licences if you will modify or host it, and check features that exist on only one side. And keep Memcached if you never use a structure and never need a replica. It is the simpler system.

**Arjun:** Structures and atomicity mean Redis. Big dumb cache means Memcached.

**Maya:** Exactly. The patterns on the main page, like cache-aside, cache eviction and the leaderboard, show each piece in Go.
