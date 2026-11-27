# SQL Query Performance and EXPLAIN

## A repeatable tuning workflow
1. Capture the exact slow query and realistic parameter values.
2. Check table size, row counts, constraints, and existing indexes.
3. Run `EXPLAIN` to inspect the planner's intended plan.
4. Run `EXPLAIN (ANALYZE, BUFFERS)` in a safe environment to inspect actual execution and I/O.
5. Compare estimated rows with actual rows; large differences can indicate stale statistics or skew.
6. Change one thing at a time, then benchmark again.

## Plan concepts
- **Seq Scan:** Reads the table; often sensible for small tables or broad result sets.
- **Index Scan:** Uses an index to find rows, then fetches table data.
- **Index Only Scan:** Can answer from the index when visibility information permits.
- **Bitmap Scan:** Combines candidate row locations before visiting table pages.
- **Nested Loop / Hash Join / Merge Join:** Different join strategies selected based on data size, ordering, and estimates.
- **Sort:** May be avoidable with a suitable index, but an index is not always cheaper.

## Example
```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, title
FROM documents
WHERE owner_id = 42
ORDER BY created_at DESC
LIMIT 20;
```

## Common mistakes
- Optimizing with tiny test data only.
- Assuming every index is used.
- Ignoring writes, cache state, concurrency, and p95 latency.
- Comparing runs with different data or parameters.
- Treating one benchmark as proof of a general improvement.

## Source
PostgreSQL EXPLAIN documentation: https://www.postgresql.org/docs/current/using-explain.html
