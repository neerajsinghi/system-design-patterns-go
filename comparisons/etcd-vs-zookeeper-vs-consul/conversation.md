# etcd vs ZooKeeper vs Consul

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between etcd, ZooKeeper and Consul. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, our billing job runs on three machines, and last week two of them both charged the same invoices. I need exactly one leader. People keep saying etcd, ZooKeeper or Consul. Which one?

**Maya:** All three keep a small amount of critical data on three or five servers, agree on every write through a leader and a majority, and let a client hold something that disappears when it dies: a lease, an ephemeral node or a session. The difference is the client model and what comes in the box.

## etcd: leases and watches
<!-- show: diagram 1 -->
**Maya:** Here is leader election on etcd. Candidate A grants a lease with a ten second time to live. Then it runs a transaction: if the leader key is absent, put it, attached to the lease. The leader appends that to the Raft log, a majority acknowledges, and A wins at revision eight hundred and twelve.

**Arjun:** And the watcher at the end?

**Maya:** Every change gets a cluster-wide revision, so a watcher can ask for everything after eight hundred and twelve and get changes in order without gaps. When A stops sending keepalives, the lease expires and the key is deleted. That deletion is an ordinary event the watcher sees, so another candidate can step in.

**Arjun:** What if the watcher was disconnected for a long time?

**Maya:** If that revision has been compacted, it gets an error. It must re-read the current state and start a new watch from that read's revision. Kubernetes informers do exactly this.

## ZooKeeper: ephemeral sequential nodes
<!-- show: diagram 2 -->
**Maya:** ZooKeeper is tree-shaped. Client B opens a session and creates an ephemeral sequential node under slash election. The server appends a counter, so B gets node seven. Then B sets a watch on node six only, the one just before its own.

**Arjun:** Why only its predecessor? Why not watch the whole folder?

**Maya:** To avoid a herd. When client A's session expires, node six is deleted, and exactly one client wakes up. B checks the children, sees it is now the lowest, and becomes leader. Watch everything, and one departure wakes every candidate.

**Arjun:** And the watch keeps firing after that?

**Maya:** Classic watches fire once and must be set again, so you can miss intermediate changes. The recipe is to re-read while setting the next watch. Persistent and recursive watches, added in three point six, remove that step.

## Consul: agents and gossip
<!-- show: diagram 3 -->
**Maya:** Consul looks different. Every node runs an agent that registers local services and runs their health checks. Agents gossip with each other over the LAN to detect failed nodes, and only the three or five servers take part in Raft.

**Arjun:** So a caller asks the servers directly?

**Maya:** It asks its local agent, over DNS or HTTP, for healthy instances of a service. Servers in different datacenters connect through WAN gossip. The key-value store and sessions, tied to a node's health checks, give you locks and election through the same Raft core. But that is a side feature. Its main value is the catalogue and health checks.

## What dead really means
<!-- show: points -->
- A lease or session expires when renewals stop
- A paused client looks exactly like a crashed one
- Protect resources with a fencing token, not just a lock
- etcd reads are linearizable; ZooKeeper reads may be stale
**Arjun:** Back to my double charge. If we use an etcd lock, are we safe?

**Maya:** Not on its own. None of these systems can tell a crashed client from a paused one: a long GC pause, a frozen VM. A former leader wakes up still believing it holds the lock. The fix is a fencing token checked by the resource you protect, like etcd's revision, the ZooKeeper sequence number, or Consul's lock index.

**Arjun:** And reads? Can I trust what I read?

**Maya:** Know your mode. etcd reads are linearizable by default. ZooKeeper reads come from whichever server you are connected to and may lag, until you call sync. Consul reads from the leader with a short stale window, and DNS uses stale reads.

## Size and server count
<!-- show: points -->
- These are stores for small, hot metadata, not databases
- etcd default storage quota is 2 GiB, suggested maximum 8 GiB
- ZooKeeper keeps the whole tree in memory
- Use three or five voters; four still tolerates only one failure
**Arjun:** Could we keep job queues in etcd while we are at it?

**Maya:** Please do not. etcd's default request limit is one and a half mebibytes. ZooKeeper caps each node's data at about one megabyte. Every write goes through the leader and a durable write on a majority, so throughput is bounded by disk sync latency. Keep high-churn data elsewhere.

**Arjun:** Then more servers to go faster?

**Maya:** The opposite. More voters means more acknowledgements per write. Four members tolerate one failure, the same as three, while needing more acks. Scale reads with stale reads or caches fed by watches.

## Where each one sits
<!-- show: diagram 4 -->
**Maya:** This chart puts scope left to right and operational weight bottom to top. etcd and ZooKeeper are on the left, primitives only. etcd is a single Go binary, while ZooKeeper needs a JVM ensemble and careful session tuning, so it sits higher. Consul is top right: heavy, because of an agent on every node, which is what buys health checks.

**Arjun:** And Postgres locks, bottom left?

**Maya:** For one leader or one lock, a lease row or advisory lock in a database you already run can beat all three.

## How to decide
<!-- show: diagram 5 -->
**Arjun:** So for our billing job?

**Maya:** Follow the chart. On Kubernetes already? Use etcd through Kubernetes Leases and watches. If the main job is service discovery with health checks, Consul. If software you run requires it, like HBase, SolrCloud or older Kafka, ZooKeeper. Then: only one leader or lock, and a database already exists? Use a lease row or advisory lock. Otherwise, etcd.

**Arjun:** We do have Postgres. So a row with an expiry and a version column, updated with compare-and-swap.

**Maya:** Exactly, and pass that version to the billing writes as your fencing token. One fewer system to run.

## What to remember
<!-- show: points -->
- All three: a majority quorum plus something that dies with the client
- etcd for primitives, ZooKeeper when required, Consul for discovery
- A lock without a fencing token is not safe
- Kafka no longer needs ZooKeeper since 4.0
**Arjun:** Quick check on licences. Is Consul still open source?

**Maya:** HashiCorp moved Consul to the Business Source License in August twenty twenty-three, so check whether that matters for you. etcd and ZooKeeper are Apache two point oh. And Kafka four point oh removed ZooKeeper in favour of KRaft.

**Arjun:** Pick by the client model, and always fence.

**Maya:** That is the lesson. The patterns on the main page, like leader election and fencing tokens, show each piece in Go.
