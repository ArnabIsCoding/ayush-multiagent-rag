## conclusion

The proof of concept is functionally viable: the coordinator reaches three specialist workers, preserves fixture citations, caches repeated queries, and abstains when the fixture corpus has no evidence. It is a poor production design on a typical student laptop because it starts six containers and performs three network/database lookups per uncached query.

## Illustrative numbers only

| Measurement | value | Interpretation |
| --- | ---: | --- |
| Stack startup | 75 s | Too slow for a classroom demo that starts on demand |
| First cited answer p95 | 3.8 s | Above an illustrative 2 s interactive budget |
| Cached answer p95 | 110 ms | Cache helps repeated requests only |
| Idle memory across containers | 2.4 GiB | Too high for devices close to the 8 GiB available-RAM floor |
| Worker/container count | 6 | Operational overhead outweighs fixture-corpus benefits |
