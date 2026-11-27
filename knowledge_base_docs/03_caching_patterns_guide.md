# Caching Patterns Guide

## Why cache?
Caching stores reusable results closer to the application to reduce repeated work, latency, and load on a primary data source. A cache is an optimization—not the authoritative source of truth.

## Common patterns
- **Cache-aside (lazy loading):** Read cache; on miss read database and populate cache. On write, update database and invalidate or refresh the key.
- **Read-through:** Cache layer loads missing data from the source.
- **Write-through:** Writes update cache and backing store together through the cache layer.
- **Write-behind:** Cache accepts writes and persists them asynchronously; faster but introduces durability and consistency risks.

## Cache-aside example
```text
GET /documents/123
  -> GET cache:document:123
  -> hit: return cached value
  -> miss: SELECT document from database
  -> SET cache:document:123 with TTL
  -> return document
```

## Important design questions
- **TTL:** How long may an entry remain before expiring?
- **Invalidation:** Which writes make a cached value stale?
- **Stampede:** What happens when many requests miss the same popular key?
- **Negative caching:** Should not-found results be cached briefly?
- **Hot keys:** Can one key overload a cache node?
- **Memory policy:** What should be evicted when memory is full?

## Practical safeguards
Use bounded TTLs, explicit invalidation on updates, request coalescing or locks for hot misses, sensible key namespaces, and metrics for hit rate, miss rate, evictions, memory, and latency. Avoid caching sensitive data without an access-control and deletion strategy.

## RAG project connection
Cache document metadata and repeated query results only when authorization and freshness are preserved. Include user/tenant scope in cache keys; never let one user's cached retrieval leak to another.

## Source
Redis cache-aside guide: https://redis.io/docs/latest/develop/use-cases/cache-aside/
