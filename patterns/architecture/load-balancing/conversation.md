# Load Balancing

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the load balancing pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## One slow replica ruins the tail
<!-- show: title -->
**Arjun:** Maya, we run four replicas behind round robin. One of them has a noisy neighbour and got slow, and our tail latency went through the roof. But the other three replicas were nearly idle. How does that happen?

**Maya:** Round robin ignores load. It sends the sick replica its full quarter of traffic, and requests pile up there. The same happens when replicas have different capacity, after a GC pause, a bad disk, or when request costs vary. You need a selection policy that uses some load information.

**Arjun:** So always pick the least busy one?

**Maya:** That's one option. There's a whole family, trading simplicity against how much load information they use. Let's walk through them.

## The strategies at a glance
<!-- show: diagram 1 -->
**Maya:** The diagram shows the core idea. A request goes into Pick. Round robin takes the next backend in order. Least connections takes the one with the fewest requests in flight. Power of two choices samples two random backends and takes the less loaded of the two.

**Arjun:** And the arrows coming back?

**Maya:** That's done. When a request finishes, the caller reports back so the in flight counter goes down. Load aware strategies only work if that feedback loop is accurate. In this code, done is idempotent, so calling it twice can't corrupt the count.

**Arjun:** Why sample two at random instead of checking all of them?

**Maya:** Checking all of them is O of n and needs a lock. Power of two choices is constant time and needs no global view. It's slightly less exact, but the randomness avoids herding, which matters a lot when you have many balancers.

## Herding and the numbers
<!-- show: points -->
- Slow backend: round robin still gives it 25 per cent of traffic
- Least connections and P2C cut that to about 5 per cent
- 20,000 connections: random leaves a gap of 89, two choices about 4
- Many balancers with stale data all herd onto the same node
**Arjun:** What's herding?

**Maya:** In a fleet of balancers, each one only sees its own connections. When data is stale, they can all pick the same least loaded node at once and overwhelm it. Random sampling breaks that symmetry.

**Arjun:** How much difference does it make?

**Maya:** The tests measure it. With one backend twenty times slower, round robin still gives it twenty five per cent of traffic. Least connections and power of two choices cut its share to about five per cent, with at most one in flight. And with twenty thousand long lived connections over twenty backends, one random choice leaves a gap of about eighty nine between busiest and quietest. Two choices leave about four.

## Least response time
<!-- show: points -->
- Score: smoothed latency times in-flight plus one
- Sends sequential traffic to the fast backend, not alternating
- Unmeasured backends start at the mean, so they get a fair share
- No decay: a once-slow backend may never be retried
**Arjun:** In flight counts don't help if every replica has zero in flight. Then least connections just alternates.

**Maya:** Right, which is why there's least response time. It scores each backend as its smoothed latency, an exponentially weighted moving average, times in flight plus one. With sequential traffic, it sends all one hundred requests to the one millisecond backend instead of the fifty millisecond one.

**Arjun:** What about a brand new backend with no measurements?

**Maya:** It's scored at the mean of the measured ones, so it gets a fair share rather than everything or nothing. In the test, it gets exactly ten of thirty. The weakness: the estimate never decays here. A backend that was slow once may get one of two thousand requests, so it can't show it recovered. Production versions decay the estimate or probe periodically.

## Sticky sessions and IP hash
<!-- show: points -->
- IP hash pins each client to one replica
- Remove 1 of 5 with modulo: about 80 per cent of clients move
- With rendezvous hashing: about 20 per cent, only the removed one's
- Prefer stateless replicas with a shared session store
**Arjun:** Our login sessions live in memory. Can't we just pin users with IP hash?

**Maya:** You can, but it couples routing to state. Remove a replica and every user pinned to it is logged out. With plain modulo hashing it's worse: about eighty per cent of all users move when one of five replicas goes. Rendezvous hashing moves only the removed replica's twenty per cent, but those sessions are still lost.

**Arjun:** And scaling out?

**Maya:** New replicas only get new clients, so a hot replica stays hot. And one corporate NAT can put thousands of users behind one IP. The fix is stateless replicas with sessions in a shared store like Redis, or a signed token the client carries. Keep affinity for optimisations, like cache locality, or a WebSocket that must stay on one node.

## What the Go demo does
<!-- show: points -->
- Every strategy implements Pick, returning a backend and done
- Smooth weighted round robin: weights 5, 1, 1 interleave the turns
- Least connections finds the minimum and increments under one lock
- Mean latency: round robin 3.25 ms, P2C 1.69 ms, LRT 1.00 ms
**Arjun:** How is the repo's code structured?

**Maya:** Every strategy implements a Balancer interface with Pick, which returns a backend and a done function. Round Robin is an atomic counter, lock free. Weighted Round Robin is NGINX's smooth version: weights five, one, one produce a a b a c a a, spreading the heavy backend's turns instead of five in a row.

**Arjun:** Why does least connections need a lock?

**Maya:** So that find the minimum and increment happen together. Without it, concurrent picks would all see the same idle backend. Ties rotate the starting point. Power Of Two samples two distinct backends. In the example, mean latency drops from about three point two five milliseconds for round robin to one point six nine for power of two and one millisecond for least response time.

## L4 versus L7
<!-- show: points -->
- L4 routes connections by IP and port; fast, protocol agnostic
- L4 keeps a long-lived gRPC connection on one backend
- L7 parses HTTP: per-request balancing, routing, retries
- L7 costs more CPU and must terminate TLS
**Arjun:** Does it matter where the balancer sits?

**Maya:** A lot. A layer four balancer routes TCP connections without reading the payload. It's fast and can pass TLS through, but it balances connections, not requests. A long lived HTTP two or gRPC connection carrying thousands of requests stays on one backend. A layer seven balancer parses HTTP, so it balances each request, routes by path, retries, and can use latency aware strategies, at more CPU per request.

**Arjun:** And when are load aware strategies wrong?

**Maya:** When a request must go to the replica that holds its data, like a sharded cache. Use consistent hashing or rendezvous for that.

## What to remember
<!-- show: points -->
- Round robin for uniform, stateless services
- Least connections or P2C when cost varies or a replica gets slow
- Least response time when replicas differ in speed
- Avoid sticky sessions: keep session state in a shared store
**Arjun:** So: round robin when everything's uniform, power of two choices when load varies, least response time when speeds differ, and keep replicas stateless so I don't need stickiness.

**Maya:** That's it. And feed it a health check, so dead backends leave the pool before any strategy has to work around them.
