# Timeline

## Decode

| Phase | Tokens | Windows | tok/s | Tokens per window | ms per window | Drafts accepted | Rows per window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| thinking | 2,999 | 1,104 | 165.2 | 2.72 | 16.44 | 59% | 3.90 |
| answer | 391 | 63 | 289.3 | 6.21 | 21.45 | 88% | 6.90 |
| all | 3,390 | 1,167 | 173.8 | 2.90 | 16.71 | 62% | 4.06 |

## The way of a window that was not started ahead (1,165 windows)

| Part | ms | Share |
| --- | ---: | ---: |
| drafting before the window | 1.33 | 8% |
| hand-off to stage 0 | 0.01 | 0% |
| stage 0 works | 3.65 | 22% |
| hand-off to stage 1 | 0.01 | 0% |
| stage 1 works | 5.74 | 34% |
| hand-off to the host | 0.01 | 0% |
| host works, tokens known | 5.90 | 35% |
| commit sent | 0.04 | 0% |
| drafter catches up | 0.03 | 0% |
| until the next window | 0.00 | 0% |
| **together** | **16.71** | |

## Work and waiting during decode

| Process | Works | Waits | ms of work per window |
| --- | ---: | ---: | ---: |
| stage-0 | 22% | 78% | 3.65 |
| stage-1 | 34% | 66% | 5.74 |
| host (with drafting) | 43% | 57% | 7.26 |

Cards at work at the same time: 0: 0%, 1: 100%.

## Requests

2 requests: prefill 0.9 s for 64 new tokens, decode 19.5 s, between requests 0.0 s (median 49 ms).
