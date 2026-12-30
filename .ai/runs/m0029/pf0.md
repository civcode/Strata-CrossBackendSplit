# Timeline

## Decode

| Phase | Tokens | Windows | tok/s | Tokens per window | ms per window | Drafts accepted | Rows per window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| thinking | 49 | 23 | 152.8 | 2.13 | 13.94 | 68% | 2.65 |
| all | 49 | 23 | 152.8 | 2.13 | 13.94 | 68% | 2.65 |

## The way of a window that was not started ahead (22 windows)

| Part | ms | Share |
| --- | ---: | ---: |
| drafting before the window | 1.12 | 8% |
| hand-off to stage 0 | 0.01 | 0% |
| stage 0 works | 2.97 | 21% |
| hand-off to stage 1 | 0.01 | 0% |
| stage 1 works | 4.91 | 35% |
| hand-off to the host | 0.01 | 0% |
| host works, tokens known | 5.01 | 36% |
| commit sent | 0.03 | 0% |
| drafter catches up | 0.02 | 0% |
| until the next window | 0.00 | 0% |
| **together** | **14.09** | |

## Work and waiting during decode

| Process | Works | Waits | ms of work per window |
| --- | ---: | ---: | ---: |
| stage-0 | 21% | 79% | 2.94 |
| stage-1 | 35% | 65% | 4.87 |
| host (with drafting) | 44% | 56% | 6.08 |

Cards at work at the same time: 0: 0%, 1: 100%.

## Prefill, by the place in the prompt

us per token. 'One every': the pace of the chunks; when no stage is near it, the host sets it.

| Tokens before the chunk | Chunks | One every | stage-0 | stage-1 |
| --- | ---: | ---: | ---: | ---: |
| 0K to 16K | 8 | 101.0 | 99.4 | 83.4 |
| 16K to 32K | 8 | 103.1 | 101.5 | 85.8 |
| 32K to 64K | 16 | 107.2 | 105.6 | 91.9 |
| 64K to 96K | 16 | 117.7 | 117.0 | 107.2 |
| 96K to 128K | 16 | 124.5 | 123.7 | 118.0 |
| 128K to 192K | 32 | 172.8 | 172.1 | 149.0 |
| over 192K | 2 | 209.2 | 209.0 | 179.2 |

## Requests

2 requests: prefill 28.1 s for 199,822 new tokens, decode 0.3 s, between requests 0.4 s (median 386 ms).
