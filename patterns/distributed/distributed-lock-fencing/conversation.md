# Distributed Lock with Fencing Tokens

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the distributed lock with fencing tokens pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## Two writers holding one lock
<!-- show: title -->
**Arjun:** Maya, we have a nightly job that rewrites a report file in object storage. We run it on three machines for safety, and it takes a lock with a ten second lease so only one runs. Yesterday the file came out corrupted, and the logs show two machines wrote it. How is that possible with a lock?

**Maya:** Leases have a subtle hole. The lease is there so a crashed holder doesn't block everyone forever. But a holder doesn't have to crash. It can just pause: a garbage collection, swapping, a VM migration, a slow network. If the pause is longer than the lease, the lock service gives the lock to someone else, and then the paused process wakes up and writes anyway.

**Arjun:** Couldn't it just check that it still holds the lock right before writing?

**Maya:** That doesn't help. The pause can happen between the check and the write. The client simply can't know it was paused.

## The classic failure, fenced
<!-- show: diagram 1 -->
**Maya:** This diagram shows the fix. Client A acquires the lock with a ten second lease and gets token thirty-three. Then A hits a fifteen second garbage collection pause, and the lease expires.

**Arjun:** So client B acquires it.

**Maya:** And gets token thirty-four. Every grant gets a strictly larger number. B writes to storage, sending token thirty-four along, and storage says OK and remembers that the highest token it has seen is thirty-four.

**Arjun:** Then A wakes up and writes with thirty-three.

**Maya:** And storage rejects it, because thirty-three is less than thirty-four. That's a fencing token. The safety check moves from the client, which can't be trusted to know it was paused, to the resource itself.

**Arjun:** So the lock alone was never enough. The storage has to take part.

**Maya:** Exactly. The lock gives you an efficient way to usually have one writer. The token is what makes it safe when that goes wrong.

## What the Go demo does
<!-- show: points -->
- Acquire grants a lease with token equal to last plus one
- Tokens are never reused, even after a release
- Renew only extends a live lease with the same token
- Storage Write rejects any token below the highest seen
**Arjun:** How does the repo model this?

**Maya:** A Lock Service with Acquire, which takes a lock name, an owner and a time to live. It grants a lease if the lock is free or expired, and sets the token to the last one plus one. Tokens are never reused, even after Release, or when the same owner acquires again.

**Arjun:** What about renewing?

**Maya:** Renew only extends a lease that's still live and still has the same token. Once it's expired, the client must acquire again and gets a new token. And Release with an old grant can't free someone else's lock. On the other side, Storage Write keeps the highest token per key and returns a stale token error for anything lower.

**Arjun:** Why allow equal tokens?

**Maya:** So the current holder can write several times during its lease. The example uses a Manual Clock: it warms up so the token reaches thirty-three, then reproduces the diagram. B's write is accepted, A's is rejected, and A's renew fails too. The final content is B's version.

## The resource must cooperate
<!-- show: points -->
- Storage must check tokens: conditional write or version column
- Many external APIs can't, so the lock is best effort
- The lock service must be linearizable
- Use etcd revisions, ZooKeeper zxids or a DB sequence
**Arjun:** What if the thing I'm writing to can't check a token? Like a third party payment API?

**Maya:** Then fencing doesn't work, and a lease lock is only a best effort optimisation. The resource needs something like a conditional write, a version column, or a where clause comparing tokens. If correctness depends on the lock and the resource can't check tokens, a lease lock is not enough.

**Arjun:** And the lock service itself?

**Maya:** It must be consistent. Tokens are only monotonic if the service is linearizable. The repo's version is a single in-process object. In production, use etcd and the key's revision, ZooKeeper's zxid or znode version, or a database sequence.

**Arjun:** What about Redis locks? We use Redlock.

**Maya:** Redis-based locks like Redlock don't provide fencing tokens on their own. So by themselves they can't protect against this exact failure.

## Choosing the lease and other limits
<!-- show: points -->
- Too short a lease: healthy holders lose the lock
- Too long a lease: a crashed holder blocks everyone
- Fencing stops stale writes, not stale partial work
- Make operations idempotent or transactional
**Arjun:** How long should the lease be?

**Maya:** Leases trade safety for liveness. Too short, and healthy holders lose the lock in the middle of an operation. Too long, and a crashed holder blocks everyone until it expires. There's no perfect number, which is another reason the token matters.

**Arjun:** So even with a perfect lease, a fifteen second pause still beats a ten second lease.

**Maya:** Right. No lease length rules out a pause that's longer. Making the lease longer just makes the failure rarer and recovery from real crashes slower. The token is what turns rare corruption into a clean rejection.

**Arjun:** Does fencing undo whatever the stale client already did?

**Maya:** No. It prevents stale writes from landing, but if the stale client did half its work before being rejected, that partial work is still there. So operations should be idempotent or transactional.

## Do you even need a lock?
<!-- show: points -->
- Prefer single-writer ownership by partition key
- Prefer optimistic concurrency with compare and swap
- Prefer idempotent operations
- Chubby sequencers, HDFS epochs use the same idea
**Arjun:** This is getting complicated. Is there a way to avoid all of it?

**Maya:** Often, yes. Avoid distributed locks when you can. Give each key a single owner by partitioning. Use optimistic concurrency, a compare and swap on a version. Or make the operation idempotent so two runs don't hurt. Use a lease lock with fencing when you genuinely need mutual exclusion over a resource that can check a token, like a job rewriting a file, or a scheduler.

**Arjun:** Is this widely used?

**Maya:** Martin Kleppmann's article and his book popularised fencing tokens. Google's Chubby issues sequencers that servers can check. HDFS NameNode high availability uses epoch numbers to fence the old active NameNode from the shared edit log.

## What to remember
<!-- show: points -->
- A paused holder can outlive its lease and still write
- Each grant returns a strictly increasing token
- Storage rejects any write with a lower token
- No token check at the resource means no real safety
**Arjun:** Let me sum up. A lease lock can't stop a paused process from writing after its lease expires. So every grant comes with a bigger token, writes carry the token, and the storage rejects anything lower than the highest it's seen.

**Maya:** Right. And it only works when the lock service is consistent and the resource checks tokens. If either is missing, look for single-writer ownership or compare and swap instead.
