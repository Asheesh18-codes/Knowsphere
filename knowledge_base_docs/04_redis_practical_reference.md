# Redis Practical Reference for Backend Projects

## What Redis is commonly used for
Redis is an in-memory data store often used for caching, rate limiting, ephemeral state, queues, counters, and coordination. Choose data structures based on access patterns.

## Useful structures
- **String:** Simple values, counters, serialized cache entries.
- **Hash:** Field-value records.
- **List:** Ordered items and simple queue workflows.
- **Set:** Unique membership.
- **Sorted Set:** Ranking and time/score ordered data.
- **Stream:** Append-oriented event data with consumer groups.

## Commands to know
```redis
SET cache:doc:123 '{"title":"Indexing"}' EX 300
GET cache:doc:123
TTL cache:doc:123
DEL cache:doc:123
HSET user:42 name "Asha" plan "free"
HGETALL user:42
INCR rate:user:42
```

## Cache-aside rules of thumb
- Set TTLs deliberately rather than allowing unbounded growth.
- Invalidate keys when source data changes.
- Design keys with clear namespaces and tenant boundaries.
- Consider stampede protection for popular keys.
- Monitor memory, evictions, hit ratio, command latency, and connection saturation.

## Failure handling
Decide what happens if Redis is unavailable. For non-critical cache reads, the application may fall back to the database with rate limits or load shedding. Do not silently turn a cache outage into an uncontrolled database overload.

## Source
Redis cache-aside documentation: https://redis.io/docs/latest/develop/use-cases/cache-aside/
Redis commands: https://redis.io/docs/latest/commands/
