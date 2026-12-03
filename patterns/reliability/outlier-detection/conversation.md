# Outlier Detection (Passive Ejection)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the outlier detection pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The slow host nobody sees
<!-- show: title -->
**Arjun:** Maya, our checkout API has five hosts. The median latency is a perfect twenty milliseconds, but the ninety-ninth percentile jumped to about eight hundred. Every dashboard says all five hosts are healthy. What am I missing?

**Maya:** Probably one host that is slow but not dead. With round robin over five hosts, one host at eight hundred milliseconds makes every fifth request slow. That is twenty per cent of traffic, so your ninetieth and ninety-ninth percentiles jump while the median looks fine.

**Arjun:** But the health check would catch a bad host, surely.

**Maya:** The health check asks "can you answer?", not "are you as fast as your peers?". A host thrashing in garbage collection, a noisy neighbour, a disk retrying reads: the process is up, so the health endpoint returns two hundred and the host stays in rotation.

## Why the usual tools miss it
<!-- show: points -->
- Health checks test liveness, not speed compared with peers
- A cheap probe endpoint often skips the slow path entirely
- A circuit breaker would drop all five hosts, not just the bad one
- Outlier detection judges each host by the real traffic it serves
**Arjun:** Fine, but we already have a circuit breaker on that dependency. Won't that trip?

**Maya:** And if it did, that would be worse. The service is fine, one host isn't. A breaker works per dependency, so tripping it throws away the four healthy hosts along with the bad one. You want something that works per host, inside the client's load balancer.

**Arjun:** So the client watches each host itself?

**Maya:** Exactly. That's passive ejection. No extra probes. The client already sends real requests, so it learns from their latency and errors, and temporarily ejects hosts that are much worse than the rest.

## Watching real traffic
<!-- show: diagram 2 -->
**Maya:** Here's the loop. The client calls Pick, which does round robin over the hosts still in rotation. Each response goes back through Report with its latency and any error. Report updates that host's numbers and asks one question: is this host an outlier?

**Arjun:** And what counts as an outlier? Slower than some fixed number?

**Maya:** No, slower compared with its peers. Each host keeps an exponentially weighted moving average of successful latencies. If api three's average is more than k times the median of the pool, it's an outlier. Separately, if it fails N requests in a row, it's an outlier too. Then, if we're under the cap, it's ejected for a base time multiplied by its ejection count.

**Arjun:** Why only successful latencies?

**Maya:** Because a host that fails fast would otherwise look fast. Failures go to the consecutive error counter instead, and any success resets it.

## The life of one host
<!-- show: diagram 1 -->
**Maya:** This state diagram shows one host. It starts in rotation, and every report updates its average or its error streak. It moves to ejected when its average is over k times the median, or it hits N errors in a row, and only if the cap allows it.

**Arjun:** And if the cap doesn't allow it?

**Maya:** It stays in and the pool emits one event called ejection capped. When the ejection time runs out, it goes back to rotation with zero samples and no streak. It has to prove itself again on live traffic.

**Arjun:** What stops a flapping host bouncing in and out every few seconds?

**Maya:** The growing ejection time. The first ejection is the base, the second is twice that, up to a maximum. And healthy time decays the multiplier, so an ejection last week doesn't make today's longer.

## The cap protects capacity
<!-- show: points -->
- At most max ejection per cent of hosts may be out at once
- At least one host can always be ejected, like Envoy
- A pool-wide slowdown raises the median, so nobody is an outlier
- Pool-wide failure is a job for timeouts and circuit breakers
**Arjun:** Why cap it at all? If three hosts are bad, eject three.

**Maya:** Because if the whole pool is failing, the problem isn't one host. Ejecting everything turns a slowdown into a total outage. The demo shows this. Every host stalls past the client timeout for five seconds. With a forty per cent cap, two hosts are ejected, the other three stay in, and traffic recovers the moment the stall ends.

**Arjun:** And with no cap?

**Maya:** All five get ejected for ten seconds, so the client keeps failing for five seconds after the backends have already recovered. Five hundred and twenty out of fifteen hundred requests fail for no reason.

## What the Go demo does
<!-- show: points -->
- New builds a Pool; Pick chooses a host, Report feeds back the result
- Min requests and min hosts stop ejection on too little data
- Min latency adds a floor so three milliseconds isn't called slow
- Re-admission is lazy: checked on each call, no background goroutine
**Arjun:** Walk me through the code in the repo.

**Maya:** New takes the host names and options and returns a Pool. Pick returns the next in-rotation host, Report feeds back latency and error. One mutex guards everything. Latency ejection needs enough samples from the host and enough hosts to form a median, and min latency stops a three millisecond host being ejected from a one millisecond pool.

**Arjun:** And the example program?

**Maya:** A hundred requests a second to five hosts for eighty simulated seconds, with api three at eight hundred milliseconds for the first twenty-five. Without detection, four hundred and eighty slow requests. With detection, api three is ejected about a fifth of a second in, after five slow requests. It comes back still slow, gets ejected for twenty seconds, and then returns healthy.

## Trade-offs and when not to use it
<!-- show: points -->
- A host serves about min requests bad responses before each ejection
- With few requests per client, detection is slow and noisy
- Ejecting moves load onto the remaining hosts
- Hosts must be interchangeable: you can't route around a shard primary
**Arjun:** Five slow requests still put the first second's ninety-ninth percentile at eight hundred. That's the cost?

**Maya:** That's the cost of detection, and it repeats after every re-admission. Also, each client decides alone, so a client sending a trickle of requests learns slowly. And a host slow only for some request types gets ejected for all of them.

**Arjun:** When should I skip it?

**Maya:** When hosts aren't interchangeable, like a sharded database primary, or when clients send too few requests to have an opinion. And never as a replacement for active health checks. An ejected host gets no traffic, so passive detection can't tell when a dead host comes back. That's why it re-admits on a timer.

## What to remember
<!-- show: points -->
- Slow but alive hosts pass health checks and wreck tail latency
- Compare each host's moving average with the pool median
- Grow the ejection time, and cap how many hosts can be out
- Use it alongside health checks, timeouts and circuit breakers
**Arjun:** So: judge hosts against their peers using real traffic, kick out the outliers for longer each time, and never kick out too many.

**Maya:** That's it. Health checks are the active half, asking "are you up?". Outlier detection is the passive half, asking "are you as good as your peers?". Envoy, Istio and Finagle all ship a version of it, and a timeout in front turns a hung host into errors the detector can count.
