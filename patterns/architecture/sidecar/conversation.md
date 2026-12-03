# Sidecar

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the sidecar pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Same plumbing, five languages
<!-- show: title -->
**Arjun:** Maya, the platform team wants every service to add request IDs, retries and metrics. We have Go, Java, Python, and an old vendor binary nobody can recompile. Do I really write the same retry logic four times?

**Maya:** That's exactly the pain the sidecar pattern removes. If you build the plumbing into each app, you re-implement it in every language and framework, keep the copies in sync, and redeploy every service just to change a retry policy. And the vendor binary can't be changed at all.

**Arjun:** So what's the alternative?

**Maya:** Put a helper process next to each app instance and route all its traffic through it.

## The helper beside the app
<!-- show: diagram 1 -->
**Maya:** Here's the layout. The caller talks to port eighty eighty, which is the sidecar proxy. The sidecar lives inside the same pod or host as the app, sharing its lifecycle and network namespace. It adds request IDs, retries and metrics, then forwards to the unmodified app on localhost port nine thousand.

**Arjun:** And the app has no idea?

**Maya:** None. It talks plain HTTP to localhost. Notice the dotted line to the metrics scraper. The sidecar serves its own metrics path, so a scraper can collect uniform telemetry from every service, whatever language it's written in.

**Arjun:** Who owns the sidecar?

**Maya:** The platform team, on its own schedule. A new retry policy means upgrading sidecars, not redeploying apps. That clean split between platform and app ownership is a big part of the appeal.

## What the Go demo does
<!-- show: points -->
- A reverse proxy stands in for the sidecar process
- The app is a plain test server that never sees the sidecar
- ServeHTTP answers the metrics path and injects a request ID
- Snapshot returns a deep copy so callers can't race the map
**Arjun:** How does the repo simulate this in one Go program?

**Maya:** It's an in-process simulation. A reverse proxy from the standard library plays the sidecar process, and the app is a plain test server that has no idea the sidecar exists. The constructor, New, takes the target address and a config, and wraps the real transport in a retry transport.

**Arjun:** What happens on each request?

**Maya:** ServeHTTP answers the metrics path itself, so that request never reaches the app. Otherwise it injects an X request ID header if the caller didn't send one, times the request using an injected clock, and records the status code with a small wrapper. The example puts it in front of a flaky app, and the app gains IDs, retries and metrics without changing a line.

**Arjun:** What does flaky mean in the demo?

**Maya:** Every third call to the app fails with a five oh three. The client sends GETs to paths a, b, c and d, then a POST to e. The GET to c hits a failure, the sidecar retries it with a short fixed backoff, and the client just sees a two hundred. The POST to e hits the next failure, and the sidecar passes the five oh three straight back, without retrying. Then the client reads the metrics path, which the sidecar answers itself.

## Retrying safely
<!-- show: points -->
- Retry on transport errors and 502, 503, 504
- Only idempotent requests without a body
- A POST may already have taken effect
- Backoff stops when the request context is cancelled
**Arjun:** Does the sidecar retry everything that fails?

**Maya:** No, and this is the most important design choice in the code. It retries on transport errors and on status codes five oh two, five oh three and five oh four, but only for idempotent requests without a body.

**Arjun:** Why exclude POST?

**Maya:** Two reasons. A POST might have taken effect before the error, so retrying could charge a card twice. And a request body is a stream that the first attempt already consumed, so there's nothing left to resend.

**Arjun:** What if the client hangs up mid-retry?

**Maya:** The default backoff is a timer that stops when the request context is cancelled. So a client giving up doesn't leave the sidecar retrying into the void. There's a test that checks exactly that.

## Retries multiply
<!-- show: points -->
- Three layers with three attempts each: 1 request becomes 27
- Budget retries in one place
- Retries in the sidecar can hide problems from the app
**Arjun:** Our client library already retries. Is that a problem?

**Maya:** It can be a big one. Retries at every layer multiply. Three layers with three attempts each can turn one request into twenty seven at the bottom. During an outage, that's exactly when you don't want twenty seven times the load.

**Arjun:** So pick one layer.

**Maya:** Yes, budget retries in one place. And remember the app can't see what the sidecar did. If the sidecar quietly retries, a backend that fails half the time looks healthy from the app's point of view. Retries can hide problems as easily as they fix them.

## The costs
<!-- show: points -->
- An extra hop and process per instance: latency, CPU, memory
- Startup and shutdown ordering between app and sidecar matter
- Debugging spans two processes
- Config can drift between sidecars
**Arjun:** What else am I paying for?

**Maya:** An extra hop and an extra process on every instance, so some latency, CPU and memory everywhere. More moving parts too. Startup and shutdown ordering matter: if the app starts before its sidecar is ready, its first calls fail, and if the sidecar shuts down first, in-flight requests are cut off.

**Arjun:** And when something breaks?

**Maya:** Debugging spans two processes, and config can drift between sidecars. Uniformity is only real if you keep them in step.

## When not to use it
<!-- show: points -->
- Good: polyglot fleets, service meshes, legacy apps you must wrap
- Bad: small single-language systems, where a library is simpler
- Bad: latency-critical paths where a local hop matters
- Bad: concerns that need app knowledge, like idempotency keys
**Arjun:** Should every system use sidecars then?

**Maya:** No. Use them for polyglot fleets, service meshes, legacy apps you must wrap, or when a platform team needs to roll out networking or security policy independently of app releases. For a small single-language system, a shared library is simpler and cheaper.

**Arjun:** What about business logic like retrying a payment?

**Maya:** That needs app knowledge: business-level retries and idempotency keys belong in the app. And on latency-critical paths, the extra local hop may matter. Istio injecting Envoy into every pod, Linkerd's proxy, Dapr, and Fluent Bit log shippers are the well-known sidecars.

## What to remember
<!-- show: points -->
- A helper process beside each app handles shared plumbing
- The app stays unmodified and talks to localhost
- Retry only idempotent, bodiless requests, and only in one layer
- Worth it for polyglot fleets, overkill for one small service
**Arjun:** Let me summarise. Put a proxy next to every app, route all traffic through it, and let the platform team own the plumbing.

**Maya:** Yes. The app stays unmodified, and policy changes don't need app deploys. In exchange you pay for an extra hop and process everywhere.

**Arjun:** And be careful what it retries.

**Maya:** Exactly. Only safe requests, and only in one layer. Otherwise your helpful sidecar becomes a load multiplier.
