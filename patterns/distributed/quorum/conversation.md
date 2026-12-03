# Quorum Reads and Writes (N / R / W)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the quorum reads and writes pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## The cart that lost a pen
<!-- show: title -->
**Arjun:** Maya, we store shopping carts on three replicas. To keep writes fast, we write to one replica and read from one replica. Yesterday a user added a pen, refreshed, and the pen was gone. Then it came back a minute later. What's going on?

**Maya:** You read from a replica that hadn't seen the write yet. You've chosen the fastest setting, and fast here means stale reads are possible. The opposite extreme, waiting for all three replicas on every write, means one slow node blocks everything. Quorums are the tunable middle ground.

**Arjun:** Tunable how?

**Maya:** Three numbers. N is how many replicas hold each key. W is how many must acknowledge a write before it counts as successful. R is how many you ask on a read, and you return the value with the highest version.

## Why R plus W greater than N works
<!-- show: points -->
- N replicas hold each key
- A write succeeds when W replicas acknowledge
- A read asks R replicas and keeps the highest version
- R plus W greater than N: every read overlaps every write
**Arjun:** And what's the magic combination?

**Maya:** R plus W greater than N. Then every set of replicas you read from overlaps every set that acknowledged a successful write, in at least one replica. So a read always sees the latest successful write. With N equals three, R two and W two works, because any two replicas and any other two share at least one.

**Arjun:** And our setting, R one and W one?

**Maya:** One plus one is two, which isn't greater than three. The write landed on one replica, your read hit another, and they didn't overlap. That's exactly the vanishing pen.

**Arjun:** What other settings make sense with three replicas?

**Maya:** R two, W two is balanced. R one, W three gives fast reads but every write waits for all three. R three, W one gives fast writes but slow reads. And R one, W one is fast but can return stale data.

## A missed write and read repair
<!-- show: diagram 1 -->
**Maya:** The diagram uses R two, W two. The client puts cart equals book and pen, version two, to all three replicas. R zero and r one accept it. R two is down and misses it.

**Arjun:** But two acks is enough.

**Maya:** Right, two acks meets W of two, so the write succeeds. Later r two comes back, still holding version one. Now the client reads with R of two. It happens to ask r two first, which returns version one, then r zero, which returns version two.

**Arjun:** And the overlap saves it.

**Maya:** Exactly. The newest is version two, so the client returns it. Then it does read repair: it sends version two back to r two, so the stale replica catches up. Reads gradually heal the replicas they touch.

## What the Go demo does
<!-- show: points -->
- Config holds N, R and W; Strong checks R plus W over N
- Replica Put never replaces newer with older
- Store Put needs R answers, then waits for W acks
- Get stops after R answers and repairs stale copies
**Arjun:** How does the repo implement it?

**Maya:** Config holds N, R and W, and Strong tells you whether R plus W is greater than N. Replica is an in-memory node you can mark down. Its Put never replaces a newer version with an older one, so retries and repairs are safe in any order.

**Arjun:** And writing?

**Maya:** Store Put first reads the current version from reachable replicas, and at least R must answer. It picks a version with counter equal to the max plus one, and the writer's name. It sends to all N in parallel and succeeds when W acknowledge. Get contacts replicas from a rotating start and stops after R answer, which models the first R to respond. It returns the newest and repairs stale copies it contacted.

**Arjun:** And the example?

**Maya:** It runs the diagram's scenario with R two, W two, and the read returns book and pen and repairs r two. With R one, W one, two replicas are down during the write, and the read from r two returns just book. Then with two replicas down under R two, W two, both put and get are refused.

## Failed writes aren't rolled back
<!-- show: points -->
- A failed quorum is not rolled back
- Replicas that accepted the write keep it
- A later read can surface that failed write
- Still not linearizable under concurrency
**Arjun:** Wait, what if only one replica accepts a write with W of two? The client gets an error, so the write didn't happen, right?

**Maya:** Not quite. A failed quorum is not rolled back. The replica that accepted it keeps it, and a later read can surface it. That's how real Dynamo style stores behave. So an error means not confirmed, not definitely absent.

**Arjun:** So R plus W greater than N isn't fully consistent?

**Maya:** It gives read your latest write for successful writes. But it's not linearizable under concurrent reads and writes, or with partial writes like that one. That needs extra mechanisms, like an ABD style write back before returning, or consensus.

## Availability and conflicts
<!-- show: points -->
- R two, W two, N three tolerates one replica down
- Two down: reads and writes are refused
- Last writer wins drops one of two concurrent writes
- Dynamo and Riak keep siblings with vector clocks
**Arjun:** How many failures can I survive?

**Maya:** With R two, W two and N three, one replica down. Two down, and both reads and writes are refused. Consistency is kept by refusing to answer. Larger R or W also means waiting for more, and slower, replicas, so latency goes up.

**Arjun:** And two people editing the same cart at once?

**Maya:** The repo uses last writer wins with a counter and writer ID. Simple, but it loses one of two concurrent writes. Dynamo and Riak keep both as siblings using vector clocks. Cassandra uses timestamps, which is last writer wins.

**Arjun:** What's simplified in the demo?

**Maya:** A fixed replica set, with no consistent hashing or hinted handoff. Synchronous in-process calls. Read repair inline rather than in the background. And no anti entropy with Merkle trees for keys nobody reads.

## When to use it
<!-- show: points -->
- Replicated key value data with a tunable balance
- When last writer wins or app merges are acceptable
- Not for compare and swap or a single agreed order
- Dynamo, Cassandra, Riak, ScyllaDB
**Arjun:** So when do I reach for quorums?

**Maya:** Replicated key value data where you want to tune consistency, latency and availability per workload, and where last writer wins or application merges are acceptable. Cassandra's consistency levels, like one, quorum and all, are exactly this. So are Riak's N, R and W settings, and ScyllaDB.

**Arjun:** And when not?

**Maya:** When you need linearizable operations, compare and swap, or a single agreed order of updates. Use consensus, Raft or Paxos, for that.

## What to remember
<!-- show: points -->
- Write to W of N, read from R, keep the highest version
- R plus W greater than N makes reads see successful writes
- Read repair heals stale replicas on the read path
- Failed writes may linger; LWW drops concurrent writes
**Arjun:** Let me sum up. Each key lives on N replicas. Writes need W acks, reads ask R and take the highest version. If R plus W is greater than N, reads overlap writes and see the latest successful one, and read repair fixes stale replicas.

**Maya:** Right. Just remember a failed write can still linger, last writer wins can drop concurrent updates, and for true linearizability you need consensus.
