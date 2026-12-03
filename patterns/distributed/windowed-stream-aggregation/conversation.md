# Windowed Stream Aggregation

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the windowed stream aggregation pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, our surge pricing went crazy during the rain last evening. We compute ride requests versus available drivers per geocell per minute. Downtown showed almost three times surge for one minute, but ops says real demand was nowhere near that. What happened?

**Maya:** I'd bet you're grouping events by arrival time. In the rain, phones in tunnels and crowded areas buffer events and deliver them seconds or minutes late. A request made at eighteen oh eight that arrives at eighteen oh nine forty gets counted in the wrong minute.

**Arjun:** So one minute looks quiet and the next looks busy.

**Maya:** Exactly. And the error is worst precisely when it matters: bad weather makes demand spike and degrades the network at the same time.

## Why the obvious fixes fail
<!-- show: points -->
- Grouping by arrival time puts events in the wrong minute
- Waiting for every event is impossible: the stream never ends
- Storing every event and recomputing is too expensive
- Instead: aggregate by event time, incrementally, with a watermark
**Arjun:** Then let's wait until all the events for eighteen oh eight have arrived.

**Maya:** You can't know when that is. The stream never ends, and there's no moment when the last eighteen oh eight event is guaranteed to be in.

**Arjun:** What about storing everything and recomputing whenever a late event shows up?

**Maya:** Millions of pings a minute across a city can't be rescanned for every price update. The answer is to aggregate by event time, the timestamp the phone stamped, keep only a running total per window, and use a watermark to decide when a window is done enough to announce.

## Windows and the watermark
<!-- show: points -->
- Tumbling windows don't overlap; sliding windows do
- Five-minute windows sliding by one: each event is in five
- Each window keeps one accumulator, never raw events
- Watermark: newest event time seen, minus a fixed delay
**Arjun:** What exactly is a window here?

**Maya:** A time range keyed by geocell. Tumbling windows have size equal to slide, so they don't overlap. A sliding window of five minutes with a one-minute slide overlaps, so each event lands in five windows. Windows are half open: the start is included, the end is not.

**Arjun:** And the watermark?

**Maya:** It's the pipeline's claim that event time has reached some point. Here it's the largest event time seen, minus a fixed watermark delay. It never goes backwards. When it passes a window's end, that window emits its result.

## Following one event
<!-- show: diagram 1 -->
**Maya:** This diagram follows one event. Phones send requests and driver pings, stamped on the device, and they arrive late and out of order. Each one is assigned to windows by its event time and geocell. Then we ask: what state is that window in?

**Arjun:** Walk me through the three branches.

**Maya:** If the window is still open, we fold the event into its accumulator. If it already emitted, but the watermark is still before the end plus allowed lateness, we fold it in and re-emit with the revision number bumped by one. If the watermark is past end plus lateness, we drop the event and count it.

**Arjun:** And the bottom half?

**Maya:** After folding, the watermark advances. When it reaches a window's end, the result is emitted. When it reaches end plus lateness, the state is deleted. Both emitted and revised results feed the surge calculation: requests divided by drivers, clamped.

## Two different knobs
<!-- show: points -->
- Watermark delay: every first answer is later but more complete
- Allowed lateness: answer on time, then repair afterwards
- Lateness costs re-emissions and longer-lived state
- Consumers must treat a higher revision as an upsert
**Arjun:** The watermark delay and the allowed lateness sound like the same thing.

**Maya:** They're different knobs. The delay postpones every first answer to make it more complete. Lateness keeps answering on time and repairs answers afterwards, at the cost of re-emissions and state that lives longer.

**Arjun:** So downstream gets several answers for the same minute?

**Maya:** Yes, and that's the most common mistake. A higher revision of the same key and window replaces the earlier one. It's an upsert, not an extra count. If a consumer adds them up, it double counts.

## What the Go demo does
<!-- show: points -->
- New takes a window spec, a fold function and options
- Add folds an event and returns emissions and revisions
- Advance Watermark flushes idle or finished streams
- The example simulates a rain shower over three geocells
**Arjun:** What does the repo's code look like?

**Maya:** New takes a spec, either Tumbling or Sliding, a fold function, and options: With Watermark Delay and With Allowed Lateness. Add folds an event into every window that will still take it, then advances the watermark. It returns late re-emissions first, then windows the watermark just closed. Each Result carries the key, window, value, event count and revision. Advance Watermark moves it forward for an idle source.

**Arjun:** And the numbers from the example?

**Maya:** It simulates one thousand one hundred fifty seven events across three geocells with a rain shower. Processing time windows show downtown at two point eight times surge for eighteen oh eight. The truth was one point eight. Event time first emits three point oh from what had arrived, then eleven late updates bring it to one point eight.

## Tumbling versus sliding, and the limits
<!-- show: points -->
- Sliding caught the spike at 18:11; tumbling only at 18:15
- Tumbling boundaries split the shower and diluted it
- Sliding cost 19 emissions versus 3 for one cell
- One watermark for the whole stream is a simplification
**Arjun:** Which window type should we use for surge?

**Maya:** In the example, with five-minute windows on downtown, the sliding window first showed surge of one and a half or more at a watermark of about eighteen eleven, peaking at two point eight. The tumbling one only did at eighteen fifteen, peaking at one point seven, because its fixed boundaries split the shower. The price is nineteen emissions versus three.

**Arjun:** Anything the demo glosses over?

**Maya:** It uses one watermark for the whole stream. Real engines track one per partition and take the minimum, so one fast partition can't close windows early. A single device with a clock far in the future would drop everyone else's events, so production systems clamp those timestamps. And state here lives in memory, with no checkpoints.

## When not to use it
<!-- show: points -->
- Good for pricing, fraud, ad metrics and IoT rollups
- Use processing time when arrival time is what you mean
- Billing and ledgers need exact counts, not windows
- Small volumes: just store raw events and query them
**Arjun:** Where else does this apply?

**Maya:** Anywhere the time of the action matters: dynamic pricing, fraud detection per account, clicks per campaign per minute, IoT sensor rollups. Flink, Beam, Kafka Streams and Spark Structured Streaming all implement this model.

**Arjun:** And when is it the wrong tool?

**Maya:** When arrival time is what you mean, like server load per second. When every event must be counted exactly regardless of delay, like billing, where you write events durably and reconcile in batch. Or when volume is small enough to store raw events and query them directly.

## What to remember
<!-- show: points -->
- Window by event time, not arrival time
- The watermark decides when a window first emits
- Allowed lateness repairs answers with new revisions
- Treat revisions as upserts, and count dropped events
**Arjun:** Let me sum it up. Bucket by the phone's timestamp, keep one total per window, emit when the watermark passes the end, and re-emit for late events within the lateness bound.

**Maya:** Yes. Anything later is dropped and counted, and downstream must upsert by key and window.

**Arjun:** And pick the delay and lateness knobs deliberately, because they trade latency against completeness.

**Maya:** Exactly. The pub sub and materialized view pages, linked from the main page, show where the events come from and where the results land.
