# Scenario: The Map Shows the Rider in the Wrong Place

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the stale rider location scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## Ringing the bell from a kilometre away
<!-- show: title -->
**Arjun:** Maya, dinner time complaints about our live rider map. One customer's rider is still a kilometre away while ringing the doorbell. Another sees the dot move towards them, then jump back a few streets. A third watched the rider sit in one spot for two minutes, because the rider's phone lost signal in a basement car park.

**Maya:** Three different wrong maps. That usually means several causes stacked together. And support can't help, because each customer's map is wrong in its own way. Let's list what we see before guessing.

## The symptoms
<!-- show: points -->
- The dot lags the rider by hundreds of metres
- The dot jumps backwards to a place the rider already passed
- A silent rider shows a confident dot with no age on it
- Opening the app more often returns the same position for a minute
**Arjun:** The dot lags by hundreds of metres, sometimes close to a kilometre. It jumps backwards. A silent rider looks exactly like a rider waiting at a red light. And refreshing doesn't help: the API returns the same position for up to a minute.

**Maya:** That last one is a big clue. The same answer for a minute means a cache. And jumping backwards means something old is overwriting something new. Let's walk through the pipeline from the rider's phone to the customer's screen.

## Root cause: polling, caching and arrival order
<!-- show: points -->
- The app polls every 30 seconds: 15 seconds old on average
- The location API caches each rider for 60 seconds
- The store keeps whatever arrives last, not whatever was measured last
- Delayed and redelivered fixes overwrite newer ones
**Maya:** The customer app polls every thirty seconds, so even a perfect answer is fifteen seconds old on average. Then the location API caches each rider for sixty seconds, on data that changes every two. So every other poll returns the previous answer, and the shown position can be ninety seconds old.

**Arjun:** And the backwards jumps?

**Maya:** Rider GPS fixes go through a queue. Some are delayed several seconds behind newer ones, and a few get stuck in a consumer retry and are redelivered over a minute late. The store overwrites whatever it has with whatever arrives. So an old fix replaces a newer one, and if a poll lands in that window, the dot goes backwards.

## Root cause: no staleness signal, and stale routing
<!-- show: points -->
- No timestamp in the response, nothing tracks a silent rider
- After a gateway restart, customers reconnect elsewhere
- Routing that remembers the old node sends updates into the void
**Arjun:** And the rider in the car park?

**Maya:** The response carries no timestamp, and nothing tracks whether a rider is still sending. A silent rider looks the same as a stopped one. And during the investigation the team found a fifth problem: after a customer facing gateway node restarted, its customers' updates kept going to that dead node for a while, because the routing remembered where they used to be.

## The fix: timestamps and leases
<!-- show: points -->
- Fixes carry the device timestamp; older ones are rejected
- Each rider holds a heartbeat-renewed presence lease
- When the lease expires, the customer sees last updated a while ago
**Maya:** The fix uses several patterns. First, presence. Riders send fixes with their device timestamps, and the store's Update Position keeps a fix only if it's newer than the one it has. Late and redelivered fixes are rejected, so the dot never goes backwards.

**Arjun:** Device clocks can be wrong, though. Why trust them?

**Maya:** The clock can be off, but it's consistent for one phone, and we only ever compare fixes from the same phone. Arrival time is exactly what broke. Second, each rider holds a heartbeat renewed lease. When it expires, the customer is told the dot is stale. A rider who lost signal shows last updated forty seconds ago instead of a confident wrong dot.

## The fix: push, route, and keep only the newest
<!-- show: points -->
- Customers hold a WebSocket; fixes are pushed, not polled
- A registry says which node holds each customer's socket
- One-slot, drop-oldest send queue per connection
- Haversine distance measures error in metres on the ground
**Maya:** Third, customers hold a WebSocket, and each accepted fix is pushed to whichever node the WebSocket hub's Registry says holds that customer's socket. No polling delay, and after a gateway restart, pushes follow the customer to the new node.

**Arjun:** What about customers on slow connections? Won't they build up a backlog?

**Maya:** That's the backpressure piece. Each connection has a one slot Send Queue with Drop Oldest. A position replaces the one before it, so a slow link only needs the newest. Queueing old ones would just make them watch the rider replay the last minute. Chat would be different, every message matters there. Finally, display error is measured with the geospatial index's haversine Distance, so the target is in real metres.

## What the Go demo does
<!-- show: points -->
- 40 riders for 600 simulated seconds, a fix every 2 seconds
- 12 per cent of fixes delayed, 3 per cent redelivered very late
- Four riders lose signal for two minutes
- A gateway node crashes at second 420
**Arjun:** How does the repo test all of this?

**Maya:** Forty riders move for six hundred simulated seconds, sending a fix every two seconds with a little GPS noise. Twelve per cent are delayed four to twelve seconds and three per cent are redelivered thirty five to ninety seconds late. Four riders lose signal for two minutes. In the fixed version, customers are spread over four gateway nodes, and one crashes at second four hundred and twenty.

**Arjun:** And the results?

**Maya:** Broken's p95 error was three hundred and ninety metres, with eighteen backward jumps and positions up to a hundred and eighty nine seconds old shown with no warning. Fixed's p95 was forty three metres, zero backward jumps, and the oldest unflagged position was eighteen seconds. The largest error while not flagged stale fell from nine hundred and twenty nine metres to ninety six.

## The trade-offs
<!-- show: points -->
- 40 persistent connections, one per customer
- More than five times as many messages as polling
- An 8 second lease caused 6 brief false alarms
- 9 pushes lost to the dead node before routing caught up
**Arjun:** What does this cost?

**Maya:** One persistent connection per customer, and more than five times as many messages as polling: about ten thousand pushes against eight hundred polls. The lease of eight seconds caused six brief false alarms, healthy riders whose next few fixes were all delayed. Showing last updated in grey is a soft signal, so erring short is cheap.

**Arjun:** And the crash?

**Maya:** Nine pushes were lost to the dead node in the two seconds before the cluster noticed. For positions that's fine, because the next one supersedes them, and reconnecting customers get a snapshot from Latest Position.

## What to remember
<!-- show: points -->
- Order by measurement time, not arrival time
- Tell users when data is stale; a lease makes silence visible
- Push latest-only updates, routed by a registry
- Don't put a long cache in front of fast-changing data
**Arjun:** So the cache that made polling affordable was what made the dot stale.

**Maya:** Exactly. Keep only newer fixes, flag silence with a lease, push instead of poll, route through a registry that follows reconnects, and drop old positions for slow clients. To scale to a city, shard presence by rider and the registry by customer, and only push to customers with the map open.

**Arjun:** Newest wins, silence shows, and every push finds its customer.

**Maya:** That's it. The main page links to the presence, WebSocket hub, backpressure and geospatial index patterns in Go.
