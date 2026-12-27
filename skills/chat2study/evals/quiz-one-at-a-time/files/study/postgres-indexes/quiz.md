# Quiz

### 1. Which index suits `status = 'open' AND created_at >= '2026-03-01'`, and why?

<details><summary>Answer</summary>

`(status, created_at)`. Open orders sit together, sorted by date, so Postgres reads one slice. [T4]
</details>

Result: got it, 2026-03-03

### 2. A colleague adds an index on `email`, but `WHERE lower(email) = 'a@b.c'` is still slow. What is going on?

<details><summary>Answer</summary>

The index stores `email`, not `lower(email)`, so it cannot be used for that filter. Index the expression, or store the value in lower case. [T2]
</details>

Result: missed, 2026-03-03
