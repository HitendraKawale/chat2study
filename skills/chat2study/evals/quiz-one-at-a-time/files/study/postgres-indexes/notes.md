# Why Postgres ignored the index

## Ideas to keep

- An index on a column does not help a filter on a function of that column. [T2]
- Put the equality column first and the range column second. [T4]
