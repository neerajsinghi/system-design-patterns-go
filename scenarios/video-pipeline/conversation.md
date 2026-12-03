# Scenario: Uploads That Never Finish Processing

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the video pipeline scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## Every upload fails, yet videos appear
<!-- show: title -->
**Arjun:** Maya, our video platform is a mess at evening peak. Every single upload request ends in a gateway timeout, and the app says upload failed, retrying. But the videos do appear, eventually. A two minute clip uploaded at half past eight wasn't playable until after midnight. Creators are re uploading by hand, which makes it worse.

**Maya:** How does the upload API work today?

**Arjun:** It encodes the video inside the POST handler, on whichever encode server picks up the request, first frame to last.

**Maya:** And encoding takes how long?

**Arjun:** About three times the video's length.

**Maya:** Then even a one minute clip outlives a sixty second load balancer timeout. That's our first problem, but not our only one.

## What the fleet is doing
<!-- show: points -->
- Every request cut at the 60 second load balancer timeout
- Encode servers busy all evening, mostly on duplicate copies
- Time to ready for long videos measured in hours
- A crash late in an encode costs almost the whole encode
**Maya:** Look at what the encode servers are busy with. Most of the work is copies of videos that are already done, or still being done elsewhere.

**Arjun:** Copies? Where do they come from?

**Maya:** The app retries after a timeout. But the server never noticed the first client left, so the first encode keeps running, and the retry starts a second one, then a third and a fourth. And for long videos, it's worse still. A two hour keynote needs six hours on one machine. At hour five that machine was recycled, and the encode started over from zero.

## Four root causes
<!-- show: points -->
- Long work held behind a synchronous request
- Retries aren't idempotent: each one is a new encode
- One job on one machine: 47 other servers can't help
- No isolation: short clips wait behind six-hour encodes
**Maya:** First, long work behind a synchronous request, so the load balancer's timeout decides the outcome, not the encode. Second, non idempotent retries. The server can't tell same video again from new video, so every timeout multiplies the work by up to four.

**Arjun:** Third, one machine per job.

**Maya:** Right. A serial encode's wall time equals its CPU time. Forty seven other servers can't help with the keynote, and nothing is saved part way, so a crash throws everything away. Fourth, no isolation. A server that takes a six hour encode is gone for six hours, and short clips queue behind it.

## The fix: answer now, encode later
<!-- show: points -->
- POST stores the upload and answers 202 Accepted with a job ID
- The app polls the job, or gets a signed callback
- An idempotency key per upload: a resubmit returns the same job
- Zero load balancer timeouts, zero duplicate encodes
**Maya:** The first part is async request reply. The POST stores the upload and answers two oh two Accepted with a job ID. The app polls the job's status, or the server sends a signed callback through webhook delivery. No request is held for the encode.

**Arjun:** But what if the two oh two itself gets lost and the app retries?

**Maya:** That's the idempotency key. The app generates one per upload before the first attempt and sends it on every retry. The server stores key to job ID, and a resubmit returns the same job. In the demo, ten per cent of two oh twos were lost, the app resubmitted twelve times, and not one second encode started.

## The fix: split, process, merge
<!-- show: points -->
- Cut each video into 4-second chunks on one shared queue
- Competing consumers: every worker takes chunks
- Leases requeue a dead worker's chunk; finished chunks are checkpointed
- Backup copies of slow chunks; merge in order as chunks complete
**Maya:** The second part is split, process, merge, with competing consumers. Cut each video into four second chunks and let every worker take chunks from one queue. The keynote's six hours of work now runs on forty eight workers at once.

**Arjun:** And when a worker dies mid chunk?

**Maya:** Its chunk has a thirty second lease. When the lease expires, the chunk is requeued. Every finished chunk is checkpointed, so a crash redoes only chunks that were in flight. And once the queue is empty, backup copies of the slowest chunks run on idle workers, so one straggler doesn't set the video's finish time. Chunks are merged in order as they complete, adding well under a second.

## What the Go demo does
<!-- show: points -->
- 80 uploads over three hours, 48 workers in both versions
- Same six worker crashes, plus the keynote's machine at five sixths
- Fixed: split process merge Simulate, with Stop At and Resume
- Real async request reply server and client over loopback HTTP
**Arjun:** How does the repo show this end to end?

**Maya:** Eighty seeded uploads over three hours: a two hour keynote first, then mostly short clips, some medium videos, and a few long streams. Both versions get forty eight workers and the same six worker crashes, plus a crash on whatever runs the keynote, five sixths of the way through.

**Arjun:** And the fixed side is real code?

**Maya:** Yes. Each video runs through the split process merge Simulate function. The keynote runs to the crash with Stop At, then again with Resume set to the checkpoint. Then every upload goes through the real async request reply server and client over loopback HTTP, on a simulated clock, with polling backoff and a signed callback.

## Results and costs
<!-- show: points -->
- Time to ready p95: 6 hours broken, 23 minutes fixed
- Keynote: 12 minutes, against an ideal of 8
- Keynote crash: 6 minutes lost instead of 5 hours
- 105 hours of worker time for 83 hours of encoding
**Arjun:** How big is the difference?

**Maya:** Broken started three hundred and twenty encodes for eighty uploads, and its p95 time to ready was six hours. Fixed started exactly eighty, with a p95 of twenty three minutes. The keynote took twelve minutes, including a two minute coordinator restart, and its crash lost six minutes instead of five hours: one thousand four hundred and ninety eight of eighteen hundred chunks were already checkpointed.

**Arjun:** What does chunking cost us?

**Maya:** Each twelve second chunk carries two seconds of overhead, about seventeen per cent, plus a small merge. So fixed spends a hundred and five hours of worker time on eighty three hours of encoding. Speculation adds about three per cent, but cuts p95 from thirty one minutes to twenty three. Polling clients also pay up to two minutes of latency, which callbacks avoid.

## What to remember
<!-- show: points -->
- Never hold long work behind a synchronous request
- Make submissions idempotent with a client-generated key
- Split big jobs into chunks many workers can share
- Checkpoint chunks and requeue on lease expiry
**Arjun:** Why not just raise the load balancer timeout to eight hours?

**Maya:** Then every upload holds a connection and a handler for hours, a deploy kills all of them, and mobile networks drop long requests anyway. The client still can't ask is it done, so it still retries. Also keep job state and checkpoints in a database, so a new coordinator can resume. And in production, interleave chunks from many jobs, so short clips don't wait a median of nine minutes behind whole jobs.

**Arjun:** Take a ticket, never duplicate, split the work, and save every square.

**Maya:** That's it. The main page links to async request reply, idempotency key, split process merge and competing consumers in Go.
