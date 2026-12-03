# Async Request-Reply

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the async request-reply pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## Four encodes, zero results
<!-- show: title -->
**Arjun:** Maya, our video encode endpoint takes a few minutes. Clients keep getting five hundred fours from the load balancer, they retry, and our encoders are running the same video three or four times. Nobody ever gets the result.

**Maya:** That's three problems arriving together. Most proxies cut a request after thirty to sixty seconds of silence, so the client sees a timeout while the server is still working. The retry looks like a brand new job, so you start another encode. And every attempt pins a goroutine, a connection and maybe a database transaction for the whole duration.

**Arjun:** So a few slow jobs can starve everyone else.

**Maya:** Exactly. The fix is to split the call in two: start the work, then ask how it's going. That's async request reply.

## The conversation over HTTP
<!-- show: diagram 1 -->
**Maya:** Follow the sequence. The client posts to slash jobs with an idempotency key. The API stores the job, puts it on a queue, and immediately answers two oh two Accepted, with a Location header pointing at slash jobs slash job one, and Retry After one second.

**Arjun:** And then a worker picks it up from the queue.

**Maya:** Right. Meanwhile the client polls the status URL. The first poll says running, progress zero point four. When the worker finishes, the API can also post a signed callback to the client's callback URL. On the next poll, the status returns three oh three See Other, pointing to slash result. The client follows that and gets the result bytes.

**Arjun:** Why a redirect instead of putting the result in the status response?

**Maya:** The status resource stays small and cacheable, and the result can live somewhere else entirely, like object storage or a pre signed URL, without changing the protocol. Browsers and Go's default HTTP client follow the three oh three automatically, so even a naive client ends up with the result.

## Retries that do not duplicate work
<!-- show: points -->
- Same Idempotency-Key, same body: the same job comes back
- Same key, different body: rejected with 422
- 16 concurrent posts with one key create exactly one job
- Expired jobs take their key with them
**Arjun:** What stops the retry problem now?

**Maya:** The idempotency key. A retried post with the same key and the same body returns the same job, with a header saying it was replayed. The same key with a different body gets a four twenty two. Creating a job takes a few microseconds under the server mutex, so there's no in progress window. The test fires sixteen concurrent posts with one key and gets exactly one job.

**Arjun:** Do keys live forever?

**Maya:** No. Finished jobs expire after a retention period, and their key goes with them, so a resubmit after expiry starts new work. Queued and running jobs never expire.

## Polling, backoff and push
<!-- show: points -->
- Poll with exponential backoff, never sooner than Retry-After
- Result arrived at 8 seconds for a 5 second encode
- That gap is the latency cost of polling
- Callbacks, server-sent events or long polling remove it
**Arjun:** How often should clients poll?

**Maya:** With exponential backoff, never sooner than Retry After. In the example, a five second encode, the client waits the one second hint, then polls at one, two, four and eight seconds. It gets the result at eight seconds even though the encode took five.

**Arjun:** Three seconds wasted.

**Maya:** That's the latency cost of polling: up to one poll interval. A completion callback, or a push channel like server sent events or long polling, removes it. The server has an On Update hook that fires on every state change, which is exactly where you'd wake those waiters.

## What the Go demo does
<!-- show: points -->
- Server is an HTTP handler with post, get, result and delete routes
- A worker pool reads a bounded queue; a full queue returns 503
- Cancel queued jobs at once; running jobs get a cancelled context
- Client Submit, Await and Wait handle backoff and the redirect
**Arjun:** What does the repo's code build?

**Maya:** New takes a Work function and options, and returns a Server that's an HTTP handler. With Workers and With Queue Size set up a worker pool reading a buffered channel. A full queue answers five oh three instead of blocking, which is load shedding at the front door. A panic in Work fails the job instead of killing the worker.

**Arjun:** And cancel?

**Maya:** Delete on a queued job cancels it immediately. On a running job it returns two oh two, and the worker's context is cancelled so it finishes the transition. On the client side, Submit posts the job, Await sleeps the Retry After, and Wait polls with backoff. It reads the Location itself rather than following the redirect blindly.

## The synchronous version, for comparison
<!-- show: points -->
- Synchronous: 4 attempts time out, 4 encodes, 20 seconds of work, no result
- Async: one encode, result at 8 seconds
- Resubmit with the same key returns the same job
- 24 hours later, Sweep removes finished jobs: 404
**Arjun:** How bad was the synchronous version in the demo?

**Maya:** A five second encode behind a two second load balancer timeout. All four attempts, one plus three retries, time out. Four encodes start, all four finish with nobody listening. Twenty seconds of encoding for zero results. The async version encodes once, and the callback fires once.

**Arjun:** Is this production ready?

**Maya:** No. Everything lives in one process's memory, so a restart loses jobs. In production you write the job row and its key in one transaction, use a durable queue, and keep large results in object storage. Job IDs here are sequential for readability. Real ones should be random, every request should check the caller owns the job, and client supplied callback URLs are a server side request forgery risk.

## Trade-offs and when not to use it
<!-- show: points -->
- More parts: two endpoints, a job store, a queue, workers
- Clients must poll or accept callbacks
- Work under a second? Keep it synchronous
- Need a stream of results? Use server-sent events or WebSockets
**Arjun:** What does it cost us?

**Maya:** Two endpoints, a job store, a queue and a worker fleet instead of one handler. Clients must be written to poll, or a naive one just sees a two oh two. And job state must be stored, expired and secured per caller across replicas.

**Arjun:** When would you not use it?

**Maya:** When the work reliably finishes well under a second, a plain call is simpler and faster. If the client needs a continuous stream of results, use server sent events or WebSockets. And between backend services, a message queue with a reply queue may fit better than HTTP polling.

## What to remember
<!-- show: points -->
- 202 with Location and Retry-After, then poll the status
- 303 to the result once it succeeds
- Idempotency keys make submits safe to retry
- Cap workers, shed load when the queue is full
**Arjun:** So: accept fast with a two oh two, let workers do the heavy lifting, poll politely, redirect to the result, and make the submit idempotent.

**Maya:** That's it. No request outlives the load balancer, and a retry never doubles the work.
