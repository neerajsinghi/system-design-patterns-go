# Batch vs Stream Processing

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between batch and stream processing. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, product wants a live dashboard of sales per hour, and the fraud team wants alerts within seconds. Today we run one Spark job every night. Do we throw that away and move everything to Flink?

**Maya:** Probably not. Batch and streaming answer different questions. A batch job reads a bounded input, computes, writes a result and exits. A stream processor runs forever over unbounded input, keeps state between events, and emits results as they happen. The real question is how fast the value of an answer decays.

## How a batch job runs
<!-- show: diagram 1 -->
**Maya:** Here is a nightly Spark job. A scheduler kicks it off, the driver plans the stages, and executor tasks read one day of input files, one task per split. Then a shuffle moves every row with the same key to the same task, the tasks aggregate, and the job overwrites its output partition and exits.

**Arjun:** What happens when an executor dies halfway?

**Maya:** The failed task is simply re-run on the same input. And notice something subtle: inside a run, late data does not exist. The input is fixed. A record that shows up late just lands in tomorrow's run, or in a re-run of today's. That is a big part of why batch is easy to reason about.

**Arjun:** And exactly-once comes for free, because you overwrite the whole partition every time.

**Maya:** Exactly. Re-running is the simplest form of correctness you will ever get.

## How a stream job runs
<!-- show: diagram 2 -->
**Maya:** Now Flink. The source reads a Kafka topic, assigns event timestamps and emits watermarks. A watermark says: event time has now reached this point. The keyed window operator keeps state per key and fires a window when the watermark passes its end. Then the sink commits transactionally.

**Arjun:** What are the dotted lines?

**Maya:** Checkpoints. Every so often the coordinator injects a barrier into the stream. When the barrier passes an operator, it snapshots its state to durable storage, along with the source offsets. Together they form a consistent cut. On failure, Flink restores the last completed checkpoint and rewinds the sources to the matching offsets.

**Arjun:** So the sink and the offsets have to agree, or I get duplicates.

**Maya:** Right. Flink's Kafka sink commits a Kafka transaction when the checkpoint completes, which is a two-phase commit. Otherwise the sink must be idempotent, an upsert by key.

## Kafka Streams as a library
<!-- show: diagram 3 -->
**Arjun:** Where does Kafka Streams fit? It is not a cluster, is it?

**Maya:** No, it is a library inside your own service. Look at the picture: each input partition becomes a task owned by one instance of your app. Instance A owns partition zero, instance B owns partition one. State lives in a local store, RocksDB by default, and every update is also written to a compacted changelog topic.

**Arjun:** So if instance A dies, B rebuilds A's state from that changelog.

**Maya:** Yes, which can take a while for large stores unless you keep standby replicas warm. With exactly once version two, consuming, updating state and producing happen in one Kafka transaction. The catch is that it only connects Kafka to Kafka, and it scales with the partition count of the input topic.

## Late data and watermarks
<!-- show: points -->
- Event time gives the same answer on every re-run
- A watermark is a heuristic, not a promise of completeness
- One idle partition can hold every window open
- Late events: drop, re-emit corrected results, or side output
**Arjun:** Why not just use the operator's clock? It is simpler.

**Maya:** Processing time is fast and simple, but a re-run gives a different answer. Phones go offline, partitions lag, producers retry. Event time, the timestamp in the record, gives the same answer every time, at the cost of waiting. The watermark is usually the largest timestamp seen minus a bound.

**Arjun:** I have seen dashboards just freeze. Is that related?

**Maya:** Very likely. An operator with several inputs takes the minimum watermark, so one idle partition holds every window open. Mark idle sources so they are excluded, or emit watermarks from a time-based heartbeat. And events after the watermark still arrive, so you need a policy for them.

## Where each one sits
<!-- show: diagram 4 -->
**Maya:** This chart puts the engines on two axes. Left to right is freshness, from results hours later to results in milliseconds. Bottom to top is footprint, from a library in your app to a dedicated cluster. The positions are qualitative, not measurements.

**Arjun:** Spark batch is top left, Flink top right, Kafka Streams bottom right. Why is Spark Streaming in the middle?

**Maya:** Micro-batches. Spark schedules a small job per trigger, which adds a trigger interval of latency. Spark four point one added a real-time mode for stateless queries. Moving right buys freshness, but costs always-on resources and harder correctness. A streaming cluster is sized for peak and still runs at three in the morning.

## How to decide
<!-- show: diagram 5 -->
**Arjun:** So walk me through our two requests.

**Maya:** Start at the top. Bounded input, and hours-old results are fine? Reports, training sets, backfills: Spark batch. If not, are seconds to minutes acceptable? If your team already runs Spark, use Structured Streaming. Otherwise Flink.

**Arjun:** And the fraud alerts need milliseconds.

**Maya:** Then ask if the logic is stateless, one event at a time. If yes, you need neither, just a plain consumer. If it needs state and it is Kafka in and Kafka out inside an existing service, Kafka Streams. Otherwise Flink. Fraud checks with large keyed state usually land on Flink.

**Arjun:** Should we keep the nightly job and add streaming beside it? That sounds like Lambda.

**Maya:** It is Lambda in miniature, and that is fine if you say why. The risk is two code bases drifting apart. Kappa keeps one streaming job and replays the log to reprocess, but it needs long retention and a job fast enough to catch up.

## What to remember
<!-- show: points -->
- Batch: bounded input, simple, cheap, results as old as the schedule
- Streaming: always on, stateful, needs watermarks and checkpoints
- Exactly-once is inside the engine; sinks must be transactional or idempotent
- Ask what a minute of staleness is worth before paying for milliseconds
**Arjun:** One last myth to kill. Streaming makes batch obsolete, right?

**Maya:** No. Training sets, large historical joins, regulatory reports and backfills are still cheaper and simpler as batch. Most streaming platforms run batch jobs alongside. And remember that exactly-once means consistent state inside the engine, not no duplicates anywhere.

**Arjun:** So: how old can the answer be, and who pays for freshness.

**Maya:** That is the question. The patterns on the main page, like windowed stream aggregation and the idempotent consumer, show each piece in Go.
