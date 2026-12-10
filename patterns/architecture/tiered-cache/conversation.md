# Tiered Cache (CDN Edges, Origin Shield, Pre-warming)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the tiered cache pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Launch night
<!-- show: title -->
**Arjun:** Maya, we launched the new season last night and the origin servers melted for ten minutes. But we have a CDN! Edges in every city. Why did the origin take a beating at all?

**Maya:** Because at launch, every edge misses at the same moment. Even if each edge collapses its own viewers into one request, an origin behind three hundred edges still gets three hundred simultaneous requests for a large object. Often while it's under launch load itself.

**Arjun:** So the CDN works great in steady state and fails exactly when it matters.

**Maya:** That's one of two problems. The other is quieter: the long tail. Let's fix both with tiers.

## The long tail problem
<!-- show: points -->
- Each edge sees only its own region's traffic
- Once an hour in each of 50 cities: cold at every edge
- Globally that title is still requested 50 times an hour
**Arjun:** What's wrong with the long tail? Unpopular content is unpopular.

**Maya:** Locally, yes. Each edge sees only its own region's traffic. Picture a title that's requested once an hour in each of fifty cities. At every edge it's cold, it expires before the next request, so every request goes to the origin.

**Arjun:** But globally it's fifty requests an hour.

**Maya:** Exactly. Something that saw all fifty would keep it warm. No single edge can, because no single edge sees enough of the traffic.

## Edges, shield and origin
<!-- show: diagram 1 -->
**Maya:** Here's the layout. Viewers in Mumbai, Delhi and Chennai hit their own edge caches. When an edge misses, it doesn't go to the origin. It goes to the origin shield, a mid-tier cache that sits between all edges and the origin.

**Arjun:** And the shield also coalesces?

**Maya:** Yes, that's the key. Edges coalesce their own viewers. The shield coalesces the edges. So the origin sees one fetch per object, as the label says, no matter how many edges miss. And because the shield sees everyone's traffic, it also catches that long tail.

**Arjun:** What are the dotted lines?

**Maya:** The pre-warm job. For predictable launches, you fetch the content once and push it into the shield and every edge before traffic arrives. Then the very first viewer is already a hit.

## What the Go demo does
<!-- show: points -->
- A Fetcher is a function from context and key to a value
- A Tier's Fetch has the same shape, so tiers compose
- Each tier is a TTL cache with request coalescing
- Prewarm fetches once from origin and pushes into every tier
**Arjun:** How does the repo build a topology?

**Maya:** Very neatly. A Fetcher is just a function that takes a context and a key and returns a value. The origin is a Fetcher, and a Tier's Fetch method has the same signature. So you build a shield with the origin as its parent, then edges with the shield's Fetch as their parent. Remove the shield by passing the origin straight to the edges.

**Arjun:** And inside a tier?

**Maya:** Each tier is a T T L cache with request coalescing. The first miss for a key starts a fetch from the parent in a goroutine, and concurrent misses wait on the same call. Errors go to every waiter and are never cached. There's also Put to push a value, Purge to remove one, and Stats with a hit ratio.

## The numbers
<!-- show: points -->
- 5 city edges, 2,000 viewers each, all asking for episode 1
- No shield: 5 requests reach the origin
- With a shield: 1 request reaches the origin
- Pre-warmed: 0 requests leave the edges
**Arjun:** What does the example show?

**Maya:** It simulates a new season going live: five city edges with two thousand viewers each, all requesting episode one at once. With no shield, five requests reach the origin, one per edge. With a shield, one. Pre-warmed, zero requests even leave the edges.

**Arjun:** Five versus one doesn't sound dramatic.

**Maya:** Scale it to three hundred edges and a large video file, and it is. Then the example runs an hour of long-tail catalogue browsing. The edges hit about seventy per cent, the shield catches about eighty per cent of what the edges miss, and the origin serves only about five per cent of all requests.

**Arjun:** Why is the shield so much better at the long tail than the edges?

**Maya:** Two reasons in that run. The catalogue has two thousand titles with skewed popularity, and each edge only sees its own city, so a niche title expires at the edge between requests. The edge T T L is five minutes, while the shield keeps entries for an hour and sees all five cities pooled together. Same title, five times the traffic, twelve times the lifetime.

## A subtle bug avoided
<!-- show: points -->
- The shared fetch is detached from the first caller's cancellation
- One impatient viewer must not fail everyone waiting
- Errors are shared with waiters but never cached
**Arjun:** Anything tricky in the coalescing?

**Maya:** One subtle thing. The fetch from the parent is detached from the first caller's cancellation, using context without cancel. Imagine the first viewer closes the tab. If their cancellation killed the shared fetch, every other viewer waiting on that same call would fail too.

**Arjun:** So one impatient user can't break it for thousands.

**Maya:** Right. There's a test for exactly that, caller cancellation does not fail others. And errors are passed to every waiter but never cached, so a temporary origin hiccup doesn't get pinned in the cache for a whole T T L.

## The costs
<!-- show: points -->
- An extra hop on every edge miss adds latency
- The shield must be scaled and replicated, or it is a new SPOF
- Push too much pre-warmed content and you evict useful data
- Purges must reach every tier
**Arjun:** What do I give up?

**Maya:** An extra hop on every edge miss, so a bit more latency on misses. And the shield is a concentration point. It must be scaled and replicated, or it becomes the origin's new single point of failure.

**Arjun:** And pre-warming?

**Maya:** It needs a schedule and storage. Push too much and you evict content that was actually useful. Also, purges must reach every tier. If you purge the edges but forget the shield, the edges just refetch the stale copy from the shield.

**Arjun:** When would I skip all this?

**Maya:** For highly personalised or uncacheable responses, which pass through every tier for nothing, and for small single-region deployments where one cache layer already sees all the traffic.

## What to remember
<!-- show: points -->
- Edges coalesce viewers; the shield coalesces edges
- The origin sees about one request per object per shield TTL
- The shield's pooled traffic rescues the long tail
- Pre-warm predictable launches; purge every tier
**Arjun:** Let me summarise. Put a shield between the edges and the origin, so the origin sees one request per object, and pre-warm anything with a launch date.

**Maya:** Yes. And remember the shield helps every day, not just at launch, because it pools everyone's long tail.

**Arjun:** This is what Cloudflare Tiered Cache and CloudFront Origin Shield sell as a setting?

**Maya:** Exactly, along with Fastly shielding and Akamai tiered distribution. And Netflix Open Connect fills appliances inside ISPs with tomorrow's popular titles during off-peak hours: pre-warming at continental scale.
