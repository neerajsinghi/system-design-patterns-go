# Reservation Hold

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the reservation hold pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Sold out, with empty seats
<!-- show: title -->
**Arjun:** Maya, our flash sale showed sold out within minutes, but the show ended with forty empty seats. We take seats out of the pool when checkout starts and put them back if the shopper cancels.

**Maya:** And shoppers rarely cancel. They close the tab, lose signal, or give up after a failed card. Those dead carts lock inventory forever, so you turn real buyers away and still have empty chairs.

**Arjun:** So put a timer on it. If they don't pay in ten minutes, the seat goes back.

**Maya:** That's the right direction, but there's a second trap. The seat goes back on the timer and is sold to someone else. Then the first shopper's payment arrives late and is also turned into a sale. Now two people own one seat.

## Deadlines decide, not jobs
<!-- show: points -->
- Hold takes units from the pool and records an expiry time
- Multi-item holds are all or nothing
- Confirm succeeds only before the deadline
- Confirm is idempotent, so retried webhooks are safe
**Maya:** The pattern is to give every hold a deadline, and let the deadline, not a background job, decide what the hold is worth. Hold atomically takes the units out of the pool and records expires at, now plus the TTL. If you hold two seats and one is unavailable, nothing is held.

**Arjun:** And Confirm is where payment lands?

**Maya:** Yes. Confirm turns the hold into a sale only if now is before expires at. After that, it fails with a hold expired error, and the payment is refunded or retried against seats that are still free. And Confirm is idempotent. A confirmed hold confirms again with the same success, so a payment provider retrying its webhook can't double-sell.

## The life of a hold
<!-- show: diagram 1 -->
**Maya:** This state diagram is the whole lifecycle. Hold creates an Active hold. From Active, Confirm before the deadline moves it to Confirmed, and confirming again just stays Confirmed. Release, when the shopper cancels, moves it to Released.

**Arjun:** And the Expired state?

**Maya:** When the deadline passes and either a call touches the hold, or the reaper runs, it becomes Expired. A late Confirm on an Expired hold returns the expired error, and stays expired. At the bottom, Released and Expired both put units back in the pool, and Confirmed means the units are sold.

**Arjun:** So there's no path from Expired back to Confirmed.

**Maya:** None. That missing arrow is exactly what prevents the oversell.

## Lazy expiry and the reaper
<!-- show: points -->
- Lazy: any call on an item first expires its overdue holds
- Reaper: a ticker expires everything overdue in bulk
- Correctness depends only on the deadline, not the reaper
- The reaper keeps totals, dashboards and memory honest
**Arjun:** If the reaper is down, do seats get stuck?

**Maya:** No, and that's the clever bit. Expired holds return to the pool two ways. Lazily, whenever any call touches an item with an overdue hold. And in bulk, through Reap, run on a ticker. Lazy expiry makes correctness independent of the reaper. The reaper keeps totals and dashboards accurate, frees memory, and is where your seats were released notifications come from.

**Arjun:** And Confirm checks the deadline itself?

**Maya:** Always, even if nothing has reaped the hold yet. A hold exactly at its expiry time counts as expired. Because the deadline is data, lazy expiry and the reaper can never disagree.

## What the Go demo does
<!-- show: points -->
- One hundred seats, three hundred shoppers, one every six seconds
- No expiry: sixty seats sold, forty locked by dead carts
- Ten minute TTL: ninety sold, far fewer turned away
- Seven late payments refused, so no seat is double-booked
**Maya:** The example runs a flash sale: a hundred seats, three hundred shoppers, each wanting one to three seats. Thirty-five per cent abandon checkout, and ten per cent pay eleven to fourteen minutes after holding. First, holds with no expiry. Sixty seats sold, two hundred and forty-eight shoppers turned away, and forty seats still locked by abandoned carts at the end.

**Arjun:** And with the Inventory using ten minute holds?

**Maya:** Ninety seats sold, and two hundred and nine turned away. The ten unsold seats were held by carts abandoned near the end, which expired after the last shopper arrived. Thirty-five holds expired lazily and eleven through the reaper. Seven late Confirm calls were refused. Five bought other free seats, two were refunded. Accepting those two would have double-booked two seats.

## Choosing the TTL and the trade-offs
<!-- show: points -->
- Short TTLs sell more but rush real buyers
- Late payers must be refunded or re-seated
- Finished holds must be remembered for retries
- A group can be refused while single seats are free
**Arjun:** How long should the hold be?

**Maya:** That's the main dial. Every abandoned cart locks seats for up to one TTL, so shorter TTLs sell more. But a real buyer stuck on a three-D Secure prompt might run out of time. Ticketing sites often use around ten minutes.

**Arjun:** Anything else that bites?

**Maya:** Finished holds have to stay around as long as payment retries can arrive, so a repeat Confirm gets a definite answer rather than not found. That costs storage. And all-or-nothing holds keep groups together, but a group of three can be refused while single seats are still free.

## Production details
<!-- show: points -->
- Store holds where every checkout server can see them
- Database row with held until and a conditional update
- Redis set with not exists and an expiry
- One authoritative clock, usually the database's
**Arjun:** The demo is one process with one mutex. What does it look like for real?

**Maya:** Holds live where every server can see them. A database row with a held until column, claimed with a conditional update where held until is null or in the past. Or Redis, setting the seat key only if it doesn't exist, with an expiry. Redis itself expires keys lazily on access plus a background sweep, the same two paths.

**Arjun:** And clocks?

**Maya:** Pick one authoritative clock, usually the database's, or skew between servers shifts deadlines. And skip this pattern for unlimited digital goods, or when overselling is cheaper to fix afterwards, like airlines that deliberately overbook.

**Arjun:** What if checkout can take days, like a business purchase order?

**Maya:** Then no sensible TTL fits, and you want explicit reservations with a human-managed release. Likewise, if the slow step is actually fast, just check stock inside the payment transaction. Holds earn their keep when something scarce must be set aside for minutes: seats, hotel rooms, delivery slots, limited product drops, capped coupon codes.

## What to remember
<!-- show: points -->
- Every hold has a deadline
- Confirm checks the deadline and is idempotent
- Lazy expiry for correctness, reaper for housekeeping
- Late payments are refused, never oversold
**Arjun:** So: hold with a deadline, all or nothing. Confirm only before the deadline, and make it idempotent. Expire lazily so correctness never depends on a background job, and reap for tidiness.

**Maya:** Exactly. Optimistic locking and the idempotency key, on the main page, are the two patterns that pair with it.
