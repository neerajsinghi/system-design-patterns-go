# API Gateway

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the API gateway pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## Every service checks every ticket
<!-- show: title -->
**Arjun:** Maya, we split the monolith into a users service and an orders service. Now the mobile app needs two addresses, both services validate tokens on their own, and the home screen makes two round trips over a slow network. It feels worse than before.

**Maya:** That's the classic pain once you have many services. Every client knows every address, and every service re-implements the same edge concerns: authentication, tracing, CORS, rate limiting. The usual fix is one reverse proxy in front of everything. That's an API gateway.

**Arjun:** Isn't that just a load balancer?

**Maya:** A load balancer spreads traffic for one service. A gateway is the only public entry point for all of them. It matches each request to a backend by path, checks who the caller is once, stamps a correlation ID, and forwards it.

## The pipeline inside the gateway
<!-- show: diagram 1 -->
**Maya:** Here's the request flow. The client sends GET slash api slash home. Inside the gateway box, three steps run in order: assign a request ID, authenticate, then route by prefix.

**Arjun:** And the arrows on the right?

**Maya:** Anything under slash api slash users goes to the users service, slash api slash orders goes to the orders service. The third arrow is aggregation. For the home screen, the gateway calls both services in parallel over the fast internal network and returns one combined response. The client pays for one round trip instead of two.

**Arjun:** What if one of those two calls fails?

**Maya:** In this implementation the whole response becomes a five hundred two that lists the failed parts. If you want partial results instead, that's the scatter gather pattern.

## Auth offloading, step by step
<!-- show: diagram 2 -->
**Maya:** This sequence is the interesting part. The client sends a bearer token over TLS, and notice it also sends a spoofed header, X User ID colon admin.

**Arjun:** Cheeky. What does the gateway do?

**Maya:** First it verifies the token locally, with no network call. Is the algorithm exactly H S two fifty six? Does the HMAC match? Is the expiry in the future? If anything fails, the client gets a four hundred one with a WWW Authenticate header saying invalid token, before any backend sees the request.

**Arjun:** And if it's valid?

**Maya:** The gateway deletes the Authorization header and any client supplied X User ID and X Scopes, then sets them fresh from the verified claims. So the backend receives X User ID alice, not admin. Backends read identity from trusted headers and never touch raw credentials.

## Why the header stripping matters
<!-- show: points -->
- Delete client copies of identity headers on every route, public too
- Reject alg none, None and HS512 before checking the signature
- Every failure returns the same 401, revealing nothing
- Trusted headers are safe only if backends accept gateway traffic only
**Arjun:** Why strip on public routes too? No auth happens there.

**Maya:** Because otherwise a client could send X User ID admin to a public route and a backend might believe it. The gateway removes those headers everywhere. And the trust only holds if backends accept traffic only from the gateway. If someone can reach a backend directly, those headers mean nothing.

**Arjun:** What about the famous alg none trick?

**Maya:** The verifier checks the header's algorithm is exactly H S two fifty six before touching the signature, so none, capital None and H S five twelve are all rejected. The HMAC comparison is constant time. And whatever check fails, the client always gets the same four hundred one, so it learns nothing about which one.

## TLS and the token cache
<!-- show: points -->
- Terminate TLS at the edge so the gateway can read paths and headers
- Protect the gateway to backend hop: private network or mTLS
- Cache verified tokens by hash, never past the token's expiry
- Signed tokens cannot be revoked before they expire
**Arjun:** Where does HTTPS end?

**Maya:** Usually at the gateway. Clients speak HTTPS to the edge, the gateway decrypts once and does routing and header rewriting on plain HTTP. That's the only way a layer seven gateway can read paths at all. The hop to the backend then needs its own protection: a private network, or mutual TLS, common in zero trust setups.

**Arjun:** And the cache you mentioned?

**Maya:** Verified tokens can be cached by their hash, so a repeat token skips decoding and the HMAC. An entry never outlives the token's own expiry. Honestly, an HMAC takes microseconds, so the cache pays off more with RSA verification or remote introspection. And remember, stateless tokens can't be revoked early, so keep lifetimes short or add a revocation list.

## What the Go demo does
<!-- show: points -->
- New compiles routes so the longest prefix wins
- Routes match on segment boundaries: users, not usersfoo
- Token Verifier checks a minimal JWT; Sign HS256 issues one
- 200 requests: 0 auth service calls, 1 HMAC check, 199 cache hits
**Arjun:** What's in the repo's code?

**Maya:** New takes a Config, sorts routes so the longest prefix wins, and builds one reverse proxy per route. Serve HTTP keeps an incoming request ID only if it's short and safe, otherwise makes a random one. Routes match on segment boundaries, so slash users matches slash users slash forty two but not slash users foo.

**Arjun:** And the auth part?

**Maya:** Set the Verifier field to a Token Verifier, and the gateway checks a minimal JWT with subject, expiry and scopes. Sign HS256 issues one for the demo. The example sends two hundred requests with the same token. With every backend calling an auth service, that's two hundred calls. Verified at the edge, it's zero calls, one HMAC check and one hundred ninety nine cache hits. And the backend always saw alice.

## Trade-offs and when not to use it
<!-- show: points -->
- An extra network hop on every request
- Must be replicated, or it is a single point of failure
- Business logic creeps in until it becomes a monolith
- One service only? A load balancer is enough
**Arjun:** So what's the catch?

**Maya:** An extra hop on every request. It can become a bottleneck or a single point of failure unless you replicate it. And business logic tends to creep in until the gateway is a monolith of its own. Also, it now holds key material.

**Arjun:** When would you skip it?

**Maya:** For a single service, a load balancer is enough. And when web, mobile and partners need very different response shapes, don't grow one gateway. Split into a backend for frontend per client instead.

## What to remember
<!-- show: points -->
- One public entry point: route, authenticate once, trace
- Verify tokens at the edge and forward trusted claims
- Strip client-supplied identity headers everywhere
- Keep it thin and make it the only way in
**Arjun:** So: one front door, verify the token once, replace anything the client forged with real identity, and keep business logic out.

**Maya:** That's it. And make sure it really is the only door, otherwise the trusted headers are just suggestions.
