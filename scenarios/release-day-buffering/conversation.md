# Scenario: Everyone Buffers When the New Season Drops

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the release day buffering scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## Noon, and everyone is buffering
<!-- show: title -->
**Arjun:** Maya, the new season went live at noon and every viewer in the country got endless buffering. The origin fell over in the first second. A minute later it restarted, and fell over again. We watched it crash loop for an hour until someone manually blocked edge traffic and let it recover.

**Maya:** So the origin couldn't recover on its own, even though nothing was wrong with its code.

**Arjun:** Right. And two days later a bad deploy took the origin down for ninety seconds, and edges started showing errors for content they'd cached a moment earlier. Are those two incidents related?

**Maya:** They share a root idea: the CDN depends on the origin far more than it should. Let's take them one at a time.

## The symptoms
<!-- show: points -->
- Origin traffic jumps from near zero to one request per edge
- Crash, recover, crash again, at regular intervals
- During an unrelated outage, errors rise in step with cache expiries
**Maya:** First, look at origin traffic at launch. It jumps from near zero to one request per edge, in the very first second. Then the crash pattern: down, back up, down again at regular intervals. That's a crash loop.

**Arjun:** And the second incident?

**Maya:** Errors rose in step with cache expiries. Every edge whose entry happened to expire inside that ninety second window turned into an error. Content that had been fine a moment earlier was suddenly gone.

## Root cause one: every edge misses at once
<!-- show: points -->
- Each edge collapses its own viewers into one fetch
- But 20 edges still make 20 origin fetches in one second
- The origin serves 5 fetches a second
**Arjun:** Don't edges already collapse requests? If ten viewers ask one edge for the manifest, it only fetches once.

**Maya:** They do, and that helps per edge. But at twelve o'clock and one second, every edge in the country is asked for episode one's manifest, none of them has it, and they all fetch from the origin at once. Twenty edges means twenty origin fetches in the same second, against a capacity of five. The origin was sized for steady state refill traffic, not for a synchronised miss.

**Arjun:** So request collapsing at the edge just moves the herd one level up.

**Maya:** Exactly. The herd is now made of edges instead of viewers.

## Root causes two and three: metastable, and expired means gone
<!-- show: points -->
- On restart, every edge still missing the episode retries together
- Same overload, same crash: a stable bad state
- With plain TTLs, an expired entry becomes an error during an outage
**Arjun:** But why did it keep crashing after it restarted? The first rush was over.

**Maya:** Not for the edges. When the origin comes back, every edge that still lacks the episode retries in the same second. That's the same overload that crashed it, so it crashes again. The system has a stable bad state it can't leave on its own. That's what people call a metastable failure.

**Arjun:** And the second incident?

**Maya:** Plain time to live caching. When an entry expires during an origin outage, the edge has nothing to serve, so it returns an error, even though the old manifest would have been perfectly fine.

## The fix: pre-warm, shield, serve stale
<!-- show: points -->
- Pre-warm: push the episode into every tier before release
- Origin shield between the edges and the origin
- Edge refreshes collapse into one fetch per shield TTL
- The shield serves stale content when the origin fails
**Maya:** The fix uses the tiered cache and serve stale patterns, in three changes. First, pre warming. We know the episode is coming, so push it into every tier before release. The launch second then makes zero origin fetches.

**Arjun:** And after the edges' copies expire?

**Maya:** Second change: an origin shield between the edges and the origin. Edges miss into the shield instead of the origin, so all their refreshes collapse into one fetch per shield TTL, however many edges there are. Third, the shield serves stale content when the origin fails. An outage shorter than the grace period is invisible to viewers.

**Arjun:** Why put serve stale at the shield, and not at every edge?

**Maya:** Because the shield is the only tier that talks to the origin. One place keeps the last good copy, and every edge benefits from it.

## What the Go demo does
<!-- show: points -->
- 20 edges, 10 manifest requests each per second, for 7 minutes
- The sixth origin fetch in a second crashes it for 60 seconds
- Separate origin outage from second 240 to second 330
- Fixed: Tier for each edge and the shield, serve-stale with 1 hour grace
**Arjun:** How does the repo simulate this?

**Maya:** Twenty edges each get ten manifest requests per simulated second for seven minutes. The origin serves five fetches a second, and the sixth fetch in a second crashes it for sixty seconds. Separately, it's down from second two hundred and forty to second three hundred and thirty, the bad deploy. A second's viewers at an edge share one in flight fetch, so one failed fetch fails all ten of them.

**Arjun:** And the code for each version?

**Maya:** Broken builds edges with New Tier from the tiered cache package, each with a thirty second TTL, fetching straight from the origin. Fixed builds a shield tier with a sixty second TTL, whose origin access goes through a serve stale cache with a one hour grace and a ten second retry interval. The pre warm fetch happens before the clock starts.

## The results and the limits
<!-- show: points -->
- Broken: 6 crashes, never recovers, 75,000 of 84,000 requests fail
- Fixed: zero origin fetches at launch, zero crashes, zero failures
- Don't pre-warm a whole catalogue: it evicts useful content
- Pulled or takedown content needs a purge that removes stale copies
**Arjun:** How different are the numbers?

**Maya:** Broken crashed the origin six times and never recovered: seventy five thousand of eighty four thousand viewer requests failed. Fixed made zero origin fetches in the launch second, zero crashes and zero failed requests, and the ninety second outage was served from stale.

**Arjun:** Should we just pre warm everything, then?

**Maya:** No, only what you can predict: the first episodes, trailers, artwork. Pushing a whole catalogue evicts useful content from the edges. And serving stale is wrong when old content is harmful, not just old: a pulled episode, a takedown, an expired licence. Those need an explicit purge that removes the stale copy too.

## What to remember
<!-- show: points -->
- Collapsing at each edge still leaves one fetch per edge
- A shield caps origin load at about one fetch per object per TTL
- Pre-warm predictable launches; serve stale through short outages
- Break a crash loop by shedding load and adding jittered retries
**Arjun:** If the origin is crash looping right now, before any of this exists, what do I do?

**Maya:** Break the synchronisation. Shed load at the edges with an error page or a lower quality fallback that doesn't touch the origin, add jittered exponential retries, then re enable traffic gradually. Turning on a shield mid incident also works, because it collapses twenty retries into one. And scale the origin for launches too, but remember the herd grows with the edge count.

**Arjun:** Warm it early, shield the origin, and serve stale when it stumbles.

**Maya:** That's it. The main page links to the tiered cache and serve stale patterns in Go.
