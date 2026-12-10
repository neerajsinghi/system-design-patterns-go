# Backend for Frontend (BFF)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the backend for frontend pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## One API, three unhappy clients
<!-- show: title -->
**Arjun:** Maya, our orders API serves the web dashboard, the phone app and now a smart TV app. The phone team says responses are huge. The web team wants more fields. Every week someone asks for another query flag, and I'm scared to change anything.

**Maya:** That's the classic sign. The web app wants full order histories with line items. The phone wants three summary cards and a small payload. With one general purpose API, each client over fetches, makes many round trips, or pushes you to add per client flags until nobody can change the API safely.

**Arjun:** So what, one API per client? That sounds like a lot of duplication.

**Maya:** One thin backend per client type, yes. It's called backend for frontend, or BFF. Done right, the duplication is small and the freedom is large.

## The shape of it
<!-- show: diagram 1 -->
**Maya:** Look at the diagram. The web app talks only to the web BFF. The mobile app talks only to the mobile BFF. Both BFFs call the same two shared services: the profile service and the order service.

**Arjun:** So the shared services don't change at all?

**Maya:** They don't need to know who's calling. Every BFF composes, trims and formats the data for its own client. Domain logic stays in the shared services. Presentation logic lives in the BFF. That line is the most important rule of the pattern.

**Arjun:** Who owns each BFF?

**Maya:** Usually the team that owns that client. The mobile team can reshape its payload without a meeting with the web team or the order service team. That ownership is half the value.

## What goes in a BFF, and what doesn't
<!-- show: points -->
- In the BFF: composing, trimming, formatting for one client
- In the BFF: that client's failure and caching policy
- In the services: business rules, prices, permissions
- Shared logic leaking into BFFs is the main way this goes wrong
**Arjun:** Where do I draw the line? Say, calculating an order total.

**Maya:** If the total is a business rule, like discounts or tax, it belongs in the order service, so every client sees the same number. In this demo, the BFF just sums line items to show a total, which is formatting. The moment two BFFs start re-implementing the same rule slightly differently, you have a bug waiting to happen.

**Arjun:** So the risk is the BFF quietly becoming a second order service.

**Maya:** Exactly. Shared logic tends to leak into BFFs. Keep business rules in the services, and keep the BFFs boring.

## Each client picks its own failure policy
<!-- show: points -->
- Web BFF: any downstream error becomes a 502
- Mobile BFF: orders down still returns 200 with orders unavailable
- Mobile BFF: no profile means nothing to render, so 502
- Degradation is a client decision, so it lives in the BFF
**Arjun:** What happens when the order service is down?

**Maya:** That's where BFFs really earn their keep, because the answer depends on the client. The web page can't render with missing data, so the web BFF turns any downstream error into a five oh two.

**Arjun:** And mobile?

**Maya:** The mobile BFF still returns two hundred, with a flag called orders unavailable set to true. The app renders its header with the name and avatar and shows a placeholder where the orders would be. That's a fallback, and it's a client specific decision, so it belongs in the BFF, not in the shared service.

**Arjun:** What if the profile service is the one that fails?

**Maya:** Then mobile has nothing useful to render, so it also returns a five oh two. Each BFF decides which pieces are essential for its screen.

## What the Go demo does
<!-- show: points -->
- Profile Service and Order Service are shared interfaces
- fetch Both calls them concurrently and sorts a copy, newest first
- Web BFF returns everything; Mobile BFF returns 3 summaries
- Same request: 1,019 bytes on web, 219 bytes on mobile
**Arjun:** Show me the repo's code.

**Maya:** Profile Service and Order Service are the shared downstream interfaces, and both BFFs depend on the same implementations. A helper called fetch Both calls the two services concurrently and sorts orders newest first. It sorts a copy, so it never reorders a slice the service still owns. That's a subtle bug people hit when they sort in place.

**Arjun:** And the two BFFs?

**Maya:** Web BFF's handler returns the full profile and every order with line items and totals. Mobile BFF's handler returns only the name, avatar and the newest few order summaries, with an item count instead of the items. The recent limit defaults to three. In the example, the same request costs one thousand nineteen bytes on web and two hundred nineteen on mobile.

**Arjun:** Almost five times smaller, on a slow phone network.

**Maya:** And one round trip instead of two, because the BFF calls both services in parallel on the fast internal network.

## The costs
<!-- show: points -->
- More deployables and some duplicated composition code
- One more network hop for every request
- Shared service changes must be checked against several BFFs
**Arjun:** What does this cost us operationally?

**Maya:** More deployables, each with its own pipeline and monitoring. Some composition code is duplicated across BFFs. There's one more hop per request. And when a shared service changes, you have to check it against several BFFs instead of one API.

**Arjun:** Is that duplication really acceptable?

**Maya:** Usually, yes, as long as it's presentation code. Two BFFs each picking fields out of an order is fine. Two BFFs each computing refunds is not.

**Arjun:** And timeouts? If the order service hangs, does the phone hang too?

**Maya:** No. Each BFF bounds its downstream calls with its own timeout, two seconds by default in this demo. A hung order service becomes an error after that, and then the client's failure policy kicks in: a five oh two for web, a placeholder for mobile.

## When not to use it
<!-- show: points -->
- Use it when clients differ in screen, network, cadence or team
- Skip it with one client, or clients that need the same shapes
- An API gateway or a flexible query API like GraphQL may be enough
**Arjun:** When would you not bother?

**Maya:** With a single client, or several clients that need the same shapes. A plain API gateway, or a flexible query API such as GraphQL, may be enough. Use a BFF when clients really differ in screen size, network, release cadence or team ownership, and one general API keeps growing client specific flags.

**Arjun:** Who actually does this?

**Maya:** Sam Newman named and described it after its use at SoundCloud, which built separate backends for its web and mobile clients. Netflix runs device specific adapter layers so each device family gets tailored responses.

## What to remember
<!-- show: points -->
- One thin backend per client type, owned by that client's team
- Same shared services underneath, no business rules in the BFF
- Each BFF trims payloads and chooses its own degradation
- One client, or identical needs? You do not need it
**Arjun:** So: one thin backend per client, shared services underneath, presentation in the BFF, business rules in the services, and each client decides how to degrade.

**Maya:** That's it. Think of BFFs as gateways specialised per client. If they start to look like services, something leaked.
