# Long Polling

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the long polling pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## When push channels are blocked
<!-- show: title -->
**Arjun:** Maya, our notifications use server sent events, but a big customer's corporate proxy buffers the stream, so nothing arrives. WebSockets get refused by their gateway too. Right now their clients ask anything new every two seconds, and nearly every answer is empty.

**Maya:** That's short polling, and it's a bad deal for sparse updates. Almost every request comes back empty, and each update still waits up to the interval for the next tick. Lowering the interval buys latency with load, linearly, for every client, all the time.

**Arjun:** So what works through any proxy but still feels like push?

**Maya:** Long polling. It keeps plain HTTP request and response, but the server holds the request open until there's something to say.

## How it works
<!-- show: points -->
- Every event gets a monotonically increasing cursor
- Client sends GET poll with the last cursor it has
- Newer events exist? Answer at once, all of them in one batch
- Otherwise hold until a publish, or answer 204 after about 25 seconds
**Arjun:** Walk me through one request.

**Maya:** Every event in the topic gets a cursor that only ever goes up. The client asks for everything after cursor N. If newer events exist, the server answers immediately with all of them and the new cursor. Otherwise it holds the request until an event is published, or until a timeout, typically twenty five to thirty seconds, when it answers two oh four No Content.

**Arjun:** And then the client asks again.

**Maya:** Straight away, with the cursor it now has. While idle, each client costs one request per hold timeout instead of one per short poll tick. And when news arrives, it's one wakeup plus one response away.

## The cursor closes the gap
<!-- show: diagram 1 -->
**Maya:** The sequence shows why the cursor matters. The client polls with cursor four. Nothing is newer, so the server holds. A publish creates cursor five and wakes the waiter, which gets a two hundred with event five.

**Arjun:** And then there's that note, no request open here.

**Maya:** That's the dangerous moment. Between two polls, nothing is held. Event six is published right then. Without a log, it would be lost. But it's kept in the log, so the next poll asks for everything after five and gets event six immediately, without waiting.

**Arjun:** And the bottom of the diagram?

**Maya:** The client polls with cursor six. Nothing happens for twenty five seconds, so the server answers two oh four, and the client polls again with the same cursor. Clean, cheap, and no events lost.

## Waking waiters without lost wakeups
<!-- show: points -->
- One notify channel; publish closes it and installs a new one
- Check the log and grab the channel under one lock
- Select on the channel, a timer and the request context
- sync Cond cannot be combined with a timeout in one select
**Arjun:** How does the server wake all the held requests without busy looping?

**Maya:** The topic holds one notify channel. A waiter checks the log and, under the same lock, takes the current channel. Then it selects on that channel, its timer and its request context. Publish closes the channel, which every waiter sees as a broadcast, and installs a fresh one.

**Arjun:** Why does the lock matter?

**Maya:** Because checking the log and grabbing the channel happen together, a publish lands either before the check, so the waiter sees the event, or after it, so the waiter's channel gets closed. There's no window for a lost wakeup. A sync Cond would give the same broadcast, but you can't combine it with a timeout or a cancelled context in one select.

## What the Go demo does
<!-- show: points -->
- New returns a Topic with max wait, max held and history options
- Wait is the core; Serve HTTP wraps it with cursor and wait params
- Past the cap: 503 with Retry-After; stale cursor: reset flag
- Client Run loops, backs off on errors, honours Retry-After
**Arjun:** What's in the repo's code?

**Maya:** New returns a Topic. With Max Wait defaults to twenty five seconds, With Max Held caps held requests at ten thousand by default, and With History keeps one thousand twenty four events for clients that fall behind. Publish assigns the next cursor and wakes every waiter. Serve HTTP answers two hundred with a batch, two oh four on timeout, and five oh three with Retry After past the cap.

**Arjun:** What if a cursor is older than the history?

**Maya:** Or newer than anything published, because the server restarted. The answer is flagged reset, so the client refetches full state instead of silently skipping events. On the client side, New Client tracks the cursor, and Run loops, backing off after errors. In the example, short polling took about twenty eight requests, twenty of them empty. Long polling took eleven, with one empty.

## Two production traps
<!-- show: points -->
- Every hop has an idle timeout; held requests look idle
- Keep holds around 20 to 30 seconds, under every timeout
- Client HTTP timeout must be longer than the hold
- After a broadcast, every client re-polls at once: add jitter
**Arjun:** What goes wrong in production?

**Maya:** First, idle timeouts. Many load balancers default to around sixty seconds, some corporate proxies thirty or less. A held request carries no bytes, so it looks idle. If the hold outlasts any hop's timeout, the client sees an error instead of a clean two oh four. And make the client's own HTTP timeout longer than the hold.

**Arjun:** And the second?

**Maya:** The thundering re-poll. One publish wakes a hundred thousand clients, and they all poll again in the same instant, then stay synchronised at every timeout. Use per user topics, batch events, add jitter before re-polling and to the hold itself, and keep the cap so a spike becomes five oh threes instead of a crash. Also, with several instances, the log and wakeup must be shared, through something like Redis Streams or Kafka.

## When not to use it
<!-- show: points -->
- High-frequency streams: use server-sent events or WebSockets
- Rare updates where a minute of delay is fine: short poll
- One held request per waiting client costs memory
**Arjun:** When is it the wrong choice?

**Maya:** For high frequency streams like prices or game state. Each client re-polls constantly and you pay request overhead per batch, where server sent events or WebSockets carry the same data on one connection. And if updates are rare and a minute of delay is fine, plain short polling with a long interval is simpler.

**Arjun:** Who actually uses long polling today?

**Maya:** Dropbox has a long poll endpoint for file changes, the Telegram Bot API's get updates takes an offset and a timeout, and Consul blocking queries take an index and a wait.

## What to remember
<!-- show: points -->
- Hold the request until there is news, or answer 204
- A cursor into a retained log means nothing is lost between polls
- Cap held requests and keep holds under proxy timeouts
- Jitter re-polls to avoid the thundering herd
**Arjun:** So: hold the request, answer when there's news, carry a cursor so gaps are covered, cap the waiters, and jitter the re-polls.

**Maya:** That's it. Push latency over plain HTTP, and it passes proxies that break everything else.
