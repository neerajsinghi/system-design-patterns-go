# Leader Election (lease-based, with terms)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the leader election pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## Two schedulers at once
<!-- show: title -->
**Arjun:** Maya, our outbox relay runs on three replicas, but only one should publish at a time. Right now we just pick replica zero in config, and when it died last month, nothing got published for an hour. If I let them all run, events go out three times. How do I get exactly one active, with automatic failover?

**Maya:** That's leader election. Some work must be done by exactly one replica at a time: a scheduler, an outbox relay, owning a shard, being the primary. If the active one dies, another takes over automatically. And two must never act as leader at once. That's called split brain.

**Arjun:** Is this where I implement Raft?

**Maya:** Please don't. The repo's version is a simplified teaching model, not Raft or Paxos. The hard part, a fault tolerant, linearizable store for the lease, is a single in-process object here. In production you build on etcd, ZooKeeper, Consul, or a database row updated with compare and swap.

## Leases and terms
<!-- show: points -->
- A lease: node X is leader until time T
- Free or expired: take it, and the term goes up
- Already yours: renew it, same term
- Act as leader only while your lease is valid, minus a margin
**Maya:** The core is a lease, a record in a strongly consistent store saying node X is leader until time T. Each node periodically tries to acquire or renew it. If it's free or expired, the node takes it and the term is incremented. If the node already holds it, it renews and keeps the same term. Otherwise it's a follower.

**Arjun:** How does a node know it's still leader?

**Maya:** It only looks at its own last successful lease and its own clock, minus a safety margin for clock drift. So a partitioned leader, which can't renew, stops acting when its lease runs out. Only after that can another node take over.

**Arjun:** That sounds safe enough. What's the term for?

**Maya:** Pauses. A leader can freeze in a garbage collection or a VM migration, and wake up after losing the lease, still believing it leads. Its own clock check might run before the pause, not after. So the leader stamps its term on every write, and resources reject writes with a term lower than the highest they've seen.

## Failover, step by step
<!-- show: diagram 1 -->
**Maya:** Follow the diagram. Node a calls Try Acquire with a ten second lease and is granted term one. It writes to the resource with term one, which is fine.

**Arjun:** Then node b tries and gets Err Held.

**Maya:** Right, the store says node a holds it with term one. Then node a is partitioned or paused and can't renew. The lease expires. Node b tries again and is granted term two. It writes with term two, and the resource now remembers two as the highest term.

**Arjun:** And node a wakes up and writes with term one.

**Maya:** The resource replies Err Stale Term. Node a is deposed and harmless, even though it still thinks it's leader. The lease gave us failover. The term gave us safety against the pause.

**Arjun:** This looks exactly like the fencing token pattern.

**Maya:** It is the same idea. A lease plus a monotonically increasing number, checked at the resource.

## What the Go demo does
<!-- show: points -->
- Lease Store Try Acquire grants, renews or refuses atomically
- Release for fast failover; Partition cuts a node off
- Node Tick is one loop iteration; Is Leader uses local view
- Resource Write rejects lower terms
**Arjun:** What's in the code?

**Maya:** Lease Store has Try Acquire, which atomically grants, renews or refuses the lease and bumps the term whenever the holder changes. Release allows fast failover, and Partition simulates a node losing contact with the store. Node Tick is one iteration of the election loop. You'd call it from a ticker, well inside the time to live.

**Arjun:** And Is Leader?

**Maya:** It uses only the node's own last successful lease and its own clock, minus the margin, exactly like a real process that can't see the store. Resource Write is the term check. A Manual Clock makes it deterministic, and a test called at most one leader runs a long schedule of partitions and heals and asserts there's never split brain.

**Arjun:** And the example?

**Maya:** Three nodes. Node a wins term one and renews every three seconds. Then it's partitioned. After its lease expires, node b takes term two and writes. Node a's late write with term one is rejected, and when the partition heals, node a just sees the lease is held.

## The trade-offs
<!-- show: points -->
- Safety depends on bounded clock drift and pauses
- Short TTLs: fast failover but more churn
- The lease store must be linearizable and replicated
- There is always a window with no leader
**Arjun:** What are the weak spots?

**Maya:** Safety depends on clocks. Lease expiry assumes bounded drift and bounded pauses. The margin helps with drift, but only the term check protects against pauses. And terms only protect resources that check them.

**Arjun:** How short should the lease be?

**Maya:** Short leases give fast failover, but more renewal traffic and spurious leader changes during brief hiccups. Long leases mean a longer outage when the leader really dies. And there's always a window between the old lease expiring and a new node ticking where there's no leader at all.

**Arjun:** Can I keep the lease in Redis as a cache?

**Maya:** Not a plain eventually consistent cache. The store is the real distributed system here. It must be linearizable and replicated, like Raft in etcd and Consul, or Zab in ZooKeeper.

## When to use it
<!-- show: points -->
- Singleton background work or primary and standby
- Only if seconds without a leader are acceptable
- Not for replicated state machines: use Raft
- Not if the work can be partitioned across all nodes
**Arjun:** So it fits our outbox relay?

**Maya:** Yes. Singleton background work, or a primary and standby setup, where a few seconds without a leader is acceptable and you already run a consistent store. Kubernetes controllers do exactly this with Lease objects backed by etcd, through client go's leader election package. Etcd has a concurrency Election helper, and ZooKeeper has the ephemeral sequential nodes recipe.

**Arjun:** And when not?

**Maya:** Don't hand roll it for replicated state machines, use Raft. And if the work can be split across all nodes, with consistent hashing or competing consumers, do that instead. Then every replica is useful, and there's no failover gap.

## What to remember
<!-- show: points -->
- A lease in a consistent store picks one leader
- Each new holder gets a higher term
- Resources reject writes from older terms
- Build on etcd, ZooKeeper or Consul, not your own
**Arjun:** Let me sum up. A lease in a strongly consistent store says who leads and until when. Each new holder gets a higher term, the leader stops acting when its own view of the lease expires, and resources reject writes from older terms to stop a paused ex-leader.

**Maya:** Exactly. Leases give failover, terms give safety, and the consistent store does the hard part, so use a proven one.
