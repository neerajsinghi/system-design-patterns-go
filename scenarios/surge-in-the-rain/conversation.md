# Scenario: Surge Pricing Misses the Rain

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the surge in the rain scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## It rained, and surge did nothing
<!-- show: title -->
**Arjun:** Maya, at six in the evening a shower hit downtown and the east side, and ride requests there tripled within three minutes. Surge stayed at one point zero for fifteen minutes. Then it showed the same value everywhere, even in dry suburbs with idle drivers. Downtown riders waited up to ten minutes. And the strangest part: surge was highest after the rain stopped.

**Maya:** Every one of those symptoms points at the same thing: the pricer is looking at the wrong time and the wrong place. Let's see how it computes the number.

## How the broken pricer works
<!-- show: points -->
- One demand over supply ratio for the whole city
- A batch job every 15 minutes, over requests that arrived in that block
- First rain batch at 18:15: a modest city-wide 1.24 times
- The 18:30 batch raises surge to 1.29 times after the rain ended
**Arjun:** It computes one demand over supply ratio for the whole city, from a batch job every fifteen minutes over the requests that reached the server in that block.

**Maya:** So the first batch that includes the rain finished at a quarter past six, and showed what?

**Arjun:** A city wide one point two four. Downtown, where riders outnumbered drivers two to one, got one point two four. The dry suburbs also got one point two four, and some of their riders gave up on the price.

**Maya:** And the rain stopped at half past six, but the half past batch was still full of rain time requests. So surge went up to one point two nine for everyone, until a quarter to seven.

## Three root causes
<!-- show: points -->
- Processing-time batches: surge changes every 15 minutes, too late
- One number for the city: too low in the rain, too high where dry
- Arrival time, not event time: late requests land in the wrong minute
**Maya:** First, processing time batches. Grouping requests by when they arrived, in fifteen minute blocks, means surge only changes every fifteen minutes and always describes the previous block. A thirty minute shower is mostly over by the time it's priced.

**Arjun:** Second, one number for the whole city.

**Maya:** Right. Demand tripled in six of sixteen areas. Averaged over the city, that's too low where it's raining and too high where it's dry. And a city wide price gives drivers no reason to move. Third, phones in the rain have bad connections. Their requests arrive seconds to minutes late, and are counted in the minute they arrived, not the minute they were made. So demand looks smeared into later minutes.

## The fix: price each cell, every minute
<!-- show: points -->
- Key demand by geohash cell, precision 5, a few kilometres across
- Event-time windows of 5 minutes, sliding every minute
- Supply: drivers in the cell, from a geospatial index
- Surge is demand over supply per cell, clamped from 1 to 3
**Maya:** The fix uses two patterns. Geospatial index: key every request by geohash cell, precision five, about four point nine by three point seven kilometres here. Rain cells and dry cells are priced separately.

**Arjun:** And instead of fifteen minute batches?

**Maya:** Windowed stream aggregation. Count requests in event time windows of five minutes, sliding every minute. Each cell gets a new surge value every minute, covering the last five. Supply comes from an index every driver's position is written to every minute, using I Ds In Cell. Surge is demand over supply, clamped between one and three, and riders are matched to the nearest idle driver.

## Watermarks and late requests
<!-- show: points -->
- Watermark 30 seconds behind the newest event
- 2 minutes of allowed lateness: late requests revise their window
- Only very late requests, 9 minutes or more, are dropped and counted
- 645 late requests folded in, 65 dropped, no window miscounted
**Arjun:** How does event time handle a request that arrives two minutes late?

**Maya:** With a watermark and allowed lateness. The watermark trails thirty seconds behind the newest event. A window closes when the watermark passes its end, and then it's emitted. But its state is kept for two more minutes, so a late request still revises the window it belongs to.

**Arjun:** And anything later than that?

**Maya:** Dropped and counted. Only requests nine or more minutes late hit that. In the run, six hundred and forty five delayed requests were folded into their own windows late, sixty five were dropped, and none of the one thousand four hundred and twenty four windows was miscounted. Broken counted fourteen hundred delayed requests in the wrong minute.

## What the Go demo does
<!-- show: points -->
- A 4 by 4 block of geohash cells, 48 drivers in each
- Six rain cells triple demand from 18:00 to 18:30
- Same seeded riders and driver behaviour; only the pricer differs
- Fixed: Sliding windows, Encode, I Ds In Cell, Nearby, Neighbours
**Arjun:** How does the repo build this city?

**Maya:** A four by four block of geohash cells, forty eight drivers each, about six requests per minute per cell normally. From six to half past six, six rain cells ramp to three times demand. While it rains, thirty per cent of their requests arrive twenty to a hundred and fifty seconds late. Riders accept or reject the surge price, unmatched riders give up after ten minutes, and idle drivers may move to a neighbouring cell whose surge is at least half a point higher.

**Arjun:** And the results?

**Maya:** Rain cells reached one point five times after five to six minutes, where broken never got there. They recovered five minutes after the rain, not fifteen. Unmatched rider minutes fell from about eighteen thousand to about two thousand, nobody gave up, and a hundred and forty one drivers moved toward the rain.

## The trade-offs
<!-- show: points -->
- Still one to two minutes behind a perfect pricer
- More rain-cell riders priced out: 1,074 versus 434
- 2,266 surge values instead of 6, with 842 revisions
- Suburbs drift up to about 1.1 times as drivers leave
**Arjun:** Is it perfect now?

**Maya:** No. It still lags a perfect pricer by one to two minutes, because a window can only close once the watermark passes its end. That's the cost of the watermark delay and the one minute slide, and the test asserts it.

**Arjun:** And the fix matched fewer rides. Isn't that worse?

**Maya:** It turned away more rain cell riders, about a thousand, because a high price balances demand. Broken matched more only by leaving riders waiting far longer. Also, a hundred and forty one drivers left the suburbs, so suburban surge really did rise a little. That's the market working, but it's why real systems cap how fast surge can change.

## What to remember
<!-- show: points -->
- Price where demand is: per cell, not per city
- Count by event time, with a watermark and allowed lateness
- Slide windows every minute for fresh, smoothed values
- Pick cell size so each window holds enough requests
**Arjun:** How did we pick precision five and not smaller cells?

**Maya:** A cell must be big enough that a window holds a stable count, and small enough that rain isn't averaged with sunshine. Precision five holds about thirty requests per window here. Precision six would hold about one, and surge would be noise. And a quote is locked when the rider confirms, so late revisions only change the next rider's price.

**Arjun:** Right place, right minute, right timestamp.

**Maya:** That's it. The main page links to the geospatial index and windowed stream aggregation patterns in Go.
