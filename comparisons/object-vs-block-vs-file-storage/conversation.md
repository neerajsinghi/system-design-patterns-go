# Object vs Block vs File Storage

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between object, block and file storage. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, our app saves user photos on the web servers' local disks. Now we have three servers, and half the photos come back as not found depending on which server you hit. Someone suggested a shared EFS mount. Someone else said S3. Is there a real difference?

**Maya:** A big one. Object, block and file storage differ in the access model, and that model decides consistency, latency and how you pay. For photos written once and read many times by key, object storage behind a CDN is the usual answer. But let me show you why each one exists.

## Object storage
<!-- show: diagram 1 -->
**Maya:** In this sequence, a writer puts photos slash forty-two dot jpeg as a whole object. S3 stores it redundantly across zones and returns an ETag, call it e one. A reader then gets that key and receives the newest version.

**Arjun:** Wasn't S3 eventually consistent? I remember stale reads.

**Maya:** That was true before December twenty twenty. Now GET, PUT and LIST are strongly consistent for all objects. But look at the last step. The writer tries another PUT with If-Match e zero, an old ETag, and gets a four twelve, precondition failed.

**Arjun:** So strong consistency is not locking.

**Maya:** Exactly. Two writers can still overwrite each other. Conditional writes give you compare-and-set: If-None-Match star refuses to overwrite an existing key, and If-Match refuses if the ETag changed. And there are no in-place edits. Changing one byte means uploading a new version.

## Block storage
<!-- show: diagram 2 -->
**Maya:** Block storage looks like a local disk. A database process writes through a file system like ext4 or XFS, to a block device on the instance. Underneath, over the network in the same Availability Zone, is the EBS volume, replicated within that zone.

**Arjun:** So consistency is just whatever the file system gives me?

**Maya:** Yes, because one file system owns the device. That is why databases, broker logs and boot volumes live here: small random writes, in-place updates and fsync. The catch is scope. The volume lives and dies with its zone. To survive beyond it, incremental snapshots copy changed blocks to S3.

## File storage
<!-- show: diagram 3 -->
**Maya:** File storage is the shared cupboard. An instance in zone a mounts through a mount target in zone a. An instance and a container in zone b use the mount target in zone b. Both talk NFS version four point one to one shared directory tree, which tiers into Standard, infrequent access and archive classes.

**Arjun:** So that would fix our photo problem in five minutes.

**Maya:** It would work. EFS gives close-to-open consistency: what a client writes before closing a file is visible to anyone who opens it afterwards. Locks are advisory, so writers must cooperate. But it costs more per gigabyte than object storage. Use it when sharing a path is the requirement, not by default.

## Concurrency traps
<!-- show: points -->
- S3: use If-Match or If-None-Match for concurrent writers
- EBS Multi-Attach needs a cluster-aware file system
- EFS locks are advisory; writers must cooperate
- A FUSE mount over S3 does not make it a database disk
**Arjun:** Could we Multi-Attach one EBS volume to all three servers instead?

**Maya:** Only for io one and io two, only within one zone, up to sixteen Nitro instances. And ordinary file systems like ext4 and XFS will corrupt it. You need a cluster-aware file system and write ordering.

**Arjun:** What about mounting a bucket with something like Mountpoint for S3?

**Maya:** Adapters make a bucket look like a file system, but they cannot add what the API lacks. In-place edits, directory renames and symlinks are poor fits, and every operation is an HTTP request. Never run a database that way. Databases belong on block storage, and object storage holds their backups.

## Where each one sits
<!-- show: diagram 4 -->
**Maya:** This chart shows sharing left to right and latency bottom to top. They pull against each other. Instance store and EBS hold the fast, private corner at the top left. EFS is in the middle, trading some latency for many readers and writers.

**Arjun:** And S3 runs down the right side.

**Maya:** By storage class. S3 Express One Zone offers single-digit millisecond requests, S3 Standard is lower, and Glacier at the bottom takes minutes to hours to retrieve. For object storage, throughput comes from parallelism, many concurrent requests and parts, not from a faster single request.

## How you pay
<!-- show: points -->
- EBS bills provisioned capacity, used or not
- EFS bills what you store per class, plus access
- S3 bills storage, requests, retrievals and egress
- Infrequent classes add minimum durations and a 128 KB minimum size
**Arjun:** Why did our last S3 bill jump when we only added tiny thumbnails?

**Maya:** Requests are billed per call, and infrequent access classes bill a minimum of one hundred twenty-eight kilobytes per object, plus minimum storage durations of thirty, ninety or one hundred eighty days. Pack small items into larger objects, or keep them in Standard. EBS is the opposite trap: you pay for provisioned size whether you fill it or not. gp3 includes three thousand IOPS as a baseline.

## How to decide
<!-- show: diagram 5 -->
**Arjun:** So walk the chart for our photos.

**Maya:** First: random in-place writes with fsync, on one host? No, so not block. Do many hosts need the same files via a path? Kind of. But the key question: can the app use an object API instead? You control the code, so yes. Object storage.

**Arjun:** And if it could not?

**Maya:** Then file storage. For data that is read rarely and kept long, an archive class. If you need single-digit millisecond object access, S3 Express One Zone. Otherwise, the standard class. In practice most systems use all three: a database on block, uploads and backups in object storage, shared assets on a file system.

## What to remember
<!-- show: points -->
- Object: whole objects by key, cheapest, scales without planning
- Block: one machine's fast disk, for databases and logs
- File: a shared POSIX path, when sharing a path is the requirement
- Strong consistency is not locking; use conditional writes
**Arjun:** And durability? If a zone burns down?

**Maya:** S3 standard classes are designed for eleven nines and span at least three zones. One Zone classes and EBS volumes are bound to one zone, so replicate the database to another zone and keep snapshots in S3.

**Arjun:** Photos to S3 behind a CDN, database on EBS with replicas and snapshots.

**Maya:** That is it. The patterns on the main page, like conditional requests and the write-ahead log, show each piece in Go.
