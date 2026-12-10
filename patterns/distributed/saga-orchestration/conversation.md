# Saga (Orchestration)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the orchestrated saga pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, I'm building trip booking. One request reserves a flight, reserves a hotel and charges the card. Three services, three databases. Last week the card was declined and we left a hotel room reserved for nobody. How do I stop that?

**Maya:** That's a textbook saga. You can't wrap three databases in one transaction, so you model the booking as a sequence of local transactions. Each one has a compensating action that semantically undoes it: cancel the reservation, refund the payment.

**Arjun:** Why not just use two-phase commit across all three?

**Maya:** Because it holds locks across services while it waits for everyone to vote, which is slow, and it blocks when a participant fails. A saga gives up isolation in exchange for never holding those locks.

## How orchestration works
<!-- show: diagram 1 -->
**Maya:** In the orchestration style, one component holds the clipboard. This diagram shows it. The orchestrator tells the flight service to reserve, gets ok. Tells the hotel to reserve, gets ok. Then tells payment to charge, and payment says declined.

**Arjun:** And then it has to clean up.

**Maya:** Right, and look at the order. The note says step three failed, so compensate two, then one. It cancels the hotel first, then the flight. Always in reverse order of how the work was done, like unwinding a stack. When both cancellations succeed, the saga's status is compensated.

**Arjun:** Why reverse? Does it matter if I cancel the flight first?

**Maya:** Often later steps depend on earlier ones, so undoing them last to first keeps every intermediate state one that could have existed on the way forward. It's also simply easier to reason about.

**Arjun:** And the payment step has no compensation at all in this picture?

**Maya:** Correct, because it failed. You only compensate steps that completed. The step that failed did nothing, or should have done nothing, so there's nothing to undo. That's also why the orchestrator counts how many steps succeeded before it starts walking back.

## Compensations are the hard part
<!-- show: points -->
- Compensations must be idempotent
- Compensations must eventually succeed
- Actions you can't undo, like emails, go after the pivot step
- Put the step most likely to fail first
**Arjun:** What if the cancel itself fails? The hotel service is down.

**Maya:** That's the real design problem. Compensations must be idempotent, so retrying them is safe, and they must eventually succeed. The orchestrator retries them, and if they still fail, a human or a repair job has to finish the work.

**Arjun:** And things that can't be undone at all? Like a confirmation email?

**Maya:** Put them last, after the pivot step, the point after which the saga can no longer fail. Once the card is charged, sending the email is safe. Also reorder steps so the one most likely to fail goes first. If payment declines often, charging first means less to undo.

## What the Go demo does
<!-- show: points -->
- A saga is a list of Steps: name, action, optional compensate
- Orchestrator Run executes actions in order and logs each event
- On failure it compensates completed steps in reverse
- Each compensation is retried, three times by default
**Arjun:** Show me how the repo builds this.

**Maya:** A saga is a list of Step values. Each Step has a Name, an Action, and an optional Compensate function. Orchestrator dot Run takes a context and the steps, runs the actions in order, and records an Event for every outcome.

**Arjun:** What happens on the first failure?

**Maya:** It stops, then walks back through the completed steps and calls Compensate on each. Each compensation is retried Compensation Attempts times, three by default. The Result carries the final Status, the step that failed, and the full log.

**Arjun:** And the example?

**Maya:** It books a trip with four steps: reserve flight, reserve hotel, charge card, send confirmation. When the card is declined on step three, you see the hotel cancelled, then the flight. The confirmation email never goes out because it comes after the pivot.

## Cancellation and stuck compensations
<!-- show: points -->
- Compensations run with a context that ignores cancellation
- The caller timing out must not stop the undo
- A compensation that keeps failing ends in Compensation Failed
- The orchestrator still undoes the rest, then reports joined errors
**Arjun:** What if my HTTP request times out halfway? The context gets cancelled.

**Maya:** Good catch. If the context is cancelled between steps, Run treats that as a failure and compensates. But the compensations themselves run under context dot Without Cancel. The caller giving up must never prevent undoing work that was already done.

**Arjun:** And if one compensation keeps failing even after retries?

**Maya:** The run ends with Compensation Failed, but it doesn't stop there. It keeps undoing the remaining steps, then returns all the errors joined together, so an operator or a repair job knows exactly what's left.

## Trade-offs
<!-- show: points -->
- No isolation: others can see a hotel reserved but unpaid
- The orchestrator couples to every participant
- The whole flow is readable and testable in one place
- Production needs durable state after every step
**Arjun:** What's the downside compared to choreography?

**Maya:** The orchestrator is a single point of logic. That's great for reading and debugging, because the whole flow lives in one place. But it couples the orchestrator to every participant.

**Arjun:** And the isolation issue you mentioned?

**Maya:** Between steps, other requests can see the hotel reserved but not yet paid. You handle that with semantic locks, like a pending state, with commutative updates, or by reordering steps. Also, this demo keeps its log in memory. A real orchestrator persists state after every step, or uses a workflow engine, so it can resume after a crash. It also calls services with timeouts and idempotency keys.

## When to use it
<!-- show: points -->
- Use it for multi-step processes with clear compensations
- Order fulfilment, travel booking, onboarding
- Prefer choreography for a few loosely coupled services
- Prefer one database transaction if the data fits in one database
**Arjun:** So when is orchestration the right call?

**Maya:** When a business process has several steps with clear compensations, and you want the flow visible and testable in one place. Order fulfilment, travel booking, onboarding. Temporal, Cadence, AWS Step Functions, Netflix Conductor and Camunda all support this style.

**Arjun:** And when shouldn't I use a saga at all?

**Maya:** If the data can live in one database, use a single transaction. And avoid sagas when you truly need isolation, because they never give you that.

## What to remember
<!-- show: points -->
- A saga is local transactions plus compensations
- The orchestrator undoes completed steps in reverse order
- Compensations must be idempotent and run even after cancellation
- Persist saga state so it survives a crash
**Arjun:** Let me play it back. One orchestrator runs the steps in order. On failure, it compensates the completed steps last to first, retrying each, and even if my request times out.

**Maya:** Yes. Make compensations idempotent, put irreversible steps after the pivot, and put the riskiest step first.

**Arjun:** And in production, persist the state after every step or use a workflow engine.

**Maya:** Exactly. The related patterns on the main page, like the transactional outbox and retry with backoff, cover the pieces this demo leaves out.
