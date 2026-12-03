# Split-Process-Merge

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the split-process-merge pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, our video encoder is killing us. A two-hour upload takes about six hours of CPU to encode into every resolution. Last night the VM got pre-empted at ninety five per cent, and the retry started from zero. Can I just give it a bigger machine?

**Maya:** A bigger machine helps a bit, but one process has three problems. It's slow, because wall time equals CPU time. Failure is expensive: a crash at ninety five per cent throws away five and a half hours. And it's all or nothing. You can't see progress, resume, or stop at a deadline with partial work saved.

**Arjun:** So what's the alternative?

**Maya:** Cut the job into many small independent chunks, process them in parallel, and stitch the results back together in order. Split, process, merge.

## The whole pipeline
<!-- show: diagram 1 -->
**Maya:** Here's the shape. The two-hour upload is split into eighteen hundred chunks of four seconds each. One task per chunk goes onto a chunk queue, and N workers compete for them.

**Arjun:** And the coordinator in the middle?

**Maya:** Every worker sends its result to the coordinator. Follow its arrows. If a chunk failed, it's requeued. If the queue is empty, it can queue a backup copy of the slowest chunk. Every accepted result is written to the checkpoint. And once chunks zero through k are all done, they flow into the ordered merge, which produces the output.

**Arjun:** Why does the merge care about order? Results come back in any order.

**Maya:** Exactly why. Results arrive in any order, so you slot them by index. The merge needs every chunk in index order, so it can either wait for all of them at the end, or stream: as soon as the contiguous prefix is complete, merge it.

## Splitting the right way
<!-- show: points -->
- Fixed cuts are simplest: four-second segments
- For video, cut at keyframes so each chunk decodes alone
- Keyframe cuts give uneven chunk lengths
- Smaller chunks: better balance, more overhead
**Arjun:** Can I just cut the file every four seconds?

**Maya:** Fixed cuts are the simplest. But for video, cutting at keyframes is better. Each chunk then starts with a full frame and decodes without the previous chunk. The price is uneven chunk lengths. If you cut somewhere that isn't a real cut point, the output glitches.

**Arjun:** And how big should chunks be?

**Maya:** It's a balance. Smaller chunks mean better load balance, smaller stragglers and cheaper retries. But each chunk has overhead, and the merge has more pieces to join. If one chunk only takes a few seconds, the coordination can cost more than the parallelism saves.

## Failures, checkpoints and deadlines
<!-- show: points -->
- A failed chunk is retried on its own, up to a limit
- Past the limit, fail the job or dead-letter the chunk
- Every finished chunk is checkpointed durably
- A restart runs only the unfinished chunks
**Arjun:** So last night's pre-emption, what would it cost now?

**Maya:** One chunk, not the job. A failed chunk goes back on the queue by itself, up to a maximum number of attempts. Past that, the job fails with that chunk's error, or the chunk goes to a dead-letter queue for a human.

**Arjun:** And if the whole coordinator crashes?

**Maya:** That's what the checkpoint is for. Every finished chunk is recorded durably. A crashed or cancelled job restarts by loading the checkpoint and running only the unfinished chunks. Same with a job deadline: it stops handing out work, cancels in-flight attempts, and whatever finished stays saved.

## Stragglers and backups
<!-- show: points -->
- With many workers, the slowest chunk sets the finish time
- When the queue is empty, idle workers run backup copies
- First result wins; the loser is cancelled and ignored
- Backups need idempotent output
**Arjun:** With sixty four workers, does it finish sixty four times faster?

**Maya:** Not quite. With many workers, the job finishes when its slowest chunk does. One slow machine holds everything up. So once the queue is empty, idle workers start backup copies of the longest-running chunks. MapReduce called these backup tasks.

**Arjun:** Then I get two results for one chunk?

**Maya:** The first result wins. The loser is cancelled, and any result it sends later is ignored, so there is exactly one result per chunk. In the repo's simulation, backups cut sixty four workers from thirteen minutes five seconds to nine minutes forty nine seconds.

## What the Go demo does
<!-- show: points -->
- Split Fixed and Split At Keyframes return a list of chunks
- Run drives real goroutines with a single coordinator
- Failures go to the front of the queue; three attempts by default
- Simulate replays the same scheduler in simulated time
**Arjun:** How does the code look?

**Maya:** Split Fixed and Split At Keyframes return chunks with an index, a start and an end. Then Run takes a context, the chunks, a process function, and a Config. It starts the workers and a single coordinator goroutine. Only the coordinator touches the scheduler, so it needs no lock.

**Arjun:** Anything clever in the retry logic?

**Maya:** A failure requeues the chunk at the front of the queue, because it's blocking the merge prefix. After three failures by default, Run returns a Chunk Error. With Speculate on, idle workers get backups. On Merge is called strictly in index order. And there's Simulate, a deterministic discrete-event simulation that drives the same scheduler, so the example prints the same numbers every run.

## Trade-offs
<!-- show: points -->
- Six hours serial drops to thirteen minutes on 64 workers
- On one worker, chunking is slower: 7 hours 22 versus 6 hours
- The serial merge caps the speedup
- Encoding chunks separately costs some quality at the edges
**Arjun:** So what does all this buy us in numbers?

**Maya:** In the example, six hours serial drops to about thirteen minutes on sixty four workers. But on one worker, the chunked job is slower than serial, seven hours twenty two versus six hours, because of per-chunk overhead. And the merge is serial and needs every chunk, so it caps the speedup.

**Arjun:** Any hidden costs?

**Maya:** Backups burn extra work on chunks that were never slow. A backup helps with a slow machine, not with a chunk that's inherently expensive, like a complex scene. Splitting that smaller helps instead. And encoding chunks independently costs quality at the boundaries, because rate control restarts per chunk.

## When not to use it
<!-- show: points -->
- Good fits: transcoding, ETL over partitions, batch inference
- Also rendering, test sharding and multipart uploads
- Skip it when chunks depend on each other
- Skip it when the merge costs as much as the work
**Arjun:** Where else does this show up?

**Maya:** YouTube and Netflix encode uploads this way. MapReduce, Hadoop and Spark split input and run speculative tasks. S3 multipart upload has the same shape: parts sent in parallel, retried individually, combined in part number order.

**Arjun:** And when is it the wrong tool?

**Maya:** When chunks depend on each other's results, so the work is a chain rather than a set. When the merge is as expensive as the work. Or when the job is already short.

## What to remember
<!-- show: points -->
- Split into independent chunks at real cut points
- Retry per chunk and checkpoint every result
- Merge strictly by index, ideally streamed
- Back up stragglers once the queue is empty
**Arjun:** Let me sum it up. Cut at real boundaries, fan out to a queue, retry each chunk on its own, checkpoint everything, and merge by index.

**Maya:** And once the queue drains, back up the stragglers, keeping exactly one result per chunk.

**Arjun:** And pick a chunk size that balances overhead against tail latency.

**Maya:** That's it. Competing consumers and the dead-letter queue, linked from the main page, cover the queue side in more depth.
