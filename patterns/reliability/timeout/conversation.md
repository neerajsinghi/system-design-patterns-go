# Timeout and Deadline Propagation

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the timeout and deadline propagation pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Work nobody is waiting for
<!-- show: title -->
**Arjun:** Maya, during last week's traffic spike our gateway was timing out requests after one second, but the inventory service three hops down was pinned at full CPU for minutes afterwards. Every hop has a one second timeout. What was inventory even doing?

**Maya:** Work for requests nobody was waiting for any more. When the gateway gives up at one second, the orders service doesn't know. It still has its own one second timeout, and so does inventory. Deep services keep grinding on abandoned requests, and under load that wasted work is what tips the system over.

**Arjun:** So timeouts per hop aren't enough.

**Maya:** They're necessary but not sufficient. A call with no timeout at all can hang forever, holding a goroutine, a connection and memory. But fixed, independent timeouts don't add up to one coherent limit.

## One deadline for the whole chain
<!-- show: points -->
- Set one deadline at the edge and propagate it
- Each hop takes the remaining budget, minus a reserve, capped
- Fail fast when what's left is too small to be useful
- Across processes, the remaining time travels in a header
**Arjun:** What's the alternative?

**Maya:** Set one deadline at the edge and pass it down. Each hop computes its downstream timeout from the remaining budget, keeps a small reserve for its own work after the call returns, caps it at a maximum, and fails fast if what's left is too small to be useful.

**Arjun:** And between processes? A context doesn't cross the network.

**Maya:** The remaining time travels in a header. gRPC does this automatically with its grpc timeout header. Over plain HTTP, you add your own, like the X request timeout milliseconds header in this demo.

## Following one request
<!-- show: diagram 1 -->
**Maya:** Here's the sequence. The client sends a request with a two hundred millisecond deadline. The gateway forwards it to orders with a header saying two hundred milliseconds remain. Orders does thirty milliseconds of local work and keeps a twenty millisecond reserve, so it tells inventory it has one hundred and fifty.

**Arjun:** And inventory is slow.

**Maya:** Right. Its context expires at one hundred and fifty milliseconds, so it stops and returns deadline exceeded. Orders still has its twenty millisecond reserve, enough to turn that into a five oh four gateway timeout. The gateway passes the five oh four back before the client's own deadline.

**Arjun:** So the client gets a clean, fast error instead of hanging, and inventory stops the moment nobody needs the answer.

**Maya:** That's the whole point. Nothing works past the moment someone stops listening.

**Arjun:** Why does orders keep a reserve at all? Why not hand inventory the full remaining time?

**Maya:** Because orders still has work to do after inventory answers or fails: building the response, logging, turning an error into a proper status. If it handed over every millisecond, inventory's timeout and the gateway's would fire at the same instant, and orders would have no time left to reply cleanly.

## What the Go code does
<!-- show: points -->
- Hop Policy Budget: remaining minus reserve, capped, with a default
- Below the minimum it returns err insufficient budget
- With Hop turns the budget into a child context
- Run stops waiting even if the function ignores the context
**Arjun:** Walk me through the code.

**Maya:** The core is a pure function, Budget, on a type called Hop Policy. It takes the remaining time, subtracts the reserve, caps it at the maximum, uses a default when there's no incoming deadline, and returns err insufficient budget below the minimum. With Hop wraps that into a child context, and its cancel function is never nil, so deferring it is always safe.

**Arjun:** And Run?

**Maya:** Run returns as soon as the context is done, even if the function ignores it. Its result channel is buffered, so a misbehaving function's goroutine still exits when it finally returns instead of leaking. Format Remaining and From Header encode the budget in milliseconds, and ignore malformed, negative or absurd header values.

## The three demo runs
<!-- show: points -->
- Healthy: inventory needs twenty milliseconds, the gateway returns 200
- Slow inventory: it gets one hundred and fifty, needs five hundred
- Nearly spent: sixty milliseconds total, orders doesn't call inventory
- All three answer within the client's budget
**Arjun:** What does the example show?

**Maya:** Three runs. Healthy: two hundred milliseconds end to end, orders passes one hundred and fifty to inventory, inventory needs twenty, and the gateway returns two hundred OK. Slow inventory: it needs five hundred milliseconds, but its budget runs out at one hundred and fifty, and the gateway returns a five oh four in time.

**Arjun:** And the third?

**Maya:** The client allows only sixty milliseconds. Orders spends forty on local work, sees that under ten would remain for inventory, and doesn't call it at all. It fails fast. In all three runs, the client gets its answer inside its budget.

## The fine print
<!-- show: points -->
- Only durations cross the wire, so clock skew doesn't matter
- Network transit isn't subtracted, so budgets are slightly generous
- Run stops waiting, not working: only code that checks the context stops
- Retries must fit inside the same budget, not reset it
**Arjun:** Different servers have different clocks. Doesn't that break deadlines?

**Maya:** No, because only durations cross the wire, never absolute times. The catch is that network transit isn't subtracted, so downstream budgets are slightly generous. The bigger trap is Run. It stops waiting, not working. Only code that actually checks the context stops consuming resources.

**Arjun:** And retries?

**Maya:** Retries must fit inside the same budget. If each retry gets a fresh timeout, you've rebuilt the original problem. Three attempts of one second each, inside a one second deadline, means two of them are for nobody.

**Arjun:** What if a client sends a header claiming it has an hour?

**Maya:** The hop policy caps the budget at its maximum, and From Header ignores absurd values. The parent's own deadline still applies too. A header can only shorten your budget in practice, never stretch it past what you allow.

## Choosing the deadline
<!-- show: points -->
- The edge deadline is a product decision
- Too short: slow but valid requests fail
- Too long: overload lasts longer
- Background jobs need cancellation and heartbeats instead
**Arjun:** How do I pick the edge deadline?

**Maya:** It's a product decision, not just a technical one. Too short, and slow but valid requests fail. Too long, and during overload every request holds resources longer, so the overload lasts longer. Ask how long a user will actually wait for this page.

**Arjun:** Does this apply to everything?

**Maya:** Always set timeouts on network calls. Use deadline propagation on any multi-hop request path, like HTTP or gRPC microservices and fan-out queries. For long-running background jobs, tight deadlines are wrong. Use cancellation and heartbeats instead.

## What to remember
<!-- show: points -->
- Every network call needs a timeout
- Set one deadline at the edge and pass the remainder down
- Keep a reserve per hop and fail fast when the budget is tiny
- Retries spend the same budget; they never reset it
**Arjun:** So: one deadline at the edge, each hop takes what's left minus a reserve, and nobody starts work they can't finish in time.

**Maya:** That's it. And timeouts are what make the rest work. They're the failures that trip a circuit breaker, and load shedding can drop requests whose deadline is already hopeless before doing any work at all.
