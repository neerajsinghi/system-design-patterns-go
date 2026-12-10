# WebSocket vs Server-Sent Events vs Long Polling

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between WebSocket, Server-Sent Events and long polling. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, we need live notifications and an order status tracker in our web app. I was going to reach for WebSockets because that is what real-time means, right?

**Maya:** It is one option. All three, WebSocket, Server-Sent Events and long polling, deliver server events with near-push latency. They differ in what the network path must support, who can send, and what happens when the connection breaks. For notifications that flow mostly from server to client, Server-Sent Events is often the simpler fit.

## Long polling
<!-- show: diagram 1 -->
**Maya:** Start with the oldest trick. The client sends a GET for events after forty-one, and the server holds the request. When events forty-two and forty-three arrive, it answers with both and a cursor of forty-three. The client immediately asks again, after forty-three.

**Arjun:** And if nothing happens?

**Maya:** After twenty-five seconds the server answers two oh four, no content, and the client asks again. The cursor travels with every request, so resume is built in, and any server instance can answer. The cost is per delivery: headers, authentication and routing for every batch, and a re-poll from every client after a broadcast. But it survives every proxy.

## Server-Sent Events over HTTP/2
<!-- show: diagram 2 -->
**Maya:** Server-Sent Events is one HTTP response that never ends. The browser tab opens stream one, a GET on the feed accepting text event stream. The server writes event seven. Then the tab sends a like as a POST on stream three, over the same connection.

**Arjun:** So the client can still send. It is not truly one-way.

**Maya:** Right. Client actions are ordinary requests beside the feed. Then look at the bottom. The network drops, the browser waits the retry delay, and reconnects by itself with Last Event ID eight. The server resumes from nine. Reconnect and resume are built into the browser.

## WebSocket
<!-- show: diagram 3 -->
**Maya:** A WebSocket starts as a GET with an Upgrade header, and the server answers one oh one, switching protocols. After that it is no longer HTTP. The client sends a typing frame, the server sends message five hundred and twelve, and there are ping and pong heartbeats.

**Arjun:** And when the socket dies?

**Maya:** That is the important part. The protocol defines nothing above frames. Message IDs, acknowledgements, resume and heartbeats are your application protocol. In the diagram the app reconnects with its own resume token and asks for everything after five hundred and twelve. Browsers do not reconnect a WebSocket for you. Libraries like Socket IO add that.

**Arjun:** So when is all that extra work worth it?

**Maya:** When client messages are frequent and small, like keystrokes, cursor positions or game inputs. A full HTTP request per message would mean headers and routing for a few bytes of payload. It also helps when ordering between client and server messages on one channel matters, or when messages are binary.

## Reconnects and scaling
<!-- show: points -->
- Disconnects are normal: deploys, timeouts, phones changing networks
- Every transport needs a numbered, shared history to resume from
- Long-lived connections need draining and least-connections balancing
- A message must reach the node holding that user's connection
**Arjun:** What breaks first when we scale?

**Maya:** Connection state. A long poll lives for seconds, so it scales like normal HTTP. SSE and WebSocket connections live for hours. Deploys must drain them, new instances stay empty under round robin, and a message for a user must reach whichever node holds the connection, so you need pub-sub or a connection registry.

**Arjun:** And if one node with two hundred thousand sockets crashes?

**Maya:** All those clients reconnect within seconds. Use jittered exponential backoff on the client, connection rate limits at the load balancer, and headroom. And keep the resume history in a shared store, or a client that reconnects to another node cannot resume.

## Browsers, proxies and batteries
<!-- show: points -->
- HTTP/1.1 allows about six connections per origin, shared across tabs
- Buffering proxies make SSE arrive in bursts
- On phones, heartbeat frequency matters more than protocol
- In the background, use APNs or FCM push
**Arjun:** Someone opened our SSE dashboard in eight tabs and the page hung. Why?

**Maya:** Under HTTP 1.1, browsers allow about six connections per origin across tabs, and each stream holds one. Serve over HTTP 2, or share one stream across tabs with a shared worker. And if events arrive in bursts after a delay, a proxy is buffering. Disable buffering for that route and send periodic comment lines.

**Arjun:** And for the mobile app?

**Maya:** The expensive part is waking the radio. A WebSocket pinging every fifteen seconds and a twenty-five second long poll both keep it awake. Batch updates, lengthen heartbeats, and in the background use APNs or FCM.

## Where each one sits
<!-- show: diagram 4 -->
**Maya:** This chart puts direction left to right, from server push only to two-way messaging, and network demands bottom to top. Short polling and long polling sit bottom left: push only, but they work on any HTTP path. SSE is slightly higher.

**Arjun:** And the bottom right is empty.

**Maya:** Because two-way messaging has always needed more than plain request and response. WebSocket sits top right. WebTransport goes furthest, with many streams and unreliable datagrams over HTTP 3, but UDP must be allowed end to end.

## How to decide
<!-- show: diagram 5 -->
**Arjun:** So for notifications and the order tracker?

**Maya:** First: does the client send often on the same channel? For you, no. If it did, you would ask whether you need unreliable datagrams or many streams: WebTransport if yes, WebSocket if not. Next: a mobile app in the background? Then neither, use platform push.

**Arjun:** Web app, in the foreground.

**Maya:** Then: can every hop stream a response unbuffered? If yes, SSE. If not, are updates rarer than once a minute? Then plain short polling. Otherwise, long polling. For your case, SSE, with long polling as a fallback.

## What to remember
<!-- show: points -->
- SSE for mostly server-to-client updates, with resume built in
- WebSocket when the client sends often or messages are binary
- Long polling survives any network path and makes a great fallback
- Whatever you pick, design resume, backoff and draining
**Arjun:** Last pushback. Isn't WebSocket just faster?

**Maya:** Once the connection is open, an SSE event and a WebSocket frame both arrive in about one network trip. The differences are framing overhead and who can send, not raw latency. Pick by direction and by what the path supports.

**Arjun:** SSE for us, and plan for reconnects from day one.

**Maya:** That is it. The patterns on the main page, like Server-Sent Events, long polling and the WebSocket hub, show each piece in Go.
