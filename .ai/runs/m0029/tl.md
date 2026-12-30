# Timeline

## Decode

| Phase | Tokens | Windows | tok/s | Tokens per window | ms per window | Drafts accepted | Rows per window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| tool calls | 11,713 | 3,277 | 169.5 | 3.57 | 21.08 | 70% | 4.67 |
| thinking | 10,181 | 5,166 | 114.3 | 1.97 | 17.24 | 51% | 2.89 |
| answer | 2,067 | 1,006 | 135.1 | 2.05 | 15.21 | 52% | 3.04 |
| all | 23,961 | 9,449 | 138.1 | 2.54 | 18.36 | 61% | 3.52 |

## The way of a window that was not started ahead (9,339 windows)

| Part | ms | Share |
| --- | ---: | ---: |
| drafting before the window | 1.28 | 7% |
| hand-off to stage 0 | 0.01 | 0% |
| stage 0 works | 4.01 | 22% |
| hand-off to stage 1 | 0.02 | 0% |
| stage 1 works | 6.45 | 35% |
| hand-off to the host | 0.01 | 0% |
| host works, tokens known | 6.50 | 35% |
| commit sent | 0.09 | 0% |
| drafter catches up | 0.03 | 0% |
| until the next window | 0.00 | 0% |
| **together** | **18.39** | |

## Work and waiting during decode

| Process | Works | Waits | ms of work per window |
| --- | ---: | ---: | ---: |
| stage-0 | 22% | 78% | 4.00 |
| stage-1 | 35% | 65% | 6.44 |
| host (with drafting) | 42% | 58% | 7.79 |

Cards at work at the same time: 0: 1%, 1: 99%.

## Prefill, by the place in the prompt

us per token. 'One every': the pace of the chunks; when no stage is near it, the host sets it.

| Tokens before the chunk | Chunks | One every | stage-0 | stage-1 |
| --- | ---: | ---: | ---: | ---: |
| 0K to 16K | 151 | 192.0 | 102.3 | 88.7 |
| 16K to 32K | 16 | 102.4 | 101.2 | 85.5 |
| 32K to 64K | 32 | 106.0 | 104.8 | 91.4 |
| 64K to 96K | 32 | 143.1 | 115.7 | 154.8 |
| 96K to 128K | 32 | 165.3 | 122.4 | 166.2 |
| 128K to 192K | 96 | 938.7 | 184.9 | 216.9 |
| over 192K | 5 | 1859.0 | 247.8 | 263.7 |

## Requests

155 requests: prefill 126.8 s for 629,058 new tokens, decode 175.4 s, between requests 33.1 s (median 169 ms).
