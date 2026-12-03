# Scenario: The API Gateway Melts During the Sale

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the API gateway bottleneck scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## The sale starts and everything times out
<!-- show: title -->
**Arjun:** Maya, the flash sale started at noon and traffic went up four times in a second. The gateway CPU hit ninety nine per cent and every client's p99 went to the two second timeout. But the backend dashboards are green. How can everything be failing when the services are healthy?

**Maya:** Because most requests never reach them. The gateway is choking before it ever forwards anything. The backends look healthy because they are mostly idle. That's the first clue: when the edge is red and everything behind it is green, the problem lives in the edge, or in something the edge depends on.

## Scaling out made it worse
<!-- show: points -->
- Autoscaler added a gateway: CPU fell to 80 per cent, latency kept rising
- Fifteen seconds in: almost every request is a 504
- Gateway CPU then drops to 25 per cent during the outage
- The auth service runs flat out on checks nobody is waiting for
**Arjun:** The autoscaler did add a third gateway. CPU dropped, so why did latency keep climbing?

**Maya:** Because the queue just moved somewhere else. A few seconds later the gateway was answering almost everything with a 504, and its CPU sat at twenty five per cent. Meanwhile the auth service was running flat out, validating tokens for requests the gateway had already given up on.

**Arjun:** So the autoscaler saw low CPU and decided everything was fine.

**Maya:** Exactly. The symptom it watches went away while the outage continued. That's why you scale on what users feel, latency and errors, as well as CPU.

## Root cause one: auth on every request
<!-- show: points -->
- The gateway asks the auth service to validate every bearer token
- Auth was sized at 3.6 times normal load; the sale brought 4.1 times
- Once its queue is longer than the timeout, every check is wasted
- That is a metastable failure: it outlives the traffic spike
**Maya:** The gateway called a central auth service for every single request. That service was sized for three point six times the normal load, and the sale brought four point one times. So its queue grows without limit.

**Arjun:** But a slow auth check just adds a bit of latency, right?

**Maya:** Until the queue is longer than the gateway's timeout. Then the gateway gives up, but the auth service never hears about it, so it still does the check. Every check becomes wasted work. That's a metastable failure: it doesn't end when the traffic does, because the backlog keeps it saturated.

## Root causes two and three: handshakes and a noisy partner
<!-- show: points -->
- A new TCP and TLS connection to the backend for every request
- Handshake CPU costs five times the actual proxying
- Closed sockets sit in TIME WAIT for 60 seconds, eating ports
- One partner with a retry bug sent ten times its normal volume
**Arjun:** You said the backend was healthy, yet it refused connections. Why?

**Maya:** The gateway opened a fresh TCP and TLS connection to the backend for every request and closed it after. A client side handshake costs one and a half milliseconds of CPU, five times the cost of proxying itself. Every close leaves a socket in TIME WAIT for sixty seconds, and while CPU is pinned, half open connections wait for their handshake and fill the backend's connection limit of seventy.

**Arjun:** And the partner with the retry bug?

**Maya:** Sending five hundred requests a second against a normal fifty, and each one cost an auth check, a handshake and a backend slot. One client ID was a third of all traffic, and nothing separated it from everybody else.

## The fix: three patterns at the edge
<!-- show: points -->
- API gateway: verify the signed token locally, with a small cache
- Connection pool: 16 connections per gateway, 4 times 16 fits under 70
- Token bucket per client ID: 100 requests a second, burst 100
**Maya:** The fix keeps the same traffic, fleet and autoscaler, and changes three things. First, the token is signed, so the gateway checks the signature itself, with a cache of verified tokens. Auth service calls drop from one per request to zero.

**Arjun:** And the connections?

**Maya:** A bounded connection pool per gateway, sixteen connections, sized so even four gateways fit under the backend's limit of seventy. Handshakes drop from about a thousand a second to almost none. Third, a token bucket per client ID, checked right after verification. The noisy partner gets fast four twenty nines at its quota, and nobody else sees one.

**Arjun:** Why not just cache the auth service's answers? That seems like the smaller change.

**Maya:** It helps, and most teams try it first. But a new gateway starts with a cold cache, and a deploy flushes caches, so the full request rate hits the auth service at once, exactly when you're scaling out for a spike. A signature check needs nothing from anyone, so a new gateway is ready immediately.

**Arjun:** And how did you pick sixteen for the pool?

**Maya:** The backend limit of seventy divided by the largest fleet, four gateways. Then check it with Little's law: about four hundred and twenty five requests a second per gateway times thirty milliseconds is roughly thirteen connections, so sixteen leaves headroom for bursts.

**Arjun:** Do we really need all three?

**Maya:** The tests say yes. Run the fix without quotas and the noisy partner takes the pooled connections, so well behaved p99 goes back to two seconds.

## What the Go demo does
<!-- show: points -->
- Discrete-event simulation: 20 seconds before the sale, 60 seconds of it
- Same traffic for broken and fixed, from seeded random generators
- Real packages: Token Verifier, connection pool, Keyed token bucket
- Fixed: p99 70 milliseconds, all well-behaved requests served
**Arjun:** How does the repo actually show this?

**Maya:** It's a discrete event simulation on a simulated clock, eighty seconds in about a fifth of a second of CPU. Ten well behaved clients, the noisy partner, and a twelfth client whose token gets revoked. Both designs see identical arrivals and identical backend latencies, and the broken and fixed programs print a timeline per second.

**Arjun:** Is the auth logic faked?

**Maya:** No. Tokens are real HMAC tokens made by Sign H S two fifty six and checked by a Token Verifier per gateway. Each gateway borrows from a real connection pool, and the quota is the Keyed token bucket. In the fixed run, peak gateway CPU is sixteen per cent, p99 for good clients is seventy milliseconds, and every one of their requests is served.

## The trade-off: revocation delay
<!-- show: points -->
- A revoked token kept working until its expiry, 14 minutes later
- Keep access tokens short-lived and refresh through the auth service
- Push a small deny list of revoked token IDs to every gateway
- The cache must never extend a token past its expiry
**Arjun:** What did we give up by taking auth off the path?

**Maya:** Instant revocation. In the fixed run, a revoked token was served a hundred and sixty eight times, until it expired fourteen minutes later. You accept that delay by keeping access tokens short lived, five to fifteen minutes, and refreshing them through the auth service, which can refuse.

**Arjun:** And for urgent cases, like a stolen token?

**Maya:** Push a small deny list of revoked token IDs to every gateway and check it locally, so the auth service stays off the request path. Also, the cache must never extend a token past its expiry. The tests check that on a fake clock.

## What to remember
<!-- show: points -->
- Green backends behind a red gateway: look at the edge and its dependencies
- Verify signed tokens at the edge, not with a remote call
- Pool upstream connections; size the pool from the backend limit
- Give every client a quota so one partner can't take everyone's capacity
- Scale on latency and errors, and give the auth service deadlines
**Arjun:** So the gateway wasn't really the only bottleneck. It was the auth service, the handshakes and the partner, all piling up behind it.

**Maya:** Right, and that's why scaling out the gateway scaled the problem. Even after the fix, give the auth service deadlines: the gateway sends its remaining budget, and the auth service drops checks whose caller already gave up. Otherwise the next spike that reaches it causes the same pile up.

**Arjun:** Verify locally, reuse connections, limit per client, and watch what users feel.

**Maya:** That's the whole incident. The main page has the full numbers and links to each pattern in Go.
