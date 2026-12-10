# Strangler Fig

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the strangler fig pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The rewrite proposal
<!-- show: title -->
**Arjun:** Maya, leadership finally agreed to replace the old order monolith. The plan on the table is a full rewrite, a feature freeze for six months, and one big cutover weekend. I have a bad feeling about it.

**Maya:** You should. A big-bang rewrite takes months, freezes features, and usually ends in one terrifying cutover weekend with no easy way back. Meanwhile the legacy system keeps serving real users and keeps changing under you, so the target keeps moving.

**Arjun:** But we can't keep the monolith forever.

**Maya:** You don't have to. You replace it piece by piece, with real traffic, and a way back at every step. That's the strangler fig pattern.

## Where the name comes from
<!-- show: points -->
- A routing facade sits in front of the legacy system
- Rebuild one capability at a time in the new system
- Move its traffic gradually, with instant rollback
- When legacy serves nothing, switch it off
**Arjun:** Why strangler fig?

**Maya:** Martin Fowler named it in two thousand and four, after the strangler figs he saw in the Queensland rainforest. The fig grows around its host tree until the host is gone and the fig stands on its own. Your new system grows around the old one the same way.

**Arjun:** Mechanically, what does that mean?

**Maya:** You put a routing facade in front of the legacy system. You re-implement one capability at a time in the new system, and move its traffic over through the facade. Start with a small percentage, grow it, and keep rollback instant. Eventually the legacy system serves nothing and you switch it off.

## The router in the middle
<!-- show: diagram 1 -->
**Maya:** This diagram is a snapshot mid-migration. Clients only ever talk to the strangler router. Slash orders goes one hundred per cent to the new orders service. But slash orders slash export is at zero per cent, so it still goes to the legacy monolith.

**Arjun:** Because export hasn't been ported yet?

**Maya:** Exactly. And slash billing, plus everything else, still goes to legacy too. Clients don't know or care which system answered. The facade is the seam that makes this possible.

**Arjun:** How does the router decide between slash orders and slash orders slash export, when both prefixes match?

**Maya:** Most specific wins. Longer prefixes beat shorter ones, and a method-specific rule beats an any-method rule. So those two rules coexist happily.

## What the Go demo does
<!-- show: points -->
- NewRouter takes a legacy handler and a modern handler
- SetRule adds or updates a rule at runtime; 0 per cent is rollback
- Rules are sorted most specific first
- Every response carries an X Served By header
**Arjun:** Walk me through the repo's router.

**Maya:** NewRouter takes two HTTP handlers, legacy and modern. In the example they're reverse proxies to two local servers, a monolith and an orders service. With no rules, everything goes to legacy. Then SetRule adds or updates a rule at runtime, with a method, a prefix and a percentage. It's safe while serving traffic.

**Arjun:** And the example plays out a migration?

**Maya:** In phases. Phase zero, everything hits the monolith. Then orders goes to a ten per cent canary, then fifty. Then there's an error spike, and they roll back to zero with one call. After the fix ships, orders goes to one hundred, but export stays at zero. Every response carries a served by header, and a Counts method reports totals, so you can watch progress.

## Sticky, monotonic buckets
<!-- show: points -->
- Bucket: a hash of route plus user ID, modulo 100
- Sticky: a user always sees the same backend for a route
- Monotonic: raising 10 to 50 per cent only adds users
- Different routes canary on different users
**Arjun:** How does ten per cent work? Random per request?

**Maya:** No, random per request would be terrible: a user's orders page would flip between systems on every refresh. The router hashes the route plus a stickiness key, by default the X user ID header, and takes it modulo one hundred. If the bucket is below the percentage, the user goes to the new system.

**Arjun:** So a user stays put.

**Maya:** Three properties, and the tests check all of them. Sticky: a user always sees the same backend for a route. Monotonic: raising ten per cent to fifty only adds users, nobody flips back and forth. And per-route spread: because the route is in the hash, different routes canary on different users, so the same unlucky people don't test everything.

## The hard parts
<!-- show: points -->
- Two systems in production for a long time
- Shared data: same database, or syncing between them
- The facade is critical and can become a bottleneck
- Migrations stall at 90 per cent; the last endpoints are ugliest
**Arjun:** This sounds almost too clean. What goes wrong?

**Maya:** First, you run two systems in production for a long time, which costs more to run and operate. Second, and hardest, is shared data. Both systems may need the same database, or you need syncing between them. Patterns like the transactional outbox and CQRS help there.

**Arjun:** And the facade itself?

**Maya:** It's a critical new component and a potential bottleneck, so treat it like production infrastructure. And watch out for the classic failure: migrations stall at ninety per cent. The last endpoints are the ugliest, nobody wants them, and you end up running both systems forever.

**Arjun:** If the new service starts failing at fifty per cent, does someone have to notice and roll back by hand?

**Maya:** In this router, yes: it only routes. The README pairs it with a circuit breaker, so calls fall back to legacy automatically if the new service misbehaves. Either way, watch the served by header and the error rates per backend, so you can compare the two systems on the same traffic.

## When not to use it
<!-- show: points -->
- Good: large legacy systems that must keep running
- Best with HTTP or messages, where calls can be intercepted
- Bad: small systems you can rewrite and swap safely
- Bad: no seam to route on, like embedded libraries or batch jobs
**Arjun:** Is this always better than a rewrite?

**Maya:** No. If the old system is small enough to rewrite and swap safely, just do that. The pattern earns its cost on large legacy systems that must keep running, especially HTTP or message-based ones where requests can be intercepted.

**Arjun:** What if we can't intercept the calls?

**Maya:** Then it doesn't work. Deeply embedded libraries or batch jobs with no seam give you nothing to route on. You need a seam. In practice the facade is usually an API gateway or load balancer, which is what the AWS and Azure guidance describe.

## What to remember
<!-- show: points -->
- Never bet the business on one cutover weekend
- Route through a facade, move one capability at a time
- Sticky, monotonic percentages with rollback as a config change
- Plan for shared data and the stubborn last ten per cent
**Arjun:** Let me summarise. Put a router in front, port one endpoint at a time, canary it to sticky users, and roll back by setting the percentage to zero.

**Maya:** That's it. Value ships continuously instead of after a rewrite, and rollback is a config change, not a crisis.

**Arjun:** And budget real time for the data and the last few endpoints.

**Maya:** Exactly. Finishing is the hard part. Plan the switch-off date from the start.
