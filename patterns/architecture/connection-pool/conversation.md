# Connection Pool

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the connection pool pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## The database that refuses us
<!-- show: title -->
**Arjun:** Maya, during yesterday's traffic spike our database started refusing connections. The queries are fast, so I don't get it. We open a connection per request and close it right after.

**Maya:** That design pays three times. First latency: before the query's first byte, a new connection needs a TCP handshake, usually TLS, and an authentication exchange. That's several round trips, often more than the query itself. Second, sockets: whoever closes the connection keeps it in TIME WAIT for a minute or more, and at thousands of requests per second you run out of ephemeral ports.

**Arjun:** And third?

**Maya:** The backend's connection limit. Postgres has max connections. Concurrency times handshake plus work easily exceeds it, and then new connections are refused. That's what you saw.

## Why the pool must be bounded
<!-- show: points -->
- Reuse fixes handshake latency and TIME_WAIT exhaustion
- An unbounded pool still opens one connection per concurrent request
- A bound turns overload into short waits, not refusals
- If the wait is too long, the caller gets a fast timeout
**Arjun:** So reuse connections. Keep them open in a pool.

**Maya:** Yes, but a pool with no upper bound only fixes the first two problems. During a spike it opens one connection per concurrent request, which is exactly the load that breaks the backend. You need a bounded set of open connections that you lend out.

**Arjun:** And when they're all lent out?

**Maya:** The caller waits in a queue, bounded by its context deadline. The bound turns overload into short waits, and if the wait is too long, a fast timeout the caller can handle, instead of refused connections at the database.

## Borrow, use, release
<!-- show: diagram 1 -->
**Maya:** Walk the flowchart from Get. Is there an idle connection? If yes, validate it. If validation fails, close it, free the slot, and look again. If it's fine, use it.

**Arjun:** And with no idle connection?

**Maya:** If fewer than max open exist, dial a new one. Otherwise join the first in, first out wait queue. From there, three outcomes: someone hands you a connection, someone hands you a free slot so you dial, or your context ends and you get a timeout error.

**Arjun:** And the bottom half is release.

**Maya:** Right. If the connection is older than max lifetime, close it and give the slot to the oldest waiter. If someone's waiting, hand the connection directly to them. If there's room under max idle, keep it idle. Otherwise close it. Retiring old and long idle connections lets the pool shrink after a spike and pick up DNS and failover changes.

## Sizing with Little's law
<!-- show: points -->
- Connections roughly equal throughput times hold time
- 1500 requests a second at 20 milliseconds: about 30 connections
- Size below the database limit divided by app instances
- Shorten hold time before growing the pool
**Arjun:** How big should the pool be?

**Maya:** Little's law. Connections in use is roughly throughput times how long each request holds a connection. Fifteen hundred requests a second at twenty milliseconds is thirty connections on average. Four thousand a second is eighty. Size max open a bit above the peak, because bursts are random.

**Arjun:** So bigger is safer?

**Maya:** No. Stay below the database's limit divided by your number of instances. Ten instances with max open fifty against a database allowing three hundred is already a misconfiguration. And a database with eight cores doesn't run five hundred queries in parallel. Past a point, a smaller pool with a queue gives better throughput. If you call another service in the middle of a transaction, fix that before growing the pool.

## You already have one
<!-- show: points -->
- database/sql: max open defaults to unlimited, max idle to 2
- net/http Transport: max idle per host defaults to 2
- Always read the response body to the end and close it
- HTTP/2, gRPC and PgBouncer change where the limit lives
**Arjun:** Do I need to write a pool in Go?

**Maya:** Usually not. database sql is a pool, but max open defaults to unlimited, which is the unbounded case, and max idle defaults to two, so under hundreds of concurrent queries it closes and reopens constantly. Lifetime and idle time limits are off by default. Set all of them.

**Arjun:** And HTTP clients?

**Maya:** The HTTP transport keeps only two idle connections per host by default, so a hundred concurrent requests to one backend open and close the rest, piling up TIME WAIT. Raise it. And always read the body to the end and close it, or the connection can't be reused. With HTTP two and gRPC, many requests share one connection, and with many app instances, a proxy like PgBouncer multiplexes onto a few dozen database connections.

## What the Go demo does
<!-- show: points -->
- A generic Pool works for any connection type
- Get returns a lease: Release or Discard, only the first counts
- Slots are reserved before dialing and freed after close
- Waiters are FIFO; idle connections are reused newest first
**Arjun:** What does the repo's pool look like?

**Maya:** New takes a dial function, a close function and options like With Max Open, With Max Idle, With Idle Timeout, With Max Lifetime and With Validate. It's generic over the connection type. Get returns a lease with Release and Discard. Only the first call counts, so a stale handle can't return a connection someone else is using.

**Arjun:** Any subtle parts?

**Maya:** The open count includes connections being dialed. The slot is reserved under the lock before dialing, and freed only after close returns, so the backend never sees more than max open, even for an instant. Waiters are strictly first in, first out, and newcomers can't jump the queue. Idle connections are borrowed newest first, so the surplus after a spike ages out.

## The simulation results
<!-- show: points -->
- Dial per request: 1986 of 6963 refused, about 4900 in TIME_WAIT
- Unbounded pool: 98.6 per cent reuse, but 10 refused in the spike
- Bounded at 90: zero refused, 491 short waits averaging 1.8 ms
- Health checks and max lifetime handle restarts and DNS moves
**Arjun:** Does the bound really matter if reuse is high?

**Maya:** The example simulates a database allowing a hundred connections, at fifteen hundred requests a second with a spike to four thousand. Dial per request refused nearly two thousand requests. The unbounded pool reused ninety eight point six per cent, but tried to open a hundred ten in the spike, and ten failed. Bounded at ninety, zero refused, and four hundred ninety one requests waited about two milliseconds.

**Arjun:** And the health checks?

**Maya:** After a database restart, without validation, all forty eight idle sockets each fail one request. With validate on borrow, they're replaced. And after a DNS move, without max lifetime, the pool stays on the old host forever. The cost: a real check is a round trip, and lifetimes without jitter cause reconnect bursts.

## What to remember
<!-- show: points -->
- Pay the handshake once per connection, not per request
- Always bound the pool, below the backend limit per instance
- Size with Little's law and keep hold times short
- Validate, retire old connections, and add jitter
**Arjun:** So: reuse connections, cap them, queue fairly with a deadline, size from throughput times hold time, and retire old ones.

**Maya:** That's it. And in Go, configure the pool you already have before writing a new one. A bounded pool is really a bulkhead around one dependency.
