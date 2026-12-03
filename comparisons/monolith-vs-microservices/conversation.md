# Monolith vs Modular Monolith vs Microservices

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between a monolith, a modular monolith and microservices. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, our monolith has five teams in it now. Releases get blocked every week because someone's half-finished change broke billing. The plan on the table is to break everything into microservices this quarter. Good idea?

**Maya:** Maybe eventually, but probably not as a big bang. There are three options, not two: a monolith, a modular monolith, and microservices. The structure should follow your team boundaries, and most products should earn their way from the first to the third, not jump there.

## The plain monolith
<!-- show: diagram 1 -->
**Maya:** Here is where you are today. Users hit a load balancer, which spreads traffic over identical copies of one app. Both copies talk to one database, and any code can join any table.

**Arjun:** That sounds like the problem. Everything touches everything.

**Maya:** It is also why early development is fast. One deploy, function calls instead of network calls, local transactions. And it scales further than people think, by running more copies. What usually stops a monolith first is the team's ability to work in one codebase, not the runtime.

## The modular monolith
<!-- show: diagram 2 -->
**Maya:** Now look at the middle option. Still one deployable app, but the code is split into modules: orders, billing, catalogue. Orders can only call billing through its public interface. And there is a boundary check in CI that rejects any change reaching into another module's internals.

**Arjun:** Isn't that just a monolith with folders?

**Maya:** The difference is enforcement. Each module owns its own schema, even inside one database, and the tooling checks references on every pull request. Shopify described this for its main Rails app, with a tool called Packwerk. You keep local transactions and one deploy, but get most of the code ownership benefit.

**Arjun:** But we still release together.

**Maya:** Yes. That is the one thing it does not fix. But it is a great rehearsal. If you cannot keep billing behind a clean interface inside one process, splitting it across the network will only make the tangle slower and harder to debug.

## Microservices
<!-- show: diagram 3 -->
**Maya:** Here each service is deployed, scaled and owned by one team, and it is the only thing allowed to touch its database. An API gateway sits in front. Orders calls billing synchronously, and publishes an order placed event to a broker, which notifications consumes.

**Arjun:** So every arrow is a network hop.

**Maya:** Exactly. Every call needs a timeout, a retry policy and a plan for when the other side is down. A function call returns or throws. A network call can time out with the work half done, succeed twice after a retry, or arrive after a newer one. And without a shared database, you lose joins and transactions, so you need sagas, an outbox and read models.

## The trap in the corner
<!-- show: diagram 4 -->
**Maya:** This chart puts deploy independence left to right and operating cost bottom to top. Monolith and modular monolith are bottom left: cheap, but coupled. Microservices are top right: independence, paid for in operations.

**Arjun:** What is the distributed monolith doing top left?

**Maya:** That is the trap. Services that share a database or must release in lockstep. You pay all the network costs and gain no independence. If a change needs three services released in a set order, you are there. Coarse services split along real team boundaries often sit in a reasonable middle.

## Data and cost per hop
<!-- show: points -->
- A shared database is the strongest coupling there is
- Cross-service queries need scatter-gather or read models
- Distributed costs are permanent, not a one-off migration expense
- Prime Video cut one workload's cost by over 90 per cent by merging
**Arjun:** Can we split the services first and the database later?

**Maya:** That is the most common mistake. If two services read and write the same tables, neither can change its schema alone, and independent deploys are a fiction. Data ownership is the part you cannot skip. A modular monolith with schema per module is a good rehearsal for it.

**Arjun:** And cost? Smaller services, cheaper scaling, right?

**Maya:** Sometimes. A hot component can scale alone. But Prime Video's video quality monitoring team moved one service from distributed serverless parts into a single process and cut infrastructure cost by over ninety per cent, because passing data in memory was far cheaper. That was one workload, but splitting has a cost per hop.

## How to decide
<!-- show: diagram 5 -->
**Arjun:** So walk me through our case.

**Maya:** Start at the top. One small team? Monolith, with tidy modules. You have five. Are teams blocked by a shared release? You said yes. Next: do you have a platform for CI and CD, tracing and on-call? If not, modular monolith first, and build the platform.

**Arjun:** We have decent CI but almost no tracing.

**Maya:** Then not yet. And the last question: clear domain boundaries with separate data? If you cannot answer yes, stay modular and find the seams. Only then extract microservices, one at a time.

## Migrating safely
<!-- show: points -->
- Strangler fig: a routing facade, one capability at a time
- Move traffic by percentage with instant rollback
- Carve a clean module with its own tables before extracting it
- Big-bang rewrites remain the riskiest option
**Arjun:** When we do extract billing, how do we avoid a weekend of downtime?

**Maya:** Use the strangler fig. Put a routing facade in front, rebuild one capability, move its traffic over by percentage with sticky routing and instant rollback, then delete the old path. Do the hard part inside the monolith first: a billing module with a clean interface and its own tables. Then extraction is a deployment change, not a redesign.

**Arjun:** And the data move?

**Maya:** That is the hardest part. An outbox or change data capture keeps old and new stores in step.

## What to remember
<!-- show: points -->
- Structure follows team boundaries, by business capability
- Modular monolith fixes ownership; microservices fix release coupling
- Never share a database between services
- Earn your way to microservices, one extraction at a time
**Arjun:** Last question. Won't microservices at least make us more reliable?

**Maya:** They isolate some failures, but add new ones. Without timeouts and bulkheads, one slow service can cascade through the rest. And merging back is fine too, when services always deploy together or chatty calls dominate latency.

**Arjun:** So this quarter: enforce module boundaries and build tracing. Extract later.

**Maya:** That is the plan. The patterns on the main page, like strangler fig, saga and transactional outbox, show each piece in Go.
