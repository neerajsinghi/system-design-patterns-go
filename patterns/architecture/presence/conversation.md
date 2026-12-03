# Presence

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the presence pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## Online, offline, online, offline
<!-- show: title -->
**Arjun:** Maya, our chat app updates a last seen column on every heartbeat. The database is drowning, and users complain their friends keep flickering between online and offline. What are we doing wrong?

**Maya:** Two things. First cost: heartbeat interval times users becomes your write rate. A million connected users heartbeating every ten seconds is a hundred thousand writes per second, of data that's worthless a minute later. Second flicker: phones drop their connection when they change cell towers, enter a lift, or switch from Wi Fi to four G. If every drop is announced, friends see offline, online, offline, and the fan out multiplies.

**Arjun:** So presence shouldn't live in the database at all?

**Maya:** Not on the hot path. Keep it as leases in fast, expiring memory, separate from the system of record.

## Leases, devices and routing
<!-- show: points -->
- Each connection holds a TTL lease, recording its gateway node
- Online if any device is live and active; offline when no lease is left
- Lookup returns live connections, so messages reach the right gateway
- Write last seen to the database once, on the offline event
**Arjun:** What's a lease here?

**Maya:** Each connection holds a lease keyed by user and connection, recording which gateway node owns the socket. Heartbeats renew it. If a gateway crashes, its heartbeats stop and its leases expire on their own. No cleanup job needed.

**Arjun:** And with a phone and a laptop both open?

**Maya:** The user's state is derived from all their leases. Online if any device is live and active, away if connected but idle, offline when no lease is left. The same leases answer routing: Lookup returns the live connections with their node IDs, so a message for Bob goes to every gateway holding one of his sockets, or becomes a push notification when there are none. And last seen is written to the durable store once per session, on the offline event.

## The state machine
<!-- show: diagram 1 -->
**Maya:** This diagram is the heart of it. The first connect goes straight to Online, announced at once. If all live devices are idle for the away period, the user goes Away. Any activity brings them back.

**Arjun:** And there's a Grace state in the middle.

**Maya:** That's the flap suppression. When the last connection closes or its lease expires, the user goes to Grace, not Offline. If they reconnect within the grace period, they go back to Online with no events at all. Only when grace elapses do we move to Offline, emit the event and persist last seen.

**Arjun:** Why announce online immediately but offline late?

**Maya:** Because offline is the noisy direction. Brief drops are common, brief connects aren't a problem. The price is that a user who really left looks online for the grace period. That's late by design.

## A gateway crashes
<!-- show: diagram 2 -->
**Maya:** This sequence shows the crash case. Alice's phone opens a WebSocket to gateway two. The gateway calls Connect with her connection and node, and her friend's app immediately sees alice online. Then the gateway heartbeats every ten seconds.

**Arjun:** And then gateway two dies.

**Maya:** Heartbeats stop. After the TTL, her lease expires and Lookup for alice is empty, so routing stops trying a dead node. Then the grace period elapses, and only then does her friend see alice offline, with last seen set to her last heartbeat.

**Arjun:** How long does that take in practice?

**Maya:** In the example, a gateway crash holding three hundred thirty three users: routing stops twenty to twenty nine seconds after the crash, and the offline events arrive between thirty five and forty four seconds, adding the fifteen second grace.

## Fan-out is the real cost
<!-- show: points -->
- Without grace: 9,113 state changes from 4,583 socket drops
- With a 15 second grace: 447, only the real outages
- Watchers get coalesced events: one per user per delivery
- Subscribe only to visible contacts; big groups show a count
**Arjun:** Does the grace period make a real difference?

**Maya:** Huge. In ten simulated minutes, two hundred flaky users drop their socket four thousand five hundred eighty three times. Without grace, that's nine thousand one hundred thirteen state changes. With fifteen seconds of grace, four hundred forty seven, only the real outages.

**Arjun:** But heartbeats aren't the expensive part then?

**Maya:** No, fan out is. One user changing state goes to everyone watching them. With two hundred friends, a single flap is four hundred deliveries. So watchers subscribe only to contacts they can see, like the open conversation list, and get coalesced events. Big group chats usually show a member count instead of live presence for everyone.

## What the Go demo does
<!-- show: points -->
- New returns a Tracker: TTL 30 seconds, away 5 minutes, grace 15
- Heartbeat renews without activity; a late one cannot revive a socket
- Lookup and Status expire leases lazily; Sweep emits timed events
- Update Position rejects fixes that are not newer than the stored one
**Arjun:** What's in the repo's code?

**Maya:** New returns a Tracker, with a thirty second TTL, five minutes until away, and fifteen seconds of grace by default. Connect creates a lease and counts as activity. Heartbeat renews without marking activity, so a backgrounded app goes away. A heartbeat after expiry returns an unknown connection error, so a late heartbeat can't revive a dead socket. Disconnect starts grace immediately.

**Arjun:** And reads?

**Maya:** Lookup and Status expire leases lazily. During grace, Lookup is already empty while Status still shows the last state: routing fails fast, the UI stays stable. Sweep, run every second or so, turns time driven changes into events. Watch returns a Watcher with Add, Remove and Drain. Update Position rejects a GPS fix that isn't newer, so a late fix never moves the pin backwards.

## Limits and when not to use it
<!-- show: points -->
- A store restart makes everyone look offline for one heartbeat
- Detection lag: up to TTL plus grace
- Device clocks matter: clamp future-dated GPS fixes
- Not a source of truth for billing, audit or trip history
**Arjun:** What are the weaknesses?

**Maya:** If the store restarts, everyone looks offline until the next heartbeat rebuilds it. Detection lags by up to the TTL plus grace. Position checks trust device clocks, so a future dated fix would block newer ones, and production should cap it at server time plus a small skew. In production, this is sharded by user, or Redis keys with an expiry, with pub sub fanning events to gateways.

**Arjun:** And when shouldn't I use it?

**Maya:** As the source of truth for anything that must survive a restart: audit trails, billing by connected minutes, or full trip history. For very large groups, query presence on demand instead of fanning out. And if you only need to know whether a server is up, service discovery or a health check is enough.

## What to remember
<!-- show: points -->
- Presence is heartbeat-renewed TTL leases in memory
- Derive user state from all devices; route with the same leases
- Announce online at once, offline after a grace period
- Fan-out dominates: watch only visible users, coalesce events
**Arjun:** So: leases in memory, renewed by heartbeats, a grace period before offline, last seen written once, and watchers only for people on screen.

**Maya:** That's it. Same leases as service discovery, applied to people instead of servers.
