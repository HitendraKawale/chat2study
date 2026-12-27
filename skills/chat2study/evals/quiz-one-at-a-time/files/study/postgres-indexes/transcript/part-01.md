## T1 user

the index on created_at is ignored by WHERE date(created_at) = '2026-03-01'

## T2 assistant

The index stores created_at, not date(created_at). Use a range on the plain column: created_at >= '2026-03-01' AND created_at < '2026-03-02'.

## T3 user

which column goes first with status

## T4 assistant

The one you test with = goes first: (status, created_at). All open orders then sit together, sorted by date.
