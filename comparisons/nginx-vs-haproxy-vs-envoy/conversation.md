# NGINX vs HAProxy vs Envoy

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between NGINX, HAProxy and Envoy. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, we are moving our services to Kubernetes, and I need to pick a proxy for the ingress tier. NGINX, HAProxy, Envoy. Benchmarks online contradict each other. Which one is fastest?

**Maya:** Speed is rarely the deciding factor. All three proxy TCP and HTTP, terminate TLS, balance across backends and survive config changes without dropping connections. The real difference is the configuration model: how the proxy learns about routes and backends, and how often that changes.

## NGINX: a file and a reload
<!-- show: diagram 1 -->
**Maya:** NGINX is driven by a config file. A master process reads it and forks workers, each running an event loop. When you send a HUP signal, the master validates the new file, opens sockets, and starts new workers with the new config. The old workers stop accepting and finish their open requests.

**Arjun:** So upstream servers live in that file too?

**Maya:** Yes. Open-source NGINX can now re-resolve upstream hostnames at runtime, but adding or removing servers through an API is an NGINX Plus feature. If you also serve static files or cached content, NGINX gives you a web server and a proxy in one familiar tool.

**Arjun:** So on Kubernetes, where pods come and go every minute?

**Maya:** That is where a static file strains. The usual workaround is a controller that rewrites the file and reloads, or DNS re-resolution. It works, but you are reloading a lot.

## HAProxy: a file plus a runtime API
<!-- show: diagram 2 -->
**Maya:** HAProxy is a dedicated load balancer. Traffic enters a frontend bound to port four four three. ACL rules pick a backend: paths starting with api go to the api backend, everything else to web. The backend balances across server lines that HAProxy health-checks actively.

**Arjun:** And the dotted line from the Runtime API socket?

**Maya:** That changes running state without a reload: set a weight, drain a server, put it into maintenance. The catch is that those changes live only in memory. They are lost on the next reload unless you write them back to the file. Structural changes still go through the file and a seamless reload that hands over the listening sockets.

## Envoy: config from a control plane
<!-- show: diagram 3 -->
**Maya:** Envoy inverts the model. A control plane, like Istio or Envoy Gateway, pushes configuration over discovery APIs. Listeners, routes, clusters, endpoints and secrets each have their own API. Traffic hits a listener, runs through a filter chain for TLS, authorisation and rate limits, then the HTTP connection manager, the router, and a cluster with health and outlier state.

**Arjun:** So when a new pod starts, nobody edits a file?

**Maya:** Right. The control plane watches Kubernetes and sends an endpoint update to every proxy, with no restart. The cost is that you operate or adopt that control plane, and debugging means asking what config this proxy received, rather than reading a file.

## L4 versus L7
<!-- show: points -->
- L4 picks a backend per connection and forwards bytes
- L7 parses HTTP: routes by path, retries, balances per request
- gRPC on an L4 balancer pins each client to one backend
- All three do both layers; choose per hop
**Arjun:** Our gRPC service has one overloaded pod while the others idle. Is that the proxy?

**Maya:** Very likely an L4 hop. gRPC multiplexes all calls over long-lived HTTP 2 connections, and an L4 balancer picks a backend once per connection. A few busy clients pin their load. Balance per request with an L7 proxy, use client-side balancing, or cap connection age so clients reconnect.

**Arjun:** And reloads? Long-lived streams must hate them.

**Maya:** They do. Old processes keep running until those connections close, so frequent reloads can stack up processes and memory. Cap the drain time.

## Where each one sits
<!-- show: diagram 4 -->
**Maya:** This chart puts config model left to right, from file-driven to API-driven, and L7 depth bottom to top. NGINX and HAProxy share the file-driven top left, with HAProxy nudged right by its Runtime API. Envoy owns the top right.

**Arjun:** And the cloud load balancers?

**Maya:** They are API-driven by nature, configured through the provider, and they split by layer. An Application Load Balancer routes HTTP requests. A Network Load Balancer routes TCP and UDP flows, hashing each connection to one target for its lifetime.

## Observability and the mesh
<!-- show: points -->
- Envoy: detailed per-cluster stats and tracing
- HAProxy: stats page and a built-in Prometheus exporter
- Open-source NGINX: only instance-wide counters
- Istio ambient mode replaces sidecars with per-node proxies
**Arjun:** What about metrics? I need to see which upstream is failing.

**Maya:** Envoy emits stats for every listener, cluster and route, and supports distributed tracing, which is a big reason meshes use it. HAProxy has a long-standing stats page and a Prometheus exporter. Open-source NGINX's stub status reports only instance-wide counters, so per-upstream detail comes from logs or exporters.

**Arjun:** And if we adopt a mesh later?

**Maya:** Envoy is the default data plane. Istio's ambient mode uses a per-node L4 proxy written in Rust for mutual TLS, and adds Envoy waypoints only where L7 features are needed, because a sidecar per pod costs memory and upgrade effort.

## How to decide
<!-- show: diagram 5 -->
**Arjun:** So for our ingress?

**Maya:** First: do you want a managed edge with no fleet to run? Then a cloud L7 balancer for HTTP, or L4 for TCP and UDP. If not, do endpoints change constantly, or is a mesh planned? On Kubernetes, yes: Envoy with a control plane.

**Arjun:** What if it was a fleet of VMs that change through deploys?

**Maya:** Then, are you also serving static files or caching? NGINX. Need runtime server control and deep load balancing stats? HAProxy. Neither? Whichever the team knows. One note for Kubernetes: the community ingress nginx controller was retired in March twenty twenty-six. That is a controller change, not a verdict on NGINX itself.

## What to remember
<!-- show: points -->
- The real difference is the config model, not raw capability
- NGINX: web server plus proxy, file and reload
- HAProxy: dedicated balancer, runtime control, rich health checks
- Envoy: API-driven, built for meshes and constant change
**Arjun:** If we put a cloud balancer at the edge, can we skip our own proxy entirely?

**Maya:** Sometimes. It covers routing and TLS at the edge. But per-service retries, rate limits, auth filters and mesh policy still need something closer to the services. A common stack is a cloud L4 balancer, then NGINX or HAProxy for ingress, then Envoy inside the mesh.

**Arjun:** So pick by how often config changes, and which layer each hop needs.

**Maya:** Exactly. The patterns on the main page, like load balancing, outlier detection and graceful shutdown, show each piece in Go.
