# REST vs gRPC vs GraphQL

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between REST, gRPC and GraphQL. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, we are redesigning our APIs. The mobile team wants GraphQL, the platform team wants gRPC everywhere because it is faster, and our partners already use our REST API. Can't we just pick one?

**Maya:** You might not want to. None of the three is faster in general. Each moves work to a different place. REST uses HTTP as designed, gRPC is a contract-first RPC framework for services you own, and GraphQL puts one typed schema in front of many backends and lets each client choose its fields. A common split is gRPC between services, and REST or GraphQL at the edge.

## REST rides on HTTP caching
<!-- show: diagram 1 -->
**Maya:** Watch this sequence. A client asks the CDN for products slash forty-two. It misses, so the CDN asks the API server, which returns a two hundred with an ETag of v seven and cache control max age sixty. The CDN stores it under the URL.

**Arjun:** And a minute later?

**Maya:** The cached copy is stale, so the CDN revalidates: a GET with If-None-Match v seven. The server says three hundred and four, not modified, with no body. The client gets its answer from cache. That works because GET is defined as safe, and the URL is the cache key. Every proxy and browser on the path understands that vocabulary, without touching your code.

## gRPC rides on HTTP/2 streams
<!-- show: diagram 2 -->
**Maya:** gRPC looks different. Both sides generate stubs from the same proto file, so a call looks like a local function. Here, one HTTP 2 connection carries many streams. The client sends headers for the Get Product method with a grpc timeout of two hundred milliseconds, then the protobuf request.

**Arjun:** Why is the status at the end, in trailers?

**Maya:** The result code arrives after the body. That detail is why browsers cannot speak native gRPC: browser fetch APIs do not expose trailers and HTTP 2 framing. The last call shows server streaming: Watch Prices sends data, data, data on one stream. And because the deadline travels as a header, every hop knows how much time is left.

## GraphQL resolves a tree
<!-- show: diagram 3 -->
**Maya:** GraphQL has one endpoint. A client posts a query for a user, their orders and the items. The server parses and validates it against the schema, then runs a cost and depth check, then walks the fields, calling a resolver for each.

**Arjun:** And DataLoader is in the middle why?

**Maya:** Because resolvers fetch independently. A query for fifty orders, where each resolver fetches its own customer, runs one query for the list plus fifty for customers. That is the N plus one problem. DataLoader collects keys during one tick and issues one batched lookup to the users service and the orders database. The response comes back as JSON shaped exactly like the query.

## Cost, caching and browsers
<!-- show: points -->
- GraphQL clients choose the cost; cap depth, breadth and aliases
- Trusted documents allow only operations registered at build time
- gRPC-Web and Connect reach browsers: unary and server streaming only
- An L4 balancer pins all of a gRPC client's calls to one backend
**Arjun:** If clients choose the query, can't one client melt our servers?

**Maya:** Yes. A shallow query with a hundred aliases, or a deep friends of friends query, can cost far more than its size suggests. Cap depth, breadth and aliases, weight fields and reject queries over a budget, and charge cost against a per-client rate limit. For your own apps, allow only trusted documents.

**Arjun:** And for gRPC from the web app?

**Maya:** Use Connect on the server, or a gRPC-Web proxy like Envoy. Both support unary and server streaming only. One more gRPC trap: it keeps one long-lived connection, so behind a plain TCP balancer every call from a client lands on one server. Balance per request with an L7 proxy.

## Where each one sits
<!-- show: diagram 4 -->
**Maya:** This chart puts contract strictness left to right and HTTP cacheability bottom to top. REST sits alone at the top: loose contract, very cacheable.

**Arjun:** And gRPC is bottom right, strict but opaque to caches.

**Maya:** Right. Both gRPC and GraphQL buy a strict schema, but intermediaries see most of their traffic as opaque POSTs. GraphQL sits a little higher, because queries sent by GET or as persisted query hashes can be cached at a CDN. JSON RPC and SOAP tunnel everything through POST, so they cannot.

## Evolving without breaking clients
<!-- show: points -->
- REST: additive changes, new URL prefix for breaking ones
- gRPC: add fields, reserve removed numbers, never reuse them
- GraphQL: no versions; deprecate fields and watch usage
- OpenAPI helps REST only if kept in step with the code
**Arjun:** How do we change things later without breaking the partners or the app?

**Maya:** Each style has its own rules. REST is additive within a version, and breaking changes get a new URL prefix or media type, which means running both for a while. In gRPC, adding fields is wire safe, but removed field numbers must be reserved and never reused. GraphQL avoids versions: clients only get fields they ask for, so you deprecate old ones and remove them once usage drops.

## How to decide
<!-- show: diagram 5 -->
**Arjun:** Let's walk our three cases through the chart.

**Maya:** First: third parties or the public? Your partners, so REST. Next, browser or mobile UI? For services, ask if you need streaming or strict typed contracts. If yes, gRPC. If not, REST or gRPC, whatever the team knows.

**Arjun:** And the mobile app?

**Maya:** Many screens needing different shapes of data? Then GraphQL, ideally with trusted documents. If not, do you want gRPC contracts in the browser too? Then Connect or gRPC-Web. Otherwise, plain REST. So all three may be right, each in its place.

## What to remember
<!-- show: points -->
- REST: public APIs and HTTP caching for free
- gRPC: typed internal calls, deadlines and streaming
- GraphQL: client-shaped data, but limit cost and batch resolvers
- No style is faster in general; measure your own workload
**Arjun:** The platform team will still say gRPC is always faster.

**Maya:** Protobuf is compact and HTTP 2 multiplexes, but for many calls the time goes to the network and the handler. REST over HTTP 2 multiplexes too. Measure before switching for speed. And every style needs idempotency keys for retried POSTs and RPCs.

**Arjun:** REST for partners, gRPC inside, GraphQL for the app screens.

**Maya:** That is a common shape. The patterns on the main page, like conditional requests, backend for frontend and deadline propagation, show each piece in Go.
