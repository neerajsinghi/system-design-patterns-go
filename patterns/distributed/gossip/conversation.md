# Gossip (Epidemic) Protocol

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the gossip pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## Who is alive in a big cluster?
<!-- show: title -->
**Arjun:** Maya, we're running a cache cluster that's grown to several hundred nodes. Each node needs to know who else is in the cluster, who's alive, and which config version is current. Right now they all poll a central registry, and when it went down last week, the whole cluster lost track of itself.

**Maya:** A central registry is a bottleneck and a single point of failure. The other obvious option, every node broadcasting every update to every other node, costs on the order of N squared messages. With hundreds of nodes, that's a lot of traffic. Gossip is the middle path.

**Arjun:** Gossip as in rumours?

**Maya:** Exactly like rumours, or epidemics. Each round, every node picks a few random peers and swaps what it knows. News spreads by multiplying, without anyone being in charge.

## How news spreads
<!-- show: diagram 1 -->
**Maya:** In the diagram, node forty-two has config version one. In round one, it pushes that config and its heartbeats to node zero, and node zero pulls back the members it knows. That's push pull: both sides leave the exchange knowing everything either one knew.

**Arjun:** And round two?

**Maya:** Now two nodes know, and each of them contacts another peer. Forty-two talks to seventeen, zero talks to three. The informed set roughly doubles every round. The note at the bottom says after about log base two of N rounds, every node has version one.

**Arjun:** For fifty nodes, that's what, six rounds?

**Maya:** Log two of fifty is about five point six, so roughly that, plus a few more because of randomness and lost messages. The key point is that each node sends only a constant number of messages per round, no matter how big the cluster is.

**Arjun:** What if two nodes have different values for the same key?

**Maya:** Each entry carries a version, and merging keeps the newer one. That makes exchanges idempotent and order independent. Hearing the same news twice, or in a different order, changes nothing.

## Failure detection for free
<!-- show: points -->
- Every node bumps its own heartbeat each round
- Heartbeats spread through gossip like any other data
- No increase for Suspect After rounds: suspected dead
- Suspect After must exceed the propagation time
**Arjun:** You mentioned heartbeats. How does that tell me a node is dead?

**Maya:** Every node increments its own heartbeat counter each round and gossips it along with everything else. If a member's heartbeat stops increasing for Suspect After rounds, other nodes suspect it's dead. Membership and failure detection come from the same mechanism.

**Arjun:** How do I set Suspect After?

**Maya:** It's detection speed versus false positives. A small value detects crashes fast, but in a large cluster or with packet loss, a healthy node's heartbeat can take a while to arrive, and it gets wrongly suspected. It has to exceed the propagation time.

**Arjun:** And what happens when a whole rack drops packets? Does gossip fall apart?

**Maya:** It degrades gracefully. Because each node talks to random peers every round, a lost exchange just means the news takes another route a round later. The example runs with twenty per cent of exchanges lost and still converges. That robustness is a big part of why large clusters use it.

## What the Go demo does
<!-- show: points -->
- New Cluster: nodes, fanout, drop rate, suspect after, seed
- Each node starts knowing only itself and seed node zero
- Round uses a start-of-round snapshot: one hop per round
- Merge keeps the higher version and the higher heartbeat
**Arjun:** What does the repo simulate?

**Maya:** New Cluster takes a config: the number of nodes, the fanout, a drop rate, Suspect After, and a random seed. Each node starts knowing only itself and the seed node, n zero. Full membership is learned through gossip. All randomness comes from a seeded generator, so every run is reproducible.

**Arjun:** And a round?

**Maya:** Round bumps every live node's heartbeat, snapshots all state, then lets each node exchange with a fanout of random peers it doesn't suspect. Using the snapshot means information travels at most one hop per round, like a real network. Each exchange is lost with the drop rate probability. Merge keeps the newer versioned value, ties broken by origin, and the higher heartbeat per member.

**Arjun:** And the example?

**Maya:** Fifty nodes, fanout two, twenty per cent message loss. Node forty-two sets a dark mode flag, and the example prints how many nodes have it each round until it converges. Then it crashes node seven and watches suspicion spread until every live node suspects it.

## What it can't do
<!-- show: points -->
- Eventually consistent: nodes disagree for a while
- Never gives agreement or linearizability
- Not for leader identity, locks or money
- Tiny clusters: a direct broadcast is simpler
**Arjun:** Could I use gossip to pick a leader then? Everyone would eventually agree.

**Maya:** No, and that's the important limit. Gossip is eventually consistent. There's a window where nodes disagree, and it never gives you agreement or linearizability. For leader identity, locks or money, use consensus.

**Arjun:** And for a five node cluster?

**Maya:** A direct broadcast is simpler. Gossip shines for membership, failure detection, and slowly changing metadata or aggregates across large clusters where eventual consistency is fine.

## What real systems add
<!-- show: points -->
- Exchange digests first, then only missing entries
- Periodically drop dead members from state
- Seed nodes must be reachable when a node joins
- SWIM probes or phi accrual instead of plain timeouts
**Arjun:** Is the demo how production systems do it?

**Maya:** Simplified. It exchanges full state every time. Real protocols send digests first, just keys and versions, and then only the missing entries. They also periodically drop dead members. Seed nodes speed up bootstrapping, as you can see in the example where everything reaches n zero quickly, but they must be reachable when a node first joins.

**Arjun:** And failure detection?

**Maya:** Real systems use SWIM style direct and indirect probes, or phi accrual detectors, plus a suspect state that a node can refute. Cassandra uses gossip with a phi accrual detector. HashiCorp Serf, Consul and Nomad use memberlist, a SWIM implementation. Amazon's Dynamo paper describes gossip membership, and Redis Cluster gossips over its cluster bus.

## What to remember
<!-- show: points -->
- Each round, swap state with a few random peers
- Versioned merges make exchanges safe in any order
- Updates reach everyone in about log N rounds
- Eventually consistent: never use it for agreement
**Arjun:** Let me summarise. Each round, every node swaps versioned state with a few random peers, and the newer version wins. News reaches everyone in about log N rounds, with constant work per node. Heartbeats in the same stream give failure detection.

**Maya:** Exactly. Tune Suspect After above the propagation time, send digests instead of full state, and never rely on gossip when you need everyone to agree right now.
