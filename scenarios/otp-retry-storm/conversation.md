# Scenario: OTP Codes Stop Arriving at Peak Traffic

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the OTP retry storm scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## I never got my OTP
<!-- show: title -->
**Arjun:** Maya, exam results went live and tens of thousands of students tried to log in with an SMS code. Two minutes in, the SMS provider slowed to several seconds per call and started failing most of them. Now support is full of I never got my OTP, and the students who do get codes say they're invalid.

**Maya:** The provider struggling is bad luck. But codes arriving invalid tells me our own system made it worse. Let's count how many times we call the provider for one login.

## Counting the calls
<!-- show: points -->
- Before the outage: about 1.5 provider calls per login
- During the outage: more than 30 calls per login
- Codes arrive late, in bunches, and many are already stale
- A few numbers get dozens of messages in ten minutes
**Arjun:** Before the outage it's about one and a half calls per login. During it, over thirty.

**Maya:** Thirty times the load on a component that's already failing. And the stale codes?

**Arjun:** Codes arrive late and several at once. Most were replaced by a newer resend, so students type codes that no longer work.

**Maya:** Each resend issues a new code and invalidates the old one, so a delayed message is a useless message. And who's getting dozens of texts?

**Arjun:** A handful of numbers controlled by a script, requesting a code every few seconds. In total, about a third of messages went to abusers, carried stale codes, or reached users who'd left.

## Root cause: retries at every layer
<!-- show: points -->
- Server tries 3 times, app retries 3 times: up to 9 calls a tap
- Users tap resend several times on top of that
- Nothing notices the provider is down, so all load stays on it
- One provider, no failover, no per-number limit
**Maya:** The API server tries the provider three times per request. The mobile app retries a failed request three times. That's up to nine provider calls per tap, and students tap resend several times. Each layer's limit looks reasonable alone. Together they turn one login into dozens of calls.

**Arjun:** So it's a multiplication, not an addition.

**Maya:** Exactly. And nothing notices the provider is down, so every request still starts at the failing primary and waits through its slow submits. There's only one provider, so the only response to failure is trying it again. And there's no per number limit, so a script hammering one number gets the same triple retry as a real student.

## The fix: budget and breaker
<!-- show: points -->
- Remove app retries; server retries from a budget of 10 per cent
- Circuit breaker trips after 3 consecutive failures
- Probe the primary again after 15 seconds
- During the outage the primary gets 0.03 calls per login, not 32
**Maya:** The fix uses four patterns. First, a retry budget. The app stops retrying entirely, and the server retries the primary only from a budget of ten per cent of requests. Retries can no longer multiply load.

**Arjun:** Why not just lower the retry count from three to one?

**Maya:** It helps, but the count is still per request and per layer, so a full outage still doubles load at each layer. A budget caps retries as a share of all traffic, however many fail. Second, a circuit breaker on the primary: three consecutive failures and it trips, then probes again after fifteen seconds. During the outage the primary got three hundredths of a call per login instead of thirty two.

## The fix: fallback and a per-number limit
<!-- show: points -->
- Fallback chain: primary SMS, then secondary SMS, then voice call
- 99.92 per cent get a working code within 30 seconds; p95 is 7 seconds
- Sliding window: 3 sends per number per 10 minutes
- Abusing numbers got 120 messages instead of 2,086
**Maya:** Third, a fallback chain: primary SMS, then a secondary SMS provider, then a voice call, with a breaker on each link. Ninety nine point nine two per cent of users got a working code within thirty seconds, with a p95 of seven seconds instead of a hundred and thirteen.

**Arjun:** And the scripts?

**Maya:** Fourth, a sliding window rate limiter per phone number: three sends per ten minutes, with a reply that says try again in so many seconds. Abusing numbers got a hundred and twenty messages instead of over two thousand, and no number got more than three. All three thousand four hundred and eighty refused taps came from abusers.

**Arjun:** Is one secondary provider really enough?

**Maya:** Not always. It may share the same carrier route, and a sudden switch of all traffic can get it throttled. That's why voice is the last link: it fails differently. A per number limit also protects your bill from SMS pumping fraud, so add limits per IP and per device too.

## What the Go demo does
<!-- show: points -->
- 7,200 users over 720 seconds, plus 20 abusing numbers
- Primary degrades from second 120 to second 419
- Fixed: sliding window Log, then a fallback Chain of three providers
- One simulated clock injected into all three patterns
**Arjun:** How does the repo model all this?

**Maya:** Ten users start a login every simulated second for seven hundred and twenty seconds, and twenty abusing numbers tap resend every four seconds. Each user waits twenty to forty seconds and taps again if no working code arrived, up to five taps. Three stale codes lock the account. The primary degrades for five minutes: lower capacity, sixty to ninety per cent failures, slow submits and late delivery.

**Arjun:** And the fixed path?

**Maya:** Each tap goes through a per number sliding window Log, then a fallback Chain of the three providers with breakers. Inside the primary's call, a failed submit is retried once only if the retry budget allows it. Everything runs on one simulated clock injected into all three patterns.

**Arjun:** And how did broken end up?

**Maya:** Only about sixty three per cent of users had a working code within thirty seconds. Over fourteen hundred gave up, eight hundred and fifty four stale codes were delivered, and one number received seventy six messages in ten minutes. Fixed delivered just two stale codes and nobody gave up.

## The trade-offs
<!-- show: points -->
- Fixed spends about 9 per cent more in total
- Secondary SMS and voice cost more than the primary
- Still cheaper per successful login: 0.159 rupees versus 0.183
- The budget refused nothing here: the breaker caught the outage first
**Arjun:** Surely failing over to voice costs more?

**Maya:** It does. The fixed run spends about nine per cent more in total, because secondary SMS and voice cost more than the primary. But it delivers to almost every user, so cost per successful login falls from about eighteen paise to about sixteen.

**Arjun:** And the retry budget refused nothing? Then why keep it?

**Maya:** Because the breaker took the primary out after three failures, so the budget never ran dry. Its job is the case the breaker misses: a provider failing thirty per cent of calls rarely fails three in a row, but unbudgeted retries would still add thirty per cent more traffic.

## What to remember
<!-- show: points -->
- Retry at one layer only, from a budget
- Trip a breaker so a failing provider is taken out of the path
- Fail over to a channel that fails differently, like voice
- Limit sends per number, and reuse a still-valid code on resend
**Arjun:** And the stale codes. Should a resend even make a new code?

**Maya:** Usually not. Reusing the same code while it's valid, say five minutes, means a late message still works, which removes the lockouts entirely. Also keep the secondary warm with a small share of traffic, so you know it works before you need it, and show users a countdown so they stop tapping.

**Arjun:** One layer retries, the breaker trips, the chain fails over, and each number waits its turn.

**Maya:** That's it. The main page links to the retry budget, circuit breaker, fallback and sliding window patterns in Go.
