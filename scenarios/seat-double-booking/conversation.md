# Scenario: The Ticketing Site Sells the Same Seat Twice

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the seat double booking scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## Three kinds of complaint, zero errors
<!-- show: title -->
**Arjun:** Maya, tickets for a big show went on sale and within an hour support was full of three kinds of complaint. Two people with paid, valid tickets for the same seat. People saying the map showed almost nothing left, yet there were empty seats on the night. And customers charged twice, with two confirmation emails. But no errors were logged. Every request returned success.

**Maya:** That's typical of concurrency bugs. Nothing fails, the system just does the wrong thing confidently. Three complaints usually means three separate causes, so let's take them one at a time.

## Where the duplicates cluster
<!-- show: points -->
- More tickets issued than seats sold
- Duplicates cluster in the front rows, in the first minutes
- Seats stay unavailable all sale, but nobody paid for them
- Double charges match webhooks delivered twice
**Arjun:** Where do I start?

**Maya:** Look at where the duplicate tickets cluster. They're in the front rows and in the first minutes of the sale, exactly when many people click the same seats at the same moment. That's a race.

**Arjun:** And the seats shown as taken that nobody bought?

**Maya:** Something locked them and never let go. And the double charges line up exactly with customers whose payment webhook was delivered twice. So we have a race, a leak and a retry problem.

## Root cause: check, then act
<!-- show: points -->
- Read the seat, and if it's free, mark it locked: two statements
- Several shoppers read before anyone writes, so all see it free
- Payment writes booked unconditionally: last write wins
**Maya:** Selecting a seat runs read the seat, and if it's free, mark it locked, as two separate statements. When several shoppers read the seat before any of them writes, they all see it free and they all lock it.

**Arjun:** But only one of them would pay first. Wouldn't the second payment fail?

**Maya:** No. When their payments arrive, the service writes booked unconditionally. So every one of them gets a ticket, and the last write decides who the database thinks owns the seat. That's the classic check then act race.

## Root causes: locks that never expire, and a retried webhook
<!-- show: points -->
- A lock is cleared only by a successful payment
- Close the tab at checkout and the seat is gone for the whole event
- The gateway retries a webhook when it doesn't see a 200 in time
- The handler captures and issues a ticket on every delivery
**Arjun:** And the empty seats?

**Maya:** The lock is only cleared by a successful payment. A shopper who closes the tab at checkout keeps that seat off sale for the rest of the event. In the demo, twelve seats were stuck at the end of the sale.

**Arjun:** And the double charge?

**Maya:** The payment gateway retries a webhook when it doesn't see a two hundred response in time. That's normal, gateways do that. But our handler captured the payment and issued a ticket on every delivery. It wasn't idempotent.

## The fix: three patterns
<!-- show: points -->
- Reservation hold: atomic, with a 5-minute deadline and a reaper
- Optimistic locking: book with a compare-and-set on the seat version
- Idempotency key: the payment ID, so retries replay the stored answer
**Maya:** The fix uses three patterns. First, a reservation hold. Picking a seat takes an atomic hold with a five minute deadline, and a reaper returns expired holds every minute. Only one shopper in a race gets the hold. The others are told seat taken before they pay, and abandoned seats go back on sale.

**Arjun:** Then why do we need anything else?

**Maya:** Second, the final booking is a compare and set on the seat's version, read when the hold was taken. If the seat changed since the shopper chose it, the booking fails and that shopper is refunded. Third, the webhook runs through an idempotency key, the payment ID. A retried delivery replays the stored answer: no second capture, no second ticket, no second refund.

## Why both a hold and a compare-and-set
<!-- show: points -->
- The hold decides the race before anyone pays
- Holds live in a fast, separate store and can be lost
- The compare-and-set lives on the seat record itself
- Demo: hold store fails over, the version check stops two doubles
**Arjun:** Isn't the hold enough? It already picks one winner.

**Maya:** They do different jobs. The hold is about the shopper and the inventory: it decides the race before anyone pays, and its deadline brings abandoned seats back. But holds usually live in a fast, separate store, like Redis. They expire on a timer, and they can be bypassed by a second sales channel or wiped by a failover.

**Arjun:** And the compare and set can't be wiped.

**Maya:** It lives on the seat record, at the moment of the write that matters. The demo proves it: the hold store fails over at minute twelve and loses six active holds. Shoppers arriving afterwards hold and pay for those same seats, and two of those bookings are refused by the compare and set instead of becoming double bookings.

## What the Go demo does
<!-- show: points -->
- 48 seats, 120 shoppers arriving 6 a minute for 20 minutes
- Read phase then write phase makes the race explicit
- Broken writes with Put; Fixed with Compare And Set
- Broken: 5 seats double-booked. Fixed: none
**Arjun:** How does the repo reproduce a race without flaky goroutines?

**Maya:** It makes the race explicit. Forty eight seats, a hundred and twenty seeded shoppers arriving six per simulated minute. Each round has a read phase, where all six look at the map, then a write phase, where each claims the first seat that looked free. Twenty per cent abandon, and a quarter of webhooks are delivered twice.

**Arjun:** And the two designs?

**Maya:** Both keep seats in the optimistic locking Store. Broken writes with Put. Fixed writes with Compare And Set, and adds a reservation hold Inventory and an idempotency key Store. Broken double booked five seats, charged seven customers twice and left twelve seats stuck. Fixed: zero, zero and zero, and it replayed all eight duplicate webhooks.

## The cost of saying no
<!-- show: points -->
- Six shoppers told seat taken before paying
- Four paid after their hold expired and were refunded
- Warn before the timer ends, or try to re-hold before refunding
- Big on-sales add a virtual waiting room in front
**Arjun:** So what's the catch?

**Maya:** Fixed says no sometimes. Broken never says no, it just sells the seat twice. Fixed told six shoppers seat taken and refunded six: four paid after their five minute hold expired, and two were caught by the compare and set. A refund here means releasing the card authorisation, since payment is captured only after the booking succeeds.

**Arjun:** Refunding someone who paid seems harsh if the seat is still free.

**Maya:** Agreed. Try to re hold the same seat first, and only refund if someone else holds it. Show the timer, and extend it once if they're on the payment page. Never book over another shopper's active hold.

## What to remember
<!-- show: points -->
- Check-then-act across two statements is a race
- A hold needs a deadline, or abandoned seats leak
- Guard the final write with a version check, as fencing
- Make webhooks idempotent with the payment ID
**Arjun:** Couldn't we just lock the row with select for update for the whole checkout?

**Maya:** The checkout includes a payment that takes minutes and can be abandoned. Holding a database lock that long blocks others and needs its own timeout anyway. A hold is that lock made explicit, with a deadline. And in production, commit the idempotency record and the booking in the same transaction, or the handler can crash between them.

**Arjun:** Hold it with a deadline, book it with a version check, and count each payment once.

**Maya:** That's it. The main page links to the reservation hold, optimistic locking and idempotency key patterns in Go.
