# Retry Budget

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the retry budget pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Three attempts each, and the provider drowns
<!-- show: title -->
**Arjun:** Maya, our SMS provider had a bad hour. We retry every OTP send up to three times, which always seemed sensible. But their status page says our traffic nearly tripped during the outage. How does a reasonable retry rule do that?

**Maya:** Because "up to three attempts" limits each request, not the client as a whole. It's fine while failures are rare. But when the provider fails half its calls, each request averages one point seven five attempts. At ninety per cent failure it's two point seven one, and at a hundred per cent it's exactly three.

**Arjun:** So the provider gets almost three times the traffic at the exact moment it's weakest.

**Maya:** Yes, and that extra load can stop it from recovering. Some providers bill per attempt, so it costs money too, and when they recover, a phone can receive several codes.

## The fix: retries as a share of requests
<!-- show: points -->
- Each first attempt deposits a fraction of a token, for example a tenth
- Each retry withdraws one whole token
- A cap on the balance stops quiet periods banking a huge reserve
- A small per-second floor lets low-traffic clients still retry
**Arjun:** So what do I do instead? Drop to one attempt?

**Maya:** Keep the per-request limit, and add a retry budget for the whole client. Retries are allowed only up to a fixed fraction of recent first attempts, say ten per cent. Think of it as a token account. Every new request deposits a tenth of a token. Every retry withdraws a whole one.

**Arjun:** So over time, retries can never exceed a tenth of requests, however badly the provider fails.

**Maya:** Exactly. Then two safety details. A cap on the balance, so a long healthy period can't save up thousands of retries to fire the moment an outage starts. And a small floor of retries per second, so a client that sends one request a minute can still retry when it needs to.

## One request through the budget
<!-- show: diagram 1 -->
**Maya:** Follow a request from the top. On Request adds the ratio to the balance, capped. Then we attempt the call. Success returns the result. On an error, we first ask whether attempts are left. If not, return the error.

**Arjun:** And if there are attempts left?

**Maya:** Then the budget decides. Is there at least one token in the floor, or at least one in the balance? If yes, withdraw one and attempt again. If no, return err budget exhausted together with the last error. The dotted line from the clock shows the floor refilling with time, at the minimum retries per second, up to one second's worth.

**Arjun:** Why does it spend the floor first?

**Maya:** Because the floor refills with time whether you use it or not. Deposits are kept back for bursts.

## What the Go code does
<!-- show: points -->
- New takes the ratio, plus options for the cap, the floor and the clock
- On Request deposits once per logical request, never per retry
- Allow withdraws a token; Do wraps the whole loop
- Stats counts requests, retries allowed and retries denied
**Arjun:** How does it look in Go?

**Maya:** New takes the ratio and options for the maximum balance, default ten, the minimum retries per second, default zero, and a clock. A ratio of zero with no floor is rejected, because it could never allow a retry. On Request is called once per logical request. Never per retry, because retries must not earn more retries.

**Arjun:** And Do puts it together?

**Maya:** Do calls On Request, then asks Allow before each retry. It stops on success, on context errors, or when attempts run out. Stats reports allowed and denied retries. A rising denied count is your signal that a dependency is failing more than you can afford to retry.

## The simulation
<!-- show: points -->
- A thousand clients, one OTP per second, four one-minute phases
- At 50 per cent failure: load falls from 1.75 to 1.13 times normal
- At 90 per cent failure: load falls from 2.71 to 1.11 times normal
- Healthy phases: about 1.02 times normal either way
**Arjun:** Does it actually hold up?

**Maya:** The example runs a thousand clients, each with a ten per cent budget, a cap of two and a tiny floor, sending one OTP request a second. Healthy, at two per cent failure, both versions put about one point zero two times the normal load on the provider. Degraded, at fifty per cent, plain retries hit one point seven five times, the budget one point one three.

**Arjun:** And in the outage?

**Maya:** Ninety per cent failure: two point seven one times with plain retries, one point one one with the budget. Then three layers, gateway, OTP service and SMS client, with the provider down. A thousand user requests become twenty-seven thousand provider calls with plain retries, and one thousand three hundred and thirty-one with a budget at each layer.

## The honest cost
<!-- show: points -->
- In a partial outage, fewer requests succeed: 56 versus 88 per cent sent
- A few retries are refused even in healthy periods
- Per-client budgets don't bound a million clients: add load shedding
- It doesn't stop first attempts: that's the circuit breaker
**Arjun:** Hang on. With fifty per cent failure, plain retries still sent more OTPs, right?

**Maya:** Right, and that's the honest cost. Plain retries got eighty-eight per cent of codes out, the budget fifty-six, because retries that would have worked were refused. You're choosing to protect the provider over squeezing out every success. Even healthy phases refuse a few dozen retries, because each client earns only a tenth of a token a second.

**Arjun:** Can I fix that?

**Maya:** A budget shared by the whole process, one per destination rather than per client, would smooth it out. Just keep the ratio well above your normal error rate.

## Other flavours and when not to use it
<!-- show: points -->
- Finagle style: a fixed ratio of retries to requests
- gRPC style: failures cost a token, successes refund a fraction
- Envoy: active retries limited to a share of active requests
- Don't use it as server admission control
**Arjun:** Our retry backoff library already has a budget. Is that the same thing?

**Maya:** Similar, but a different flavour. That one is gRPC style: each failure takes a token, each success adds a fraction, and retries stop once the bucket is half empty. It reacts to the dependency's health. This one follows Finagle and guarantees a fixed ratio of retries to requests. Envoy has a third style, limiting active retries to a percentage of active requests.

**Arjun:** And when shouldn't I lean on it?

**Maya:** When the dependency is fully down, a circuit breaker stops the first attempts too. And it's not admission control for your server. That's load shedding or rate limiting. Also note this demo's Do doesn't sleep, so in production wrap each attempt in backoff, jitter and a timeout.

## What to remember
<!-- show: points -->
- Per-request attempt limits multiply load when a dependency is sick
- A budget keeps retries to a fixed share of first attempts
- Cap the balance, and add a small floor for quiet clients
- Budgets at every layer compound to 1.1 per layer, not 3
**Arjun:** So: keep the three-attempt limit per request, but also cap retries at about a tenth of requests for the whole client, and accept a few lost successes in exchange.

**Maya:** That's it. Load on a sick dependency stays near one point one times, whatever the failure rate. The Google SRE book recommends exactly this pairing: a per-request limit of three, retries under ten per cent per client, and retrying at a single layer.
