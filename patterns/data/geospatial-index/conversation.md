# Geospatial Index

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the geospatial index pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Drivers near me
<!-- show: title -->
**Arjun:** Maya, our ride matching service loops over every driver, computes the distance to the rider, and keeps the ones within two kilometres. It was fine in testing. In a real city we have around a hundred thousand active drivers and thousands of queries per second, and the CPU is melting.

**Maya:** That loop is order N per query, and almost all of the work is wasted on drivers on the other side of the city. Multiply that by thousands of queries a second and you get exactly what you're seeing.

**Arjun:** Can't I just add a database index on latitude and longitude?

**Maya:** A B-tree on latitude narrows you to a thin stripe around the whole world, not a small area. And the two-column range query still scans that stripe. On top of that, positions change every few seconds, so whatever you build has to make updates cheap, not just lookups.

## How a geohash works
<!-- show: points -->
- Halve longitude, then latitude, alternating, one bit each time
- Every five bits become one base thirty-two character
- Each extra character makes the cell thirty-two times smaller
- A shared prefix means the same larger cell
**Maya:** The fix is to chop the world into cells and only look near the query. A geohash does that with a string. You split the longitude range in half: east is one, west is zero. Then the latitude range, alternating. Every five bits become one character.

**Arjun:** So a longer string is a smaller cell?

**Maya:** Exactly. Each character shrinks the cell thirty-two fold, and a shared prefix means the same bigger cell. One string encodes a cell at every zoom level. At seven characters, the repo's default storage precision, a cell is about a hundred and fifty metres across. At five characters, it's roughly five kilometres.

## Updates and queries
<!-- show: diagram 1 -->
**Maya:** The diagram has two paths. On top, an update. The driver's position is encoded at the storage precision. If the prefix hasn't changed, you just update the stored position. If it has, you move the driver ID between cells, but only for the prefix lengths that actually changed.

**Arjun:** And the query path below it?

**Maya:** For a two kilometre radius, choose the finest cell that's at least two kilometres tall and wide. That's five characters, about four point nine kilometres. Take the rider's own cell plus its eight neighbours, wrapping at the date line. Skip neighbours outside the circle's bounding box. Then run the exact haversine distance on the survivors, sort, and apply the limit.

**Arjun:** What's the branch off to the side, full scan?

**Maya:** If the circle reaches a pole, or no cell size fits, the index falls back to scanning everything. Slower, but still correct.

## Why the neighbours matter
<!-- show: points -->
- A rider near a cell edge has close drivers next door
- Own cell only missed about a third of results in the demo
- A cell at least one radius wide means a three by three block covers it
**Arjun:** Why bother with neighbours? If the cell is bigger than the radius, the own cell should be enough.

**Maya:** That's the most common mistake. A cell is just a bucket. A rider fifty metres from the eastern edge has drivers a hundred metres away that live in the cell to the east. In the demo, searching only the own cell misses thirty-three point four per cent of results, and four hundred and seventy-four out of five hundred queries lose at least one driver.

**Arjun:** Wow. And why exactly eight neighbours, not more?

**Maya:** Because the cell is at least one radius wide, the circle can reach at most one cell beyond yours in each direction. So the three by three block always covers it.

## What the Go demo does
<!-- show: points -->
- One hundred thousand drivers in a Bengaluru sized box
- Index examines about two thousand four hundred, not one hundred thousand
- Forty-two times fewer distance computations
- About nineteen per cent of thirty metre moves change cell
**Maya:** The example indexes one hundred thousand seeded drivers and runs five hundred queries with a two kilometre radius. Brute force examines all hundred thousand per query. The index, through the Nearby Stats function, examines about two thousand three hundred and fifty, from roughly three and a half cells after pruning, to return about four hundred real results. That's forty-two times fewer distance computations, and the answers match brute force.

**Arjun:** What about the live updates?

**Maya:** Every driver moves up to thirty metres, twice. About nineteen per cent of updates move a driver to a different storage cell. The rest are a single map write. Finally, a rider just west of the date line finds a driver just east of it, two hundred and thirteen metres away, through the wrapped east neighbour.

## Where geohash hurts
<!-- show: points -->
- Cells are rectangles that shrink toward the poles
- Two points metres apart can have totally different hashes
- Dense downtown cells versus empty suburbs
- Hot cells like airports become hot shards
**Arjun:** So what are the weak spots?

**Maya:** A few. Cells narrow with latitude, so the code picks the cell size using the circle's most poleward latitude, and near the poles it gives up and scans. Two points a few metres apart can have completely different hashes if they straddle a cell edge, the equator or the date line, so a shared prefix is not the same as nearness.

**Arjun:** And density?

**Maya:** A downtown cell can hold thousands of drivers while a suburban one is empty. A fixed precision is too coarse in one place and too fine in another. If you shard by cell, an airport or a stadium becomes a hot partition. Also, the demo doesn't expire drivers that stop reporting. That's left to the caller with Remove.

## Alternatives
<!-- show: points -->
- Quadtree: adapts cell size to density
- S2: works everywhere, including the poles
- H3 hexagons: uniform neighbours, great for per cell counts
- R-tree: shapes and polygons that rarely change
**Arjun:** When would you pick something else?

**Maya:** A quadtree when density varies a lot, since it only splits busy cells, though it's harder to distribute. S2, which Google Maps and MongoDB use, when you need correctness everywhere, poles included. H3 from Uber when you aggregate per cell, like surge pricing, because every hexagon has six equally distant neighbours. And an R-tree, as in PostGIS, for polygons and delivery zones that don't move every few seconds.

**Arjun:** And Redis?

**Maya:** Redis GEO runs essentially this algorithm: a sorted set with a geohash score, own cell plus eight neighbours, then a distance filter.

## What to remember
<!-- show: points -->
- Bucket points by cell, search only nearby cells
- Always include the eight neighbours
- Exact distance filter on the candidates
- Updates move an ID only when its cell changes
**Arjun:** Let me sum up. Encode positions as geohashes, bucket by cell, search the own cell plus eight neighbours at a cell size bigger than the radius, then filter by real distance. Updates are cheap because most moves stay in the same cell.

**Maya:** That's the whole pattern. Just remember it's a grid of rectangles, so watch the poles, the date line and hot cells. The sharding and presence patterns on the main page pair naturally with it.
