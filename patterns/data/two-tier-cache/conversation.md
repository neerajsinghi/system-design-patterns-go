# Two-Tier Cache

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the two-tier cache pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## One link, one melting node
<!-- show: title -->
**Arjun:** Maya, during the cricket final one short link went viral, and one of our three Redis nodes hit full CPU while the other two sat idle. Adding a fourth node did nothing. And every other link on that node got slow too.

**Maya:** That's the hot key problem in a shared cache. The cluster spreads keys by hash, so capacity grows with node count. But every key lives on exactly one node. When one key goes viral, every request for it lands on the same node, no matter how many nodes you add.

**Arjun:** And our app servers spend most of their time making round trips for a value that hasn't changed.

**Maya:** Right. There are two independent fixes, and they're usually combined: an L1 cache inside each app server, and replicating the hot key across several L2 nodes.

## Two fixes
<!-- show: points -->
- L1: each app server keeps values in memory with a short TTL
- A hot key hits L2 at most once per TTL per server
- Replication: store the hot key under several L2 keys
- Each read picks a random replica; writes touch them all
**Maya:** First, L1. Each application server keeps recently read values in its own memory with a short TTL, often one to five seconds. A hot key is then fetched from the shared cache at most once per TTL per server, instead of once per request.

**Arjun:** And the second fix?

**Maya:** Hot-key replication in L2. A key known to be hot is written under several keys, the original plus a suffix like hash zero, hash two, that land on different nodes. Each read picks one replica at random, so the load splits across nodes. Writes and invalidations have to touch every replica.

## How the tiers fit together
<!-- show: diagram 1 -->
**Maya:** The diagram shows both. App server one and app server two each have their own L1 with a one second TTL. Below them, the shared L2 cluster holds three replicas of the hot key, on node zero, node one and node two.

**Arjun:** So on an L1 miss, server one picks a random replica and happens to get node one.

**Maya:** And server two happens to get node two. Neither one hammers a single node. The dotted line is the cold path: on an L2 miss, the server loads from the database and then writes all replicas, so the next reader finds it wherever it lands.

**Arjun:** Why do the suffixes in the diagram skip numbers? Hash zero, two and five.

**Maya:** Because naive suffixes can hash to the same node. The repo keeps trying suffixes until it has one per distinct node. Redis Cluster users get the same control with hash tags.

## What the Go demo does
<!-- show: points -->
- Forty thousand requests, ninety per cent for one link
- L2 only: one node takes almost thirty-eight thousand operations
- Replication: about thirteen and a half thousand per node
- Plus a one second L1: about sixteen hundred per node
**Maya:** The example sends forty thousand requests over twenty seconds, ninety per cent for one viral link, from four app servers, each a Client, to three L2 nodes, simulated by the Shared type. With L2 only, node zero handles about thirty-seven and a half thousand operations, and the other two about seventeen hundred each.

**Arjun:** And with replication?

**Maya:** The load evens out to about thirteen and a half thousand per node. Then add a one second L1 on each app server, and each node drops to about sixteen hundred operations. Most reads never leave the process at all.

**Arjun:** That's more than a twenty-fold drop on the hot node.

**Maya:** It is. But the last step of the demo shows the price.

## The price is staleness
<!-- show: points -->
- Invalidate clears L2 and this server's L1 only
- Other servers stay stale until their L1 entry expires
- The L1 TTL is your staleness budget
- Redis client-side caching can push invalidations
**Maya:** The link's target changes, written through server zero. Server zero immediately sees the new target. Server one keeps serving the old one at zero seconds and at half a second, and only switches at one second, when its L1 entry expires.

**Arjun:** Can't the write just invalidate everything?

**Maya:** Invalidate deletes every replica in L2 and this server's own L1. It can't reach other servers' memory. So the L1 TTL is literally your staleness budget. If that's not acceptable, Redis six client-side caching tracks what each client cached and pushes invalidation messages on writes, or you broadcast invalidations over pub-sub.

## Costs and failure modes
<!-- show: points -->
- Every write costs one operation per replica
- Replicas can briefly disagree
- Each app server holds its own copy in memory
- Hot keys must be detected or guessed in advance
**Arjun:** What else does this cost me?

**Maya:** Every write and invalidation costs one operation per replica, and replicas can briefly disagree. Memory too: each app server holds its own copy, and each replica is a full copy. The demo uses an unbounded L1 map; a real one needs a size limit and an eviction policy.

**Arjun:** And how do I know which keys are hot?

**Maya:** The demo configures them up front. Real systems detect them by sampling traffic, or with Redis's hot keys tool. One upside: for replicated keys, you survive a single slow L2 node, because readers can land elsewhere.

**Arjun:** Is either fix enough on its own?

**Maya:** Sometimes. Replication alone still sends every read over the network, it just spreads them. L1 alone removes most reads, but with many app servers each one still fetches the key once per TTL from the same node. Facebook's memcache paper describes replicating hot keys across pools for exactly this reason. Together, they cover each other's gaps, and both are client-side changes: the cache cluster itself stays the same.

## When not to use it
<!-- show: points -->
- Great for redirects, flags, product pages, config, counters
- No L1 for balances, checkout inventory or permissions
- No replication for write-heavy keys
- Write-heavy hot keys need salting or sharded counters
**Arjun:** Where does it fit best?

**Maya:** Read-heavy, highly skewed traffic where a second or two of staleness is fine: URL redirects, feature flags, product and price pages, configuration, social counters, leaderboards. Java shops put Caffeine in front of Redis; Go services use an in-process LRU or Ristretto.

**Arjun:** And where would it hurt?

**Maya:** Skip L1 for anything that must reflect writes immediately: balances, inventory at checkout, permissions. Skip it when values are large and the working set won't fit in each server's memory. And skip replication for write-heavy keys, where it multiplies the write load. Those want sharded counters or salted keys instead.

## What to remember
<!-- show: points -->
- One key lives on one node, so it can melt that node
- L1 absorbs repeated reads inside each server
- Replicas spread a hot key's reads across nodes
- L1 TTL equals your staleness budget
**Arjun:** Let me sum up. A hot key melts one cache node no matter how big the cluster is. L1 in each server soaks up repeat reads, replicating the key spreads what's left across nodes, and the L1 TTL is how stale I'm willing to be.

**Maya:** Exactly. Cache-aside and cache eviction, linked on the main page, cover how each tier loads and stays bounded.
