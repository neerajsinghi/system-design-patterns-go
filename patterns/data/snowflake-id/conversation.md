# Snowflake IDs

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the Snowflake ID pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Who hands out the IDs?
<!-- show: title -->
**Arjun:** Maya, our chat service gets message IDs from a database sequence. Every insert on every server makes a round trip to one place, and when that database had an outage last week, nobody could send a message at all.

**Maya:** That's the problem with a central counter. Perfect order, but it caps throughput, adds latency, and it's a single point of failure.

**Arjun:** So switch to random UUIDs? No coordination needed.

**Maya:** UUID version four is a hundred and twenty-eight random bits. Each insert lands on a random page of the primary key B-tree, so you get page splits and poor cache locality, and the ID says nothing about when the row was created. You want something unique, sixty-four bits, and roughly sorted by time. That's a Snowflake ID.

## Sixty-four bits, three fields
<!-- show: points -->
- Sign bit zero, so the ID is always a positive integer
- Forty-one bits of milliseconds since a custom epoch
- Ten bits of node ID: up to one thousand and twenty-four nodes
- Twelve bits of sequence: four thousand and ninety-six IDs per millisecond
**Maya:** You split a sixty-four bit integer into fields that make collisions impossible by construction. The timestamp goes in the high bits, so IDs sort by creation time and new rows append to the right edge of the index. Then a node ID, unique per generator. Then a sequence that resets every millisecond.

**Arjun:** Two machines in the same millisecond can't collide because their node bits differ.

**Maya:** Exactly. The only coordination is handing each generator a distinct node ID, once, at start-up. After that, generating an ID is a local lock and a clock read.

**Arjun:** And forty-one bits of milliseconds lasts how long?

**Maya:** About sixty-nine point seven years. That's why the epoch is a recent custom date. A nineteen seventy epoch would already run out in twenty thirty-nine. With the repo's default of January twenty twenty-four, IDs last until twenty ninety-three.

## The generator's decision tree
<!-- show: diagram 1 -->
**Maya:** This flowchart is what Next does on every call. First: is now earlier than the last millisecond we used? If it's behind by more than the tolerance, return the clock moved backwards error. If it's within tolerance, keep polling the clock until it catches up.

**Arjun:** And in the normal case?

**Maya:** If now is a new millisecond, the sequence resets to zero. If it's the same millisecond, check whether incrementing would pass four thousand and ninety-five. If not, increment. If yes, that's overflow, so poll the clock until the next millisecond and reset to zero. Finally, assemble the ID: milliseconds shifted left twenty-two bits, node shifted twelve, then the sequence.

## Clocks going backwards
<!-- show: points -->
- Reusing an old timestamp could repeat an issued ID
- Small regressions are waited out, ten milliseconds by default
- Big regressions are refused with an error
- Borrowing from the future stays available but loses real time
**Arjun:** Why is a backwards clock such a big deal?

**Maya:** If the generator reused an old timestamp, it could produce an ID it already issued. Twitter's original Snowflake refused to generate until the clock caught up: never a duplicate, but the node is unavailable for the length of the step. The alternative is to keep using the last timestamp and borrow from the future. Always available, but the IDs drift from real time.

**Arjun:** What does the repo choose?

**Maya:** It refuses, like Twitter, but first waits out steps up to a tolerance, ten milliseconds by default. Small time sync slews of a few milliseconds are common, and waiting is cheaper than surfacing errors.

## What the Go demo does
<!-- show: points -->
- Four nodes, fifty thousand IDs each, zero collisions
- A burst of ten thousand IDs spills over three milliseconds
- A four millisecond step is waited out, a two second step refused
- A central counter fails four thousand IDs during its outage
**Maya:** The example runs four Generators producing fifty thousand IDs each at the same time. Two hundred thousand IDs, zero collisions, and every millisecond had IDs from all four nodes. Then a burst of ten thousand IDs from one node splits into four thousand and ninety-six, four thousand and ninety-six, and eighteen hundred and eight, across three milliseconds, with two overflow waits.

**Arjun:** And the clock tests?

**Maya:** A four millisecond backward step is waited out, and the next ID is still later than the previous one. A two second step, like a restored VM, is refused. Finally, with the shared service down for a third of the run, a central counter fails four thousand IDs. Snowflake needs just four start-up calls and fails none.

## Ordering is only as good as your clocks
<!-- show: points -->
- Equal clocks: disorder only inside one millisecond
- Skewed clocks: ordered only to within the skew spread
- Two nodes sharing a node ID will collide
- Restarts after a clock jump can repeat IDs
**Arjun:** So I can sort messages across servers by ID?

**Maya:** Roughly. With equal clocks, events only sort out of order within one millisecond, where node bits decide. With skews of up to five milliseconds, the worst disorder in the demo is four and a half milliseconds. An ID is never better ordered than your clocks. And it says nothing about causality; that's what logical clocks are for.

**Arjun:** What else bites people?

**Maya:** Two nodes sharing a node ID will collide, guaranteed. And the generator keeps its last timestamp only in memory, so a restart after a backwards clock jump can repeat IDs. Production systems persist the last timestamp, wait out the maximum skew on start-up, or lease a fresh node ID from ZooKeeper or etcd.

## When not to use it
<!-- show: points -->
- Gap-free numbering like invoices needs a single sequence
- IDs leak creation time and rough volume
- UUID version seven or ULID: time ordered, no node IDs, twice the size
**Arjun:** Could I use it for invoice numbers?

**Maya:** No. If you need gap-free or strictly ordered numbering, use a single sequence and accept the bottleneck. And Snowflake IDs leak creation time and rough volume, so if clients shouldn't see that, expose a random ID externally.

**Arjun:** And if I don't want to manage node IDs?

**Maya:** Then UUID version seven or ULID: a millisecond timestamp plus random bits. They sort by time with no node IDs, at twice the size. Discord, Twitter and Instagram all use the Snowflake style; Instagram even puts a logical shard ID in place of the machine, so you can find a row's shard from its ID alone. Twitter's API also added a string form of the ID, because JavaScript can't hold sixty-four bit integers exactly.

## What to remember
<!-- show: points -->
- Timestamp, node ID, sequence in one sixty-four bit integer
- Unique node IDs are the only coordination
- Wait on overflow, wait or refuse on clock regression
- Order across nodes is only as good as clock sync
**Arjun:** Let me sum up. Time in the high bits, then node, then sequence. Hand out node IDs once and never share them. Wait when the sequence runs out, wait out small clock regressions and refuse big ones. And remember cross-node order is only as good as the clocks.

**Maya:** Exactly. Sharding and idempotency keys, linked on the main page, are where these IDs earn their keep.
