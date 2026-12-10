# Conditional Requests (ETag, If-None-Match, If-Match)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the conditional requests pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## Downloads nobody needed, edits nobody saw vanish
<!-- show: title -->
**Arjun:** Maya, two complaints this week. Our dashboard polls a config document every few seconds and downloads the whole thing, even when nothing changed. And an editor swears she fixed a title yesterday, but it's back to the old one. No errors anywhere.

**Maya:** Those are the two classic HTTP problems: clients asking for things they already have, and overwriting things they no longer have. The second one is called a lost update. Two people open version one. Alice fixes the title and saves. Bob adds a tag to his copy, which still has the old title, and saves. Both get success, and Alice's change is gone.

**Arjun:** And nothing failed, so nobody noticed.

**Maya:** Right. HTTP has a fix for both, built into the standard: give every representation a validator, and let clients make their requests conditional on it.

## Revalidation and safe writes
<!-- show: diagram 1 -->
**Maya:** The top half is revalidation. Alice gets slash doc and the server answers two hundred with an ETag, an opaque version tag in quotes, here one dash a b. Next time, Alice sends If None Match with that tag. Nothing changed, so the server answers three oh four Not Modified, headers only, no body.

**Arjun:** And the bottom half is the editing problem.

**Maya:** Yes. Bob reads the doc and also gets tag one dash a b. Alice saves with If Match one dash a b. It still matches, so the write succeeds and the tag becomes two dash c d. Then Bob saves with If Match one dash a b. That's stale, so he gets four twelve Precondition Failed, along with the current tag.

**Arjun:** Then what does Bob do?

**Maya:** Exactly what the diagram shows. He re-reads, gets Alice's version, re-applies his tag on top, and saves with If Match two dash c d. That succeeds with three dash e f. Both changes survive. It's optimistic concurrency control, expressed in HTTP headers.

## The comparison rules people get wrong
<!-- show: points -->
- If-None-Match uses weak comparison: an equivalent copy is enough
- If-Match uses strong comparison: a weak tag never matches
- If-Match star: write only if the resource exists
- If-None-Match star on PUT: create only, if it does not exist
**Arjun:** I've seen ETags with a W slash in front. Does that matter?

**Maya:** That's a weak ETag, and yes. If None Match uses weak comparison, so W slash x matches x. An equivalent copy is good enough to skip a download. If Match uses strong comparison, so a weak tag never matches. A write must be based on exactly the bytes the client saw.

**Arjun:** And the star?

**Maya:** Star means any current representation. If Match star writes only if the resource exists. If None Match star on a put writes only if it doesn't exist, which gives you create only semantics. The server can also require a precondition and reject unconditional writes with four twenty eight Precondition Required, so a careless client can't clobber anything.

## The lock that makes it real
<!-- show: points -->
- Check the precondition and write under one lock
- Separate check and write lets two stale requests both pass
- Versions are store-wide and never reused, even after delete
- Last-Modified has one-second resolution; prefer ETags
**Arjun:** Isn't this just comparing two strings on the server?

**Maya:** The comparison is easy. The important part is that the check and the write happen atomically. In the repo, Store dot Mutate runs both under one lock. If they were separate, two requests holding the same ETag could both pass the check before either wrote, and you'd have the lost update again.

**Arjun:** How is the ETag built?

**Maya:** Every write takes a store wide, ever increasing version, so an ETag is never reused, not even after delete and re-create. The tag is that version plus the first six bytes of a SHA two fifty six of the body. And prefer ETags over Last Modified: dates have one second resolution, so two writes in the same second look identical.

## What the Go demo does
<!-- show: points -->
- Handler sets ETag, Last-Modified and no-cache on reads
- Evaluate applies the standard order of precondition checks
- Client caches bodies by URL and revalidates on every Get
- Update is the safe read, modify, write loop that retries on 412
**Arjun:** What else is in the code?

**Maya:** New Handler serves the store over HTTP. Reads set ETag, Last Modified and Cache Control no cache, meaning store it but revalidate every time. Put, Patch and Delete return the new ETag, and a four twelve carries the current ETag so the client knows what it lost to. Evaluate applies the standard order: If Match first, then If None Match, then If Modified Since.

**Arjun:** And the client side?

**Maya:** New Client caches GET bodies with their ETag. Get sends If None Match when it has a copy and returns the cached body on a three oh four. Update is the safe loop: get, run your modify function, put with If Match, and on a four twelve start over, until it gives up with a conflict error. It retries immediately, so under heavy contention you'd add backoff with jitter.

## What the numbers show
<!-- show: points -->
- 100 polls, plain GET: about 406 thousand bytes down
- With If-None-Match: about 20 thousand bytes down, 20 times less
- Uploads grow by about 33 bytes per request
- With If-Match, Bob's update succeeds on attempt 2 with both edits
**Arjun:** How much does revalidation save?

**Maya:** The example polls an unchanged document of about three point nine kilobytes a hundred times, counting real bytes on the wire, headers included. Plain GET downloads about four hundred six thousand bytes. With If None Match, one full response and ninety nine three oh fours, it's about twenty thousand. Twenty times less. Uploads grow by about thirty three bytes per request for the extra header.

**Arjun:** And the editors?

**Maya:** Without If Match, both saves succeed and Alice's edit is lost. With the require option on, an unconditional put gets four twenty eight, Bob's stale put gets four twelve, and Update succeeds on attempt two with both the new title and Bob's tag.

## Limits and when not to bother
<!-- show: points -->
- A 304 still costs a round trip; add max-age to skip it
- Clients must handle 412: re-read, merge, retry
- Skip it for responses that change every time
- If-Match guards one resource, not a multi-resource transaction
**Arjun:** Any downsides?

**Maya:** A three oh four is still a full round trip. To skip the request entirely, add a freshness lifetime with max age on top. Clients must handle four twelve properly. And a hot document under heavy write contention wastes attempts and can starve one editor.

**Arjun:** When should I not bother?

**Maya:** For responses that are different every time, like live metrics. For tiny bodies where headers dominate anyway. For append only operations like posting a comment, which should be a post with an idempotency key. And If Match is not a transaction across several resources: it guards one at a time.

## What to remember
<!-- show: points -->
- Every response carries an ETag
- If-None-Match plus 304 avoids re-downloading unchanged data
- If-Match plus 412 turns lost updates into visible conflicts
- Check and write atomically on the server
**Arjun:** So: tag every response, ask is it still this version before downloading, and say only if it's still this version before writing. Then handle the four twelve by re-reading.

**Maya:** That's it. It's optimistic locking with an HTTP face, and browsers, CDNs, GitHub, Kubernetes and S3 all speak some form of it.
