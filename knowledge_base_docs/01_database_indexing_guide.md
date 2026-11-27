# Database Indexing Guide

## Purpose
An index is an auxiliary data structure that helps a database locate rows without scanning an entire table. It speeds up selected reads, but consumes storage and adds work to INSERT, UPDATE, and DELETE operations.

## Core index types in PostgreSQL
- **B-tree:** Default choice; equality, range comparisons, sorting, and prefix-like ordered access.
- **Hash:** Equality comparisons.
- **GIN:** Useful for values containing multiple components, such as arrays, JSONB and full-text search.
- **GiST / SP-GiST:** Extensible structures for geometric, range, and other specialized search.
- **BRIN:** Compact summaries for very large tables whose values correlate with physical row order.

## Practical examples
```sql
-- Equality lookup
CREATE INDEX idx_users_email ON users (email);

-- Multi-column access: design around real predicates and sort order
CREATE INDEX idx_orders_user_created
ON orders (user_id, created_at DESC);

-- Partial index: index only active records
CREATE INDEX idx_active_users_email
ON users (email)
WHERE status = 'active';

-- Expression index
CREATE INDEX idx_users_lower_email
ON users (lower(email));
```

## How to choose
1. Start from frequent, slow queries—not from a desire to index every column.
2. Identify WHERE, JOIN, ORDER BY and GROUP BY patterns.
3. Consider selectivity and column order for composite indexes.
4. Avoid redundant indexes.
5. Measure write overhead and index size as well as read latency.

## Verify
Use `EXPLAIN` and `EXPLAIN (ANALYZE, BUFFERS)` on representative queries. `ANALYZE` executes the statement, so use care with modifying statements and production data. A sequential scan is not automatically bad; for small tables or queries returning many rows it can be cheaper.

## RAG project connection
Your knowledge base may use relational indexes for document metadata filters (owner_id, source_type, created_at) and a vector index for semantic retrieval. These solve different problems.

## Source
PostgreSQL official documentation: https://www.postgresql.org/docs/current/indexes.html
