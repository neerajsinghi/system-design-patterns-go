# Scenario: One Short Link Takes Down the URL Shortener

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the hot short link scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## Redirects fail during the cricket final
<!-- show: title -->
**Arjun:** Maya, our URL shortener is failing redirects in the middle of the cricket final. The cache cluster has sat at fifteen per cent utilisation for months, and now one of the three nodes is pinned on CPU and timing out. I added a fourth node and nothing changed.

**Maya:** Did anything unusual happen just before it started?

**Arjun:** A broadcaster tweeted a short link to the live scorecard. Within a minute that one link was ninety per cent of all redirects.

**Maya:** Then you've found it already. One link, one key, and a key lives on exactly one node. Let's walk through why that hurts so much.

## The investigation
<!-- show: points -->
- One cache node saturated, the other two nearly idle
- Total cluster load well within capacity
- Unrelated links on the hot node fail too
- App servers spend their time on round trips for a value that never changes
**Arjun:** What should I have looked at first?

**Maya:** Per node load, not cluster load. The cluster average looks fine. But one node is saturated while the other two sit nearly idle. That shape, one hot node and idle neighbours, almost always means one hot key.

**Arjun:** But then why are other links failing? They're not viral.

**Maya:** Because thousands of unrelated links happen to hash to that same node. They queue behind the scorecard link and time out with it. And notice what the app servers are doing: making a network round trip thousands of times a second for a redirect target that never changes.

## Root cause: keys are spread, traffic is not
<!-- show: points -->
- 6,000 redirects a second, 90 per cent for one link
- The hot node gets about 5,600 operations a second against 2,000
- The other two nodes get about 250 each
- A fourth node moves the key, it can't split it
**Maya:** A sharded cache spreads keys evenly, not traffic. With six thousand redirects a second and ninety per cent for one link, the node holding that key receives about five thousand six hundred operations a second, against a capacity of two thousand. The other two get about two hundred and fifty each.

**Arjun:** And adding a node just reshuffles which node owns the key.

**Maya:** Exactly. The viral key still maps to exactly one node, so its load can never be split by adding more. You could add ten nodes and one of them would still melt.

## The fix: a two-tier cache
<!-- show: points -->
- L1: an in-process cache on every app server, with a one second TTL
- Each server fetches the viral link about once a second
- Hot-key replication: the key is stored on all three nodes
- Each read picks a replica at random
**Maya:** The fix is the two tier cache pattern, with two changes. First, an in process L1 cache on every app server, with a one second time to live. Now each server fetches the viral link from the cluster about once a second instead of thousands of times.

**Arjun:** That alone sounds like it would do it. Why the second change?

**Maya:** Because whatever still reaches the cluster should not pile onto one node either. So the hot key is replicated onto all three nodes, and each read picks one at random. Together, the load on the old hot node drops from about five thousand six hundred operations a second to about two hundred and fifty, and the busiest node second in the whole run is around four hundred and forty.

**Arjun:** And rejected redirects?

**Maya:** About a hundred and ten thousand over thirty seconds in the broken run. Zero in the fixed one.

## What the Go demo does
<!-- show: points -->
- Each simulated second sends 6,000 redirects to random app servers
- 10 per cent go to a long tail of 5,000 other links
- The cluster is the Shared type, counting operations per node
- The link is edited halfway through second 15
**Arjun:** How does the repo reproduce this?

**Maya:** Each simulated second sends six thousand redirects to random app servers. Ten per cent go to a long tail of five thousand other links, the rest to the viral one. The cache cluster is the Shared type from the two tier cache package, which counts operations per node. Anything over a node's capacity in a given second counts as rejected.

**Arjun:** And there's an edit in the middle?

**Maya:** Yes, halfway through second fifteen, the link's target is changed through one server. That server invalidates the cluster and its own L1. The other servers' L1 copies are left to expire on their own, which is how the demo measures the staleness cost. The broken and fixed versions are the same run function, just with and without the L1 and the replication option.

## The trade-off: brief staleness
<!-- show: points -->
- After an edit, other servers serve the old target until L1 expires
- Measured: about half a second, bounded by the one second TTL
- For an urgent change, push invalidations over pub sub
- Or use Redis client-side caching, which tracks L1 copies
**Arjun:** So what did we give up?

**Maya:** Freshness. When the link's target is edited, servers that already hold it in L1 keep redirecting to the old target until their entry expires. In the demo that was about half a second, and never more than the one second TTL. For a redirect, that's an easy trade.

**Arjun:** What if the link was hijacked and must change instantly?

**Maya:** Then you push invalidations to every server's L1 over pub sub, or use Redis client side caching, which tracks which clients hold a key and invalidates their copies. The tests check both sides: the fixed version keeps every node within capacity and every edit visible within the TTL, and only the fixed version pays any staleness at all.

## Preventing the next one
<!-- show: points -->
- Detect hot keys: sample requests, or count keys in a sliding window
- Redis can report hot keys with an LFU-based scan
- A CDN can cache the redirect at the edge with a short TTL
- Hot writes, like a like counter, need sharded counters instead
**Arjun:** How do we know a key is hot before it hurts?

**Maya:** Sample requests at the app or proxy, use Redis's hot keys scan, which is based on least frequently used tracking, or count keys in a sliding window on each client and promote anything above a threshold into replication.

**Arjun:** Couldn't a CDN just absorb all of this?

**Maya:** For a redirect service, yes, that's a good answer too. Cache the redirect response at the edge with a short TTL. It's the same idea, one tier further out. But remember this only works for reads. If the hot key is written, like a like counter, L1 and replication don't help. That's what sharded counters are for.

## What to remember
<!-- show: points -->
- A sharded cache spreads keys, not traffic
- One hot node with idle neighbours means one hot key
- Add a short-lived L1 and replicate the hot key
- The price is staleness bounded by the L1 TTL
**Arjun:** So adding nodes was never going to help, because the problem was one key, not too little capacity.

**Maya:** Right. Look at per node load, find the hot key, keep it close to the app in a short lived local cache, and spread what's left across replicas. You pay with a second of staleness, which for a redirect is nothing.

**Arjun:** Cache it locally, copy it widely, accept a second of stale.

**Maya:** That's it. The main page has the numbers and a link to the two tier cache pattern in Go.
