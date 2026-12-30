# Timeline

## Decode

| Phase | Tokens | Windows | tok/s | Tokens per window | ms per window | Drafts accepted | Rows per window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| tool calls | 10,902 | 3,415 | 187.0 | 3.19 | 17.07 | 67% | 4.26 |
| thinking | 10,414 | 5,455 | 115.1 | 1.91 | 16.59 | 48% | 2.88 |
| answer | 1,976 | 962 | 143.1 | 2.05 | 14.36 | 53% | 3.00 |
| all | 23,292 | 9,832 | 143.3 | 2.37 | 16.54 | 58% | 3.37 |

## The way of a window that was not started ahead (8,494 windows)

| Part | ms | Share |
| --- | ---: | ---: |
| drafting before the window | 1.11 | 6% |
| hand-off to stage 0 | 0.01 | 0% |
| stage 0 works | 3.80 | 22% |
| hand-off to stage 1 | 0.04 | 0% |
| stage 1 works | 6.15 | 35% |
| hand-off to the host | 0.01 | 0% |
| host works, tokens known | 6.30 | 36% |
| commit sent | 0.00 | 0% |
| drafter catches up | 0.05 | 0% |
| until the next window | 0.00 | 0% |
| **together** | **17.47** | |

## Work and waiting during decode

| Process | Works | Waits | ms of work per window |
| --- | ---: | ---: | ---: |
| stage-0 | 28% | 72% | 4.59 |
| stage-1 | 43% | 57% | 7.14 |
| host | 39% | 61% | 6.40 |
| drafter | 10% | 90% | 1.69 |

Cards at work at the same time: 0: 6%, 1: 78%, 2: 16%.

## Windows started ahead

| Phase | Started for the next window | of them right | ms until known: started ahead | not started ahead |
| --- | ---: | ---: | ---: | ---: |
| tool calls | 52% | 50% | 10.75 | 19.37 |
| thinking | 11% | 47% | 8.88 | 16.97 |
| answer | 18% | 40% | 7.88 | 14.80 |
| all | 26% | 49% | 10.17 | 17.46 |

## Prefill, by the place in the prompt

us per token. 'One every': the pace of the chunks; when no stage is near it, the host sets it.

| Tokens before the chunk | Chunks | One every | stage-0 | stage-1 |
| --- | ---: | ---: | ---: | ---: |
| 0K to 16K | 151 | 186.6 | 103.4 | 87.4 |
| 16K to 32K | 16 | 103.1 | 102.0 | 86.0 |
| 32K to 64K | 32 | 107.1 | 105.9 | 92.0 |
| 64K to 96K | 32 | 143.3 | 116.7 | 154.9 |
| 96K to 128K | 32 | 166.2 | 123.2 | 167.0 |
| 128K to 192K | 96 | 904.6 | 184.8 | 217.9 |
| over 192K | 5 | 1421.2 | 246.7 | 270.6 |

## Requests

155 requests: prefill 127.0 s for 629,017 new tokens, decode 164.5 s, between requests 31.3 s (median 173 ms).
