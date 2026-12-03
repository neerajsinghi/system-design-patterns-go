# Service Discovery

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the service discovery pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Where did payments go?
<!-- show: title -->
**Arjun:** Maya, we moved payments onto autoscaling containers, and now the checkout service has a config file full of IP addresses that's wrong every few minutes. Yesterday an instance crashed and checkout kept calling it for ages.

**Maya:** That's the classic problem. Instances start, crash, autoscale and move between hosts, so addresses keep changing. Hand-edited config goes stale within minutes. And a crashed instance never announces that it's gone. You need service discovery.

**Arjun:** Meaning a registry of who's alive?

**Maya:** A registry with leases. That second word is what makes it work.

## Leases and heartbeats
<!-- show: diagram 1 -->
**Maya:** Follow the diagram. Instance pay one registers with the registry, giving its address and a lease, here a T T L of ten seconds. Then every few seconds it sends a heartbeat, which pushes the lease forward.

**Arjun:** And the client?

**Maya:** The client asks the registry to look up payments and gets back pay one and pay two. It caches that answer for two seconds and picks instances round robin, then calls pay one directly. No central load balancer sits in the request path.

**Arjun:** What happens when pay one crashes?

**Maya:** Look at the bottom. Pay one stops heartbeating, the lease expires, and pay one is hidden from lookups. It doesn't matter whether it crashed, hung, or got partitioned. Silence is enough. A graceful shutdown can deregister explicitly and skip the wait.

## What the Go demo does
<!-- show: points -->
- Register stores an expiry; Heartbeat pushes it forward
- An expired lease cannot be revived: re-register instead
- Lookup filters by expiry; Sweep only reclaims memory
- Resolver caches lookups, round-robins, never caches empty results
**Arjun:** How does the repo model this?

**Maya:** Register on the Registry stores an Instance with an expiry of now plus the T T L. Heartbeat pushes the expiry forward. Once a lease has expired, Heartbeat returns an unknown instance error, and the instance must register again. That stops a process that restarted with a new address from silently reviving a stale entry.

**Arjun:** Who removes expired entries?

**Maya:** Nobody needs to, for correctness. Lookup filters by expiry, so an expired instance is invisible immediately. Sweep only reclaims memory. On the client side, the Resolver caches lookup results, rotates round robin, and deliberately doesn't cache empty results, so a service that's just starting becomes reachable quickly. The clock is injected, so tests step through expiry deterministically.

## The stale endpoint problem
<!-- show: diagram 2 -->
**Arjun:** But if the client caches answers, it can still call a dead instance, right?

**Maya:** Exactly, and this second diagram shows it. A caching resolver with a thirty second T T L looks up api at time zero and gets a, b and c. At twelve point four seconds, c crashes. The client keeps calling c from its cache and gets connection refused.

**Arjun:** And with no feedback?

**Maya:** It keeps picking c until thirty seconds, so every third call fails. The other branch uses an option called with failure eviction. On the first failure, the client calls report failure, quarantines c's address, and forces a fresh lookup. The registry returns a and b, and c is filtered out even if it's still listed.

**Arjun:** Why quarantine if the lookup is fresh anyway?

**Maya:** Because the source can lag. A crashed instance stays in the registry until its lease lapses. Without quarantine, the forced lookup would hand c straight back.

## The numbers from the demo
<!-- show: points -->
- 600 calls over 60 simulated seconds, c disappears at 12.4 seconds
- TTL 30 seconds: 59 errors; ignoring TTL: 159 errors
- Crash with no cache still costs 32 errors from lease lag
- TTL 5 or 30 seconds plus evict on failure: 1 error
**Arjun:** How bad is it in practice?

**Maya:** The example runs six hundred calls over sixty simulated seconds, round robin over three instances. With a thirty second cache, a scale-in costs fifty nine failed calls. A client that ignores T T L entirely, like old JVMs with a security manager, costs one hundred and fifty nine.

**Arjun:** And with no cache at all, zero?

**Maya:** For a clean scale-in, yes. But a crash costs thirty two errors even with no cache, because the registry only learns when the ten second lease lapses. The lags add up. Add evict on failure to a five or thirty second cache, and both scale-in and crash drop to a single failed call.

**Arjun:** So the error count basically tracks how stale the cache is allowed to get.

**Maya:** Exactly. The errors cover the rest of the current cache period after c disappears. And the lags stack: the five second cache that refreshed at twenty seconds still received c, because its lease hadn't lapsed yet, and kept it until twenty five.

## Pitfalls
<!-- show: points -->
- Report connection failures, never HTTP 500s
- Short TTLs mean more heartbeat traffic and false expiry on GC pauses
- Leases prove a process is running, not that it is healthy
- If everything is quarantined, panic mode returns the full list
**Arjun:** Should I report every error as a failure?

**Maya:** No. Only connection-level failures. An HTTP five hundred is an application error, and it doesn't mean the address is gone. Also, a real client may need a connect timeout before it can even detect failure.

**Arjun:** What if every endpoint ends up quarantined?

**Maya:** Then the resolver returns the full list, which the code calls panic mode. Trying a maybe-dead endpoint beats failing every call. And remember: leases detect that a process stopped, not that it's healthy. Pair them with real health checks. Short T T Ls detect failures faster, but they mean more heartbeat traffic, and a garbage collection pause can cause a false expiry.

## When not to build one
<!-- show: points -->
- Use it for ephemeral instances when you control the clients
- Kubernetes Services or cloud load balancers already do this
- A handful of static hosts: config or DNS is enough
- The registry must be highly available: a consensus problem
**Arjun:** So should we build our own registry?

**Maya:** Probably not. If your platform already provides discovery, like Kubernetes Services and DNS, or cloud load balancers, use that. For a handful of static hosts, config or DNS is fine. The registry itself must be highly available, which is a consensus problem. That's why people use Consul, et see dee, ZooKeeper, or Eureka.

**Arjun:** And every client language needs a discovery library.

**Maya:** Right, that's the cost of client-side discovery. The upside is no extra load balancer hop, and clients keep working from cache if the registry has an outage.

## What to remember
<!-- show: points -->
- Instances register with a lease and renew it by heartbeat
- Silence expires the lease, so crashes clean themselves up
- Client caches go stale for up to one TTL
- Evict and quarantine on connection failure to fix it in one call
**Arjun:** Let me summarise. Register with a lease, heartbeat to keep it, and silence makes you disappear.

**Maya:** Yes. Then on the client: cache briefly, and treat a connection failure as a signal. Evict that endpoint, quarantine it, and look up again.

**Arjun:** One failed call instead of fifty nine.

**Maya:** Exactly. G R P C and Envoy do the same thing: they re-resolve on connection failure, and Envoy's outlier detection ejects failing hosts.
