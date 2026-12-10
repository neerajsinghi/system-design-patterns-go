# Server-Sent Events (SSE)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the server-sent events pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The live price ticker
<!-- show: title -->
**Arjun:** Maya, product wants a live price ticker on the dashboard. Right now the browser polls every five seconds, and it's both laggy and wasteful. I was about to reach for WebSockets. Is that overkill?

**Maya:** Probably. Ask who needs to talk. If the server pushes and the browser only listens, WebSockets give you a two-way channel you don't need, special proxy handling, and no built-in way to resume after a disconnect. Server-sent events, or SSE, is a better fit for one-way feeds.

**Arjun:** Resume matters? Connections are pretty stable.

**Maya:** Not on mobile or corporate networks. They drop long-lived connections all the time, and with a naive stream, any price published during the gap is silently lost.

## What an SSE stream looks like
<!-- show: points -->
- A plain HTTP response with content type text slash event-stream
- The response never ends; each event is id, event and data lines
- A blank line ends each event
- retry sets the reconnect delay; ping comments keep proxies awake
**Arjun:** So what is SSE, concretely? A new protocol?

**Maya:** It's just a plain HTTP response that never ends. The content type is text slash event-stream. The server writes lines starting with id, event, and data, and a blank line terminates each event. Because it's ordinary HTTP, it works through proxies, load balancers and HTTP 2.

**Arjun:** What keeps an idle connection from being killed by a proxy?

**Maya:** Comment lines. A line that starts with a colon, like colon ping, is ignored by the client but counts as traffic. And a retry line tells clients how long to wait before reconnecting.

**Arjun:** And the repo has a client too, not just a server?

**Maya:** Yes, a spec-following parser called Client. It handles comments, multi-line data, the retry field, and it doesn't dispatch events that have no data, just as the spec says. It remembers the last ID it saw and reconnects with it.

## Resuming after a drop
<!-- show: diagram 1 -->
**Maya:** This diagram is the heart of it. The client sends a GET for slash prices, asking for an event stream. The broker replies with retry fifty, then event one, then event two. Every event carries an ID.

**Arjun:** Then the connection drops.

**Maya:** Right, and while the client is gone, the broker publishes events three and four. It keeps them in a bounded history, the last N events. When the client reconnects, it sends a header called Last Event ID with the value two.

**Arjun:** So the broker knows exactly where I left off.

**Maya:** Yes. It replays three and four from history, then continues live with five. Nothing missed, nothing duplicated. And the browser's EventSource API does that reconnect and header for you, with no library.

**Arjun:** What if I was gone so long that event three fell out of history?

**Maya:** Then replay can't help, and the client has to start over. We'll get to how the code signals that.

## What the Go demo does
<!-- show: points -->
- Publish assigns increasing IDs and keeps a bounded history
- Non-blocking send: a full subscriber is dropped, not waited for
- Replay backlog and live channel registered under one lock
- An event called reset when the requested ID is out of range
**Arjun:** How does the repo's broker work?

**Maya:** Publish on the Broker assigns a monotonically increasing ID, appends the event to a bounded history, and does a non-blocking send to every subscriber. If a subscriber's buffer is full, the broker drops it and closes its channel.

**Arjun:** Dropping a client sounds harsh.

**Maya:** It's deliberate. One slow client can't stall the publisher, and the dropped client simply reconnects and catches up through Last Event ID replay. The other subtle part is subscribe. It takes the replay backlog and registers the live channel under the same lock, so no event can fall between replay and live.

**Arjun:** And the example program?

**Maya:** It streams stock prices, drops the network mid-stream, and the client reconnects with Last Event ID. The server replays exactly the prices it missed.

## Edge cases that bite
<!-- show: points -->
- Requested ID too old or from the future: send reset, refetch state
- Multi-line data is split so payloads cannot inject fields
- nginx needs buffering turned off for the stream
- History is per instance: share a log or use sticky routing
**Arjun:** What does the client see when its ID is too old?

**Maya:** The broker sends an event of type reset first, so the client knows to refetch full state. Same thing if the ID is newer than anything published, which happens after a server restart wipes the in-memory history.

**Arjun:** Any security angle?

**Maya:** Yes. The write event helper splits multi-line data into several data lines and strips newlines from the event type. Otherwise a payload containing a newline could inject extra fields into the stream.

**Arjun:** And running several server instances?

**Maya:** Each broker's history is local. If a client reconnects to a different instance, that history doesn't have its events. Back it with a shared log like Redis Streams or Kafka, or use sticky routing. Also, set the header that disables nginx buffering, or the proxy will sit on your events.

## The limits
<!-- show: points -->
- Server to client only; client messages need separate requests
- Text only, so binary must be encoded
- HTTP 1.1 browsers allow about 6 connections per origin
- Replay depth is bounded by memory
**Arjun:** Where does SSE fall short?

**Maya:** It's server to client only, so anything the client sends needs separate requests. It's text only, UTF-8, so binary has to be encoded. And over HTTP 1.1, browsers limit you to about six connections per origin, which hurts if a user opens many tabs. HTTP 2 multiplexing fixes that.

**Arjun:** And replay isn't infinite.

**Maya:** No. Replay depth is bounded by memory. Past that, clients must reset.

## Choosing a transport
<!-- show: points -->
- Short polling: rare updates, seconds of staleness is fine
- Long polling: lower latency when streams cannot stay open
- SSE: one-way feeds like logs, dashboards and LLM tokens
- WebSocket: the client also sends often, like chat or games
**Arjun:** So when would I still pick WebSockets?

**Maya:** When the client must send frequent messages on the same channel: games, collaborative editing, chat. The rule of thumb in the README is to start with polling when freshness is loose, move to SSE when the server has to push, and reach for WebSockets only when the client has to push often too.

**Arjun:** What about service-to-service streaming?

**Maya:** Avoid SSE there, and for binary high-frequency data. G R P C streams or a message broker are better. SSE shines for dashboards, notifications, log tailing, and LLM token streaming. The OpenAI and Anthropic APIs stream completions exactly this way.

## What to remember
<!-- show: points -->
- SSE is a never-ending HTTP response for one-way live feeds
- Every event has an ID; reconnects send Last Event ID
- Replay from bounded history, or send reset when you can't
- Drop slow clients instead of stalling the publisher
**Arjun:** Let me summarise. A never-ending HTTP response, numbered events, and the client says where it left off when it reconnects.

**Maya:** Plus a bounded history to replay from, and an honest reset when the gap is too big. And remember that every fan-out server needs a per-connection limit on what it buffers.

**Arjun:** Which is why the broker drops slow clients.

**Maya:** Exactly. Dropping is safe because resume is built in. That's what makes SSE so pleasant for one-way feeds.
