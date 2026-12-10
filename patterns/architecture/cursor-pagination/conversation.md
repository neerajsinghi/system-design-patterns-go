# Cursor Pagination

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the cursor pagination pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## The feed that repeats itself
<!-- show: title -->
**Arjun:** Maya, users say our infinite scroll feed shows the same posts twice. Sometimes a post they know exists never shows up. We use limit twenty, offset forty. It's the most standard thing in the world.

**Maya:** It looks harmless, but offset has two problems. First, it's wrong under writes. If new posts arrive at the top between page requests, everything shifts down, and the next page repeats items the user already saw. A delete shifts things up, and an item is silently skipped. Infinite scroll feeds hit this constantly.

**Arjun:** And the second problem?

**Maya:** It gets slow. The database still reads and throws away all the offset rows, so page one thousand costs one thousand pages of work. The fix is keyset pagination, wrapped in a signed cursor.

## Keyset, not offset
<!-- show: points -->
- Remember the sort key of the last item returned
- Ask for rows strictly after that key
- Add a unique tie-breaker: created at, then ID
- With an index, each page is a seek plus a short scan
**Arjun:** What does keyset mean in practice?

**Maya:** Instead of saying skip forty rows, you remember the sort key of the last item you returned, and ask for rows strictly after that key. With an index on the sort key, that's a seek plus a short range scan, at any depth. And it doesn't care what was inserted or deleted elsewhere in the list.

**Arjun:** Why do I need the ID as well? Isn't created at enough?

**Maya:** Two posts can share a timestamp. If the sort key isn't a total order, items with equal timestamps can be skipped or repeated at the page boundary. So the key is the pair: created at, then ID, both descending for newest first.

## Walking the sequence
<!-- show: diagram 1 -->
**Maya:** Here's a full exchange. The client asks for the feed with limit three. The API queries ordered by created at descending, then ID descending, limit three. It returns the items plus a cursor, which is a signed bundle of the last item's time, its ID, a scope and an expiry.

**Arjun:** And then two new posts land at the head, per the note.

**Maya:** Exactly the case that breaks offset. The client sends the cursor back. The API first verifies the HMAC, the expiry and the scope. Then it asks the store for rows where created at and ID, taken together, are less than the cursor's values, limit three. The two new posts are above the cursor, so they don't matter. The next three items come back with no duplicates.

**Arjun:** What if the post the cursor points at gets deleted?

**Maya:** Still fine. The cursor stores a position, not a row reference. Strictly after that position works whether or not the row still exists.

## Why sign the cursor
<!-- show: points -->
- Raw after IDs can be edited, guessed or reused across queries
- HMAC proves the server issued the cursor
- Expiry and scope stop replay against other endpoints or filters
- Signed is not encrypted: never put secrets in a cursor
**Arjun:** Why not just expose after ID equals one two three in the URL?

**Maya:** Because clients can edit it, guess other users' ranges, or pass a cursor from one query to a different one. So the client gets an opaque token, not a number. The server checks an HMAC to make sure it issued the token, checks it hasn't expired, and checks it belongs to the same query.

**Arjun:** Opaque means encrypted, right?

**Maya:** No, and this trips people up. Signed is not encrypted. The payload is readable base sixty four. Never put anything secret in a cursor. If the sort key itself is sensitive, encrypt it, for example with AES GCM, instead of only signing it. A side benefit of opaque cursors is that you can change the encoding later without breaking clients.

## What the Go demo does
<!-- show: points -->
- Store keeps items newest first; Offset is the naive version
- After binary searches for the position and reports more
- Codec signs and verifies: shape, signature, expiry, then scope
- Handler clamps limit to between 1 and 100
**Arjun:** What's in the repo's code?

**Maya:** A Store keeps items sorted newest first. Store dot Offset is the naive version. Store dot After is keyset: a binary search for the first item after the position, then a slice. It also returns a more flag, so the API only issues a next cursor when there really is a next page.

**Arjun:** And the cursor itself?

**Maya:** Codec Encode produces base sixty four JSON, a dot, then a base sixty four HMAC SHA two fifty six. The key must be at least thirty two bytes. Decode checks the shape, then the signature with a constant time comparison, then expiry with an injectable clock, then scope, so a cursor for slash feed can't be replayed against slash admin slash feed.

**Arjun:** Does the client learn which check failed?

**Maya:** No. Every failure returns the same invalid cursor error, and the handler answers four hundred. There's also a test that reproduces both offset bugs and shows the cursor walk staying exact.

## Trade-offs
<!-- show: points -->
- No jump to page 37: only next, and previous with a reverse query
- The sort order is fixed per cursor and needs an index
- Total counts need a separate, often approximate, query
- Key rotation invalidates outstanding cursors
**Arjun:** What do I give up?

**Maya:** Random access. There's no jump to page thirty seven, only next, and previous with a reverse query. The sort order must be fixed per cursor and backed by an index. And page three of fifty needs a separate count query, which is often approximate on big tables.

**Arjun:** Anything operational?

**Maya:** Key rotation. If you rotate the HMAC key, outstanding cursors become invalid, unless you accept old keys for a while. Plan for a short overlap window.

## When offsets are fine
<!-- show: points -->
- Cursors: feeds, timelines, logs, infinite scroll, sync APIs
- Cursors are the default for public APIs
- Offsets: small, mostly static lists that need page numbers
**Arjun:** So should I rip out offsets everywhere?

**Maya:** Not everywhere. Use cursors for feeds, timelines, activity logs, infinite scroll, sync APIs and any large or frequently changing list. They're the default for public APIs. Stripe uses starting after object IDs, Slack returns an opaque next cursor, and GraphQL Relay standardises after and end cursor.

**Arjun:** And offsets?

**Maya:** Small, mostly static lists where users really need page numbers, like admin tables or search results capped at a few pages. There the bugs barely show and page numbers are worth it.

## What to remember
<!-- show: points -->
- Offset repeats or skips items under writes, and slows with depth
- Keyset: rows strictly after the last sort key, with a tie-breaker
- Sign cursors and bind them to their query and an expiry
- Signed is readable: encrypt if the key is sensitive
**Arjun:** So: page by position, not by count. Use a total order with an ID tie breaker, sign the cursor, scope it, expire it, and don't hide secrets in it.

**Maya:** That's it. New posts at the top, deletes in the middle, page one thousand: the cursor doesn't care.
