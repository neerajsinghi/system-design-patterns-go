# Scenario: The Chat App Shows the Same Message Twice

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the duplicate chat messages scenario. This is the script of the narrated video; [the main page](README.md) has the full incident write-up and the Go code.*

## Twice, and sometimes never
<!-- show: title -->
**Arjun:** Maya, users keep sending screenshots of our chat app showing the same message twice, sometimes three times or more. It's always from someone on a train or in a lift. And other users say the opposite: their message showed as failed and the other person never got it.

**Maya:** And the server metrics?

**Arjun:** All healthy. Nothing errors. The server stored and delivered exactly what it was sent. A few people even saw a message marked failed that the other person had actually received.

**Maya:** That last detail is the giveaway. The server got the message, but the sender never heard back. Duplicates and losses here come from the same root: a lossy network and nothing to tell one send from two.

## Reading the symptoms
<!-- show: points -->
- Duplicates cluster around weak mobile signal, a second or two apart
- Some messages appear three or more times
- Messages sent in a dead zone longer than a few seconds vanish
- Some messages appear below messages sent after them
**Arjun:** Where do I start?

**Maya:** Look at the timing. A duplicate landing a second or two after the original, from someone with weak signal, smells like a retry after a lost acknowledgement. Messages appearing three or more times suggest both legs are retrying, the sender to the server and the server to the recipient.

**Arjun:** And the vanishing ones?

**Maya:** Those are retries that gave up. If the phone is in a tunnel longer than its retries last, the message never gets through. And out-of-order messages mean the conversation is sorted by arrival, not by when they were sent.

## Root cause: no stable message ID
<!-- show: points -->
- The app sends text and lets the server create the message
- A lost ack looks identical to a lost message
- The resend gets a new server ID and a second stored copy
- The push leg to the recipient has the same problem
**Maya:** The app sends the text and lets the server create the message. When the server's ack is lost on the way back, the app can't tell "the server never got it" from "the server got it and the reply was lost". So it sends again. The server sees a new request, gives it a new ID, and stores a second message.

**Arjun:** Why not just dedup on sender and text on the server?

**Maya:** Because people send "ok" twice on purpose. Content isn't identity. Only an ID created before the first attempt can tell a retransmission from a second message. And the push leg has the same bug: the server pushes to Bob's phone, Bob's ack is lost, it pushes again, and the phone appends whatever it gets.

## Root cause: retries that give up too soon
<!-- show: points -->
- Both sides retry three times, a second apart, then stop
- Enough to turn a lost ack into a duplicate
- Not enough to get through a ten-second tunnel
- Arrival order is not send order
**Arjun:** So the retries themselves are the problem?

**Maya:** Their shape is. Both sides retry three times, a second apart, then stop. That's enough to turn a lost ack into a duplicate, and not enough to get through a ten-second tunnel. All three attempts land inside the dead zone and the message is lost. The worst of both worlds.

**Arjun:** And the ordering issue?

**Maya:** The conversation shows messages in the order they reached the phone. A message that needed a retry lands below a newer one that got through first.

## The fix: one ID, two inboxes, better retries
<!-- show: points -->
- The phone assigns a Snowflake ID once, before the first attempt
- The server checks an inbox before storing, and acks duplicates
- The recipient's phone keeps its own inbox of shown IDs
- Backoff with jitter, ten attempts; sort the conversation by ID
**Arjun:** So what changes?

**Maya:** The sending phone gives each message a Snowflake ID once, before the first attempt, and resends with the same ID. The server checks that ID against an inbox in the same transaction that stores the message, before fan-out. A duplicate is acked but not stored again. Bob's phone keeps its own inbox of IDs it has shown, so a repeated push is dropped.

**Arjun:** Why does the server still ack a duplicate?

**Maya:** Because a server that drops a duplicate silently leaves the sender retrying forever. Then both legs retry with capped exponential backoff and jitter, up to ten attempts, so retries spread out past a dead zone. And the conversation is sorted by message ID, which is time ordered, so a late retransmission appears where it was sent.

## What the Go simulation shows
<!-- show: points -->
- Alice sends 300 messages to Bob across four dead zones per phone
- Broken: 91 duplicate bubbles, one message shown 7 times, 43 lost
- Fixed: exactly 300 bubbles, none lost, none out of order
- Server dedup caught 55 resends; Bob's phone dropped 54 repeat pushes
**Arjun:** How does the repo show this?

**Maya:** Alice sends three hundred messages to Bob. Each phone has four dead zones of four to fifteen seconds, and outside them an attempt is lost five per cent of the time and its ack fifteen per cent. Every attempt's fate is seeded, so both designs face identical faults. The fixed client uses the repo's retry backoff policy with equal jitter.

**Arjun:** And the results?

**Maya:** Broken: three hundred and forty-eight bubbles for three hundred messages. Ninety-one duplicates, one message shown seven times, forty-three lost and sixteen out of order. Fixed: exactly three hundred, none lost, none out of order. The server's inbox caught fifty-five resends and Bob's phone dropped fifty-four repeat pushes.

**Arjun:** Seven times? How?

**Maya:** Both legs multiply. Three attempts reaching the server make three stored copies, and each of those can be pushed up to three times.

## The costs
<!-- show: points -->
- Fixed makes more retransmits, not fewer: 148 against 108
- The server inbox only protects within its retention window
- The window must outlast the longest client retry span
- Sorting by client ID trusts every phone's clock
**Arjun:** Does the fix at least save retries?

**Maya:** No, it makes more: one hundred and forty-eight retransmits against one hundred and eight. Backoff isn't there to save attempts. It makes them last long enough to outlive a dead zone. The other cost is the dedup window. It's two minutes here, and a resend exactly two minutes after the first arrival is caught, but one a millisecond later is stored again.

**Arjun:** So the window has to be longer than a client can keep retrying.

**Maya:** Right. And sorting by Snowflake ID trusts phone clocks. A reply from a phone three seconds slow sorts above the question it answers. Many systems order by a server-assigned sequence per conversation and keep the client ID only for dedup.

## Follow-up questions
<!-- show: points -->
- The client generates the dedup ID; only it knows two sends are one
- Back the in-memory window with a unique constraint in the database
- Phone dedup alone leaves duplicates in storage and on other devices
- Retry plus receiver dedup gives an exactly-once effect
**Arjun:** Couldn't Bob's phone dedup alone fix what users see?

**Maya:** It hides duplicates on one device, but the server has already stored two messages. Every other device and group member still gets both, and search, unread counts and backups are wrong. Dedup at the server before fan-out, and at the device as a second line. In production, back the short in-memory window with a unique constraint on sender and client ID in the message table.

**Arjun:** Why not just aim for exactly-once delivery?

**Maya:** Over a lossy network, a sender can't know whether a message whose ack was lost got through. It either resends or it doesn't. Resending plus dedup at the receiver gives an exactly-once effect, which is what the user actually sees.

## What to remember
<!-- show: points -->
- A lost ack looks exactly like a lost message to the sender
- Give each message an ID before the first attempt, and keep it
- Dedup at the server before fan-out, and again on the device
- Retry with backoff long enough to outlast a dead zone
**Arjun:** So: no stable ID turned every lost ack into a duplicate, short retries turned every tunnel into a lost message, and arrival order scrambled the conversation.

**Maya:** That's it. Name the message once on the phone, let every layer recognise the name, keep retrying patiently, and once the server acks, it owns delivery until the recipient's phone acks back.
