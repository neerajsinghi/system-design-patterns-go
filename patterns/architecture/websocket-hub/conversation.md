# WebSocket Hub

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the WebSocket hub pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Chat across many servers
<!-- show: title -->
**Arjun:** Maya, our chat prototype works on one server. Now we have three servers behind a load balancer, and messages randomly vanish. Alice sends to Bob, and Bob only gets it sometimes.

**Maya:** Because a WebSocket is one long-lived TCP socket, it's pinned to exactly one server node. Alice's message lands on her node, but only the node holding Bob's socket can write to it. And Bob might be on a phone and a laptop, on two different nodes.

**Arjun:** So every server needs to know where everyone is.

**Maya:** That's one of three problems. The other two are slow clients and dead connections that look alive. A WebSocket hub handles all three.

## Three problems request-response never had
<!-- show: points -->
- Connections are pinned: only the owning node can write
- One slow client can stall a fan-out loop for everyone
- Dead connections look alive when no FIN ever arrives
**Arjun:** What's the slow client problem?

**Maya:** If your fan-out code writes to each socket in turn, a phone on a bad link with a full TCP window blocks the loop, and every user after it waits. One bad connection hurts everyone.

**Arjun:** And dead connections?

**Maya:** When a NAT box drops its mapping or a phone goes to sleep, no closing packet arrives. The server's socket stays open, holding memory and a file descriptor, and messages sent to it just disappear.

## Routing a message to Bob
<!-- show: diagram 1 -->
**Maya:** Here's the whole design. Alice is connected to node A and sends at bob hi. Node A's hub asks the registry which nodes hold Bob, and the registry answers node B and node C, because Bob has a laptop on one and a phone on the other.

**Arjun:** Then node A publishes to both?

**Maya:** Yes, onto a pub-sub bus, on topics named after each node. Node B's hub and node C's hub receive it, and each one puts the message on the right connection's queue. A writer drains each queue to the socket. So both of Bob's devices get it, and only the owning node ever writes.

**Arjun:** What's the slow client box on node C?

**Maya:** Every connection has its own bounded queue and its own writer. When a queue fills up, a policy kicks in: drop the oldest message, or disconnect the client. Either way, that slow client only hurts its own queue.

## Drop oldest or disconnect?
<!-- show: points -->
- Drop oldest: fine for location or prices, only the latest matters
- Disconnect: better for chat, the client reconnects and fetches history
- The writer pops one message at a time, so the queue keeps its capacity
- A write timeout stops a writer staying stuck forever
**Arjun:** How do I pick between the two policies?

**Maya:** By message type. For live location or prices, only the latest value matters, so dropping the oldest is fine. For chat, every message matters, so disconnecting is better: the client reconnects and fetches history from a durable store.

**Arjun:** How does the hub notice a stuck client?

**Maya:** The writer pops one message at a time. So while it's blocked on a full socket, the queue still has its whole capacity, and the queue overflowing is the signal. There's also a write timeout option, so a writer never stays stuck forever under drop oldest.

## What the Go demo does
<!-- show: points -->
- Upgrade and Dial implement the RFC 6455 handshake from scratch
- ReadFrame rejects malformed frames before allocating
- Register returns a connection ID and starts reader and writer
- Cluster holds the bus and a registry counting per user and node
**Arjun:** Does the repo use a WebSocket library?

**Maya:** No, it implements the protocol itself. Upgrade checks the GET, the upgrade headers, version thirteen and the key, hijacks the socket, and writes the one oh one Switching Protocols response with the accept hash. Dial is the client side, and it masks every frame it sends. ReadFrame rejects reserved bits, bad opcodes, oversized control frames, and checks the size limit before allocating.

**Arjun:** And the hub part?

**Maya:** Register returns a connection ID like node A slash seventeen, and starts a read goroutine and a writer goroutine. A Cluster holds the pub-sub broker and a registry that counts connections per user and node. That count matters: if Bob has two devices on node B and one disconnects, he stays registered. SendToUser delivers locally and publishes to every other node holding the user.

## Heartbeats
<!-- show: points -->
- Each sweep closes connections silent longer than the timeout
- Everyone else gets a ping; any frame counts as a sign of life
- The timeout must be longer than the interval
- Detection lags by up to interval plus timeout
**Arjun:** How does it find the dead sockets?

**Maya:** A heartbeat sweep. Connections that have been silent for longer than the pong timeout are closed and removed from the registry. Everyone else gets a ping. Any frame counts as a sign of life, pong or message.

**Arjun:** Any gotchas?

**Maya:** The option that configures it refuses a timeout no longer than the interval, which would cut off healthy clients. And pings cost battery and bandwidth on mobile, while detection still lags by up to the interval plus the timeout. In the example, on a fake clock, a client that stopped answering pings is removed at thirty seconds.

## What the example measured
<!-- show: points -->
- 3 nodes, 205 connections, Bob on two nodes
- Chat reached both of Bob's devices in about 1 to 2.5 ms
- Slow client evicted at update 17 with a 16-slot queue
- The other 30 watchers got all 6,000 deliveries
**Arjun:** Does the isolation actually work under load?

**Maya:** The example runs three nodes with two hundred and five connections. Alice's chat reached both of Bob's devices in about one to two and a half milliseconds, and the socket write counts show zero writes on node A, one on B, one on C. Only owners write.

**Arjun:** And the client that never reads?

**Maya:** With a sixteen slot queue and the disconnect policy, it was evicted at update seventeen of two hundred. The thirty other watchers got all six thousand deliveries, with a median of about one hundred and fifty five microseconds. Their median was a bit higher while the stuck client was attached, and dropped after it was evicted.

## Running it in production
<!-- show: points -->
- Load balancers must pass Upgrade and outlast the ping interval
- Prefer least-connections: connections live for hours
- Every connection costs a file descriptor and socket buffers
- Redis pub-sub is fire and forget: keep a durable message store
**Arjun:** What bites people in production?

**Maya:** Load balancers first. They must pass the upgrade headers through, and their idle timeout must be longer than the ping interval, or they cut quiet connections themselves. Prefer least-connections over round robin, because connections live for hours, and a node added during a deploy starts empty and never catches up.

**Arjun:** And capacity per node?

**Maya:** Each connection costs a file descriptor, kernel socket buffers, two goroutines, a queue and a reader. In the example, a client that stopped reading absorbed about five hundred and forty kibibytes before the hub noticed. Also, the in-process bus never loses messages, but Redis pub-sub is fire and forget. So chat systems also write messages to a durable store and let clients catch up after reconnecting.

## What to remember
<!-- show: points -->
- A hub per node owns its sockets; a registry says who is where
- Route via a pub-sub bus so only the owning node writes
- Bounded per-connection queues isolate slow clients
- Heartbeats find dead sockets; use SSE if traffic is one way
**Arjun:** Let me summarise. Each node owns its sockets, a registry says which nodes hold a user, the bus carries messages to the owners, every connection gets its own bounded queue, and heartbeats clean up the dead.

**Maya:** Perfect. And don't use it when updates flow one way and are infrequent. SSE or polling is simpler and stateless. For apps in the background on mobile, the OS kills sockets anyway, so push notifications are the channel.

**Arjun:** So WebSockets when both sides talk often.

**Maya:** Exactly. Chat, games, live cursors, and that's where Slack, Discord and WhatsApp use gateway fleets just like this.
