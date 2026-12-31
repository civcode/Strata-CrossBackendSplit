# Mistral mixed split: architecture specification

28 December 2026

## 1. Scope

The mixed split runs one copy of Mistral 5 Nano (NemoChonk-Nano-95B-A7B) across several graphics cards, NVIDIA and AMD in any order. Each card holds a contiguous range of layers in its own process. The processes pass intermediate rows through shared memory.

**Status:** draft. Code is being written on `mistral/…` branches and has not run on a GPU yet. The one-card comparison with Qwen (M0) decides whether the split is continued.

**Base:** upstream Strata 0.2.44 (`464a7bde8`), engine `ncx` in `engine/src/nemochonk/ncx`, branch `feat/mistral-split`.

**Goals**

- Keep every expert in VRAM for a build that does not fit on one card.
- Support two cards first, three with the same code. The vendor of each stage is a launch setting, not a design assumption.
- Leave a build without `STRATA_MIXED_SPLIT` identical to upstream.
- Read layer count and row size from the model, so that another NemoChonk size is not ruled out by the seam.

**Version 1 leaves out**

- Several requests at once, and experts in RAM or on SSD.
- Pipelined draft windows (section 7 reserves the interface).
- Splitting experts of one layer across cards.

The words **must** and **must not** mark requirements. Numbers marked *estimate* are calculated, not measured.

## 2. Basis: the Qwen mixed split

This design is the Qwen mixed split, attached to a different engine. Roles, terms, protocol and shared memory carry over. The hooks do not, because Mistral never runs through `generate.cpp`, `verify.cpp` or `prefill.cpp`.

| Qwen split | Mistral split | Change |
| --- | --- | --- |
| `SharedRegion` (memfd, page-aligned slots) | same | New slot table (section 5) |
| `RemoteFrontStage`, `serve_front`, `FrontBackend` | same | Protocol 9: identity per stage (section 6) |
| `WorkerProcess` (socket on descriptor 3, never signalled) | same | Also passes environment variables |
| `FrontSessionBook`, `HostCheckpoints` | same | None planned |
| `Verifier::set_front`, `Prefill::set_remote_in` | hook inside `Engine::forward` | One place instead of two |
| HIP host drives several AMD cards | one process per card | `ncx` opens only device 0 |
| `--front-exe`, `--front-layers`, `--front-arg` | same names, repeatable | Once per worker |
| `STRATA_MIXED_SPLIT` build option | same | None |
| Two prompt row buffers, chunk read ahead | same | Milestone M5 |
| Pipelined windows (`PlRun`, `PlCommit`, `PlUndo`) | same messages | Milestone M7 |

**Lessons built in from the start**

- **The last stage is the host.** Head, drafter, sampling and serve loop stay together, so only rows and short messages cross (`.ai/SEAM.md`).
- **The host decides which checkpoints exist.** Its list travels with every snapshot. A worker that evicted on its own once lost a checkpoint the host still held (report 0090).
- **Every link call is one locked exchange.** Two threads on one socket broke long prompts (report 0153).
- **Saved state leaves an AMD card through pinned memory only** (`.ai/HARDENING.md`).
- **`HSA_ENABLE_SDMA=0` in every process** that touches a GPU.

## 3. System overview

```mermaid
flowchart TB
  SRV["Strata server<br/>unchanged, stdin and stdout"] <--> H
  S0["Stage 0: worker<br/>token embedding, first layers, their experts<br/>own K/V, state, checkpoints"]
  S1["Stage 1: worker, only with three cards<br/>middle layers, their experts<br/>own K/V, state, checkpoints"]
  H["Last stage: host<br/>last layers, their experts, head, drafter, sampling<br/>serve loop, checkpoint list"]
  S0 == "rows (SharedRegion)" ==> S1
  S1 == "rows (SharedRegion)" ==> H
  H -. "FrontLink, one socket per worker" .-> S0
  H -. "FrontLink" .-> S1
```

Thick lines are rows in shared memory, dotted lines are control messages. With two cards, stage 0 passes its rows straight to the host.

The chain has N stages, numbered in layer order. Stages 0 to N−2 are workers and stage N−1 is the host. Version 1 supports N = 2, and N = 3 follows with the same code.

- **Rows** travel from each stage to the next through shared memory.
- **Control** goes from the host to every worker over its own socket. For each step the host calls the workers in layer order, then runs its own layers.
- **Each process must see exactly one card**, set with `CUDA_VISIBLE_DEVICES` or `HIP_VISIBLE_DEVICES`.
- **All processes must be built from the same commit.** The two builds differ only in CUDA or HIP.

| Setup | Stage 0 | Stage 1 | Host |
| --- | --- | --- | --- |
| Two AMD cards | R9700 | – | R9700 |
| Mixed, two cards | RTX 4070 Ti SUPER | – | R9700 |
| Mixed, three cards | RTX 4070 Ti SUPER | R9700 | R9700 |

The two-AMD setup comes first. It can be compared bit for bit with one card, and it is the baseline the mixed setups must beat.

## 4. Stage model

A stage is a half-open range `[begin, end)` of positions in the model’s layer list (`pack.layer_ids`). The ranges of all stages must cover the list once, in order, without gaps. An ISTA-DASLab GGUF has 40 such blocks, 28 of them with experts.

### What each stage holds

| Part | First stage | Middle stage | Host |
| --- | --- | --- | --- |
| Token embedding, 1.5 GiB in RAM | yes | no | yes, for the drafter |
| Layers, routers, shared experts of its range | yes | yes | yes |
| Routed experts of its range, all in VRAM | yes | yes | yes |
| Recurrent state (GDP) of its range | yes | yes | yes |
| Attention cache (DSA) of its range | yes | yes | yes |
| Final norm and output head | no | no | yes |
| DMTP5 drafter | no | no | yes |
| Token history and checkpoint parts | yes | yes | yes, plus the checkpoint list |

### Narrowing the model

After `pack.open`, a stage must reduce the model description to its own range:

1. Keep only its entries in `layer_ids` and `moe_ids`.
2. Keep only its experts, 512 per expert layer.
3. Set the expert section size to the sum of the remaining experts.

The rest of `ncx` then sees a smaller model. Expert numbers become local to the stage, so tables, the layer count check and full-VRAM loading work without further hooks. Routing priors are assigned while the file is opened, so they stay correct.

### Where a cut may go

- Only between two entries of the layer list, never between the attention and expert parts of one block.
- At least one layer per stage.
- For Strata’s own packs (Ultra, Compact), a stage must first apply the residual write that `ncx` normally merges into the next layer. GGUF builds do not defer this write.
- Strata packs also load their expert section in one piece. A stage needs per-expert loading there, which is why version 1 targets the GGUF builds.

## 5. Hand-off

Exactly one tensor crosses a cut: the residual streams `d_streams`, after the last layer of a stage and before the first layer of the next.

| Property | Value |
| --- | --- |
| Shape | `[T, 3, 3072]`: tokens, streams, width |
| Type | 32-bit float, little-endian, no conversion |
| Size per token | 36,864 bytes (36 KiB) |

The identity carries the stream count and width as `hc` = 3 and `n_embd` = 3072. A stage must compare them with its model, not assume them.

### Shared memory layout

The host creates one `SharedRegion` for the whole chain and sends its descriptor with each hello. Hop *h* joins stage *h* to stage *h*+1 and owns four slots:

| Slot | Content | Size | Used from |
| --- | --- | --- | --- |
| 4*h* | Window rows, up to 8 tokens | 288 KiB | M2 |
| 4*h* + 1 | Ready word | one page | M2 |
| 4*h* + 2 | Prompt rows, buffer A | 72 MiB at 2,048 tokens | M2 |
| 4*h* + 3 | Prompt rows, buffer B | 72 MiB at 2,048 tokens | M5 |

Two stages need about 144 MiB, three about 288 MiB. Each process registers the slots it uses as pinned memory with its own GPU runtime. No device pointer, stream or event crosses.

### Synchronisation in version 1

1. The writing stage queues a copy of its rows to the slot and waits for its GPU stream.
2. It stores the window’s sequence number in the ready word, then answers the host.
3. The reading stage checks the sequence number before it copies the rows to its card.

A wrong number is a protocol error, never a reason to wait. Waiting for the ready word on the GPU, as the Qwen split does, comes with the pipelined windows.

**Transfer time** (*estimate*, at the theoretical 7.9 GB/s of PCIe 4.0 x4): 37 µs for a full 8-token window, 9.6 ms for a 2,048-token chunk.

## 6. Control protocol

FrontLink stays as it is: one local stream socket per worker, one request at a time, one reply per request. Rows never travel on it.

### Identity (protocol 12)

Host and worker must agree on every field before the first window. Any difference refuses the start.

| Field | Status | Meaning |
| --- | --- | --- |
| `protocol` | 12 | Both builds speak the same version |
| `model_fingerprint` | changed | `ncx` has no `index.txt`: use the file size and a hash of the file header |
| `n_layers` | kept | Layer list length of the whole model |
| `layer_begin`, `layer_end` | new, replace `front_end` | The worker’s range |
| `stage`, `n_stages` | new | Its place in the chain, which gives its slots |
| `hc`, `n_embd` | kept | 3 and 3072 |
| `max_rows` | kept | Rows in a window slot: 8 |
| `chunk_rows` | new | Rows in a prompt buffer |
| `max_context`, `kv_type` | kept, new | Same context and cache format on every stage |
| `build_id` | new | Commit both programs were built from |

The Qwen worker keeps protocol 8 on its own branch. The two never connect to each other.

### Operations

| Message | Worker action in `ncx` | Version 1 |
| --- | --- | --- |
| `Hello` | Compare identity, map and pin its slots | yes |
| `Run` (T, pos, tokens) | T = 1: plain step. T > 1: check window with `record_hist` on. Write window rows | yes |
| `Commit` (n) | `launch_gdp_commit` for n rows, then position = window start + n | yes, for T > 1 |
| `Prefill` (n, pos, last, tokens) | `forward` with `record_hist` off. Write prompt rows | yes |
| `Session` Reset | `Engine::reset`, clear history | yes |
| `Session` Snapshot, Restore | `ncx_ckpt_save`, `ncx_ckpt_restore` on its own layers | yes |
| `Session` Abandon | Position back to the window start | yes |
| `Session` Park, Unpark, Drop | Whole conversation to and from RAM | M6 |
| `PfStart`, `PfWait` | Read a prompt chunk ahead | M5 |
| `PlRun`, `PlCommit`, `PlUndo` | Pipelined windows | M7 |
| `Images` | The encoder's rows for the new pictures of a prompt, from the host to the first stage only. Valid until the next Reset or Restore | since handoff m0006 |
| Steer, `Mtp*` | – | refused with an error |
| `Shutdown` | Finish GPU work, exit with 0 | yes |

### Rules

- **A one-token window needs no commit.** It has already advanced the state, so the worker commits it by itself. This saves a round trip on plain steps.
- **Every window with T > 1 ends** with exactly one Commit, or with an operation that drops it.
- **`Run` and `Prefill` must continue the session exactly.** `FrontSessionBook` refuses any position that does not match the tokens it holds.
- **Tokens go to every worker,** although only stage 0 embeds them. The others need them for their checkpoint keys.
- **A refused operation leaves the link open** and the host decides. A transport error closes it for good.

## 7. Execution

### Writing: one draft window

```mermaid
sequenceDiagram
  participant L as Host loop
  participant W as Worker
  participant M as Shared memory
  participant C as Host card
  Note over L: Drafts up to 7 tokens
  L->>W: Run (T, position)
  Note over W: Runs its layers
  W->>M: Rows, ready word
  W-->>L: Reply
  M->>C: Reads rows
  Note over C: Runs layers and head
  C-->>L: Model choices
  Note over L: Keeps n tokens
  L->>W: Commit (n)
  W-->>L: Reply
```

The host commits its own layers at the same point. With three stages, the host sends Run to stage 0, waits, sends it to stage 1, waits, and then runs its own layers. Commit follows the same order.

- A window holds the current token plus up to 7 drafts, 8 rows in all. That is the engine’s own limit (`HIST_SLOTS`).
- Drafts come from upstream’s sources, unchanged: expected output, repeated text from the conversation, and the DMTP5 drafter. All three run on the host.
- **A wrong draft needs no undo.** A check window only records its inputs. The recurrent state changes at Commit, and only for the kept tokens. Attention rows beyond the kept position are overwritten later.

### Reading a prompt

1. The host sends a chunk to stage 0 with `Prefill`.
2. Each stage runs the chunk and writes its rows. The host runs last.
3. The host updates its drafter from its own final rows.
4. The host requests a checkpoint where upstream would save one.

All stages must use the same chunk size, set explicitly with `--tmax`. Version 1 uses 2,048 tokens. Without the option, `ncx` picks a value per card: 2,048 on the RTX 4070 Ti SUPER, and 1,024 or 4,096 on the R9700.

With all experts in VRAM, `ncx` reads prompts through the ordinary `forward`. The complex paged path (`prefill_super_chunks`) must stay off in a split.

### Later: working in parallel

In version 1 the cards take turns. Two extensions let them overlap, both taken from the Qwen split:

- **Prompt read-ahead (M5, written):** the host sends the whole prompt to every worker (`AheadBegin`). Each worker reads its chunks on a thread of its own; chunk *c* lies in buffer *c* mod 2 of a hop. A writer waits until the reader has taken chunk *c* - 2, a reader until chunk *c* is written, both before a chunk starts. So three stages work on three chunks. Checkpoints are part of the plan and saved in passing; the host's own `Snapshot` then only says which ones it still holds. `AheadEnd` waits for the last chunk, or after a stop for the one that has begun.
- **Windows started ahead (M7, written):** while the server writes, the host sends no messages. It puts commands (`Run`, `Ahead`, `Commit`, `Undo`, `End`) into a ring in shared memory, and every worker carries them out in order on a thread of its own. `Ahead` starts window *w*+1 on the guess that all drafts of *w* and the token after them are right. At most two windows are undecided.
  - **Way back:** before `Ahead` a worker copies its recurrent state and the inputs of window *w* on the card (about 1.1 MiB per recurrent layer), then keeps *w* whole. `Undo` n puts the copy back and keeps n rows of *w*. A worker that has not begun the wrong window skips it. The host needs no way back: it only runs windows whose guess was right.
  - **Drafts:** while the workers compute, the host's card is free. It goes on drafting behind window *w*: from copied text, else with the drafter's chain of at most 7 steps. A guess must be at least 30% likely (`NCX_OVERLAP_MTP_MIN_CHANCE`).
  - **Same tokens:** every row that counts goes through the same kernels as without it. Off unless `NCX_OVERLAP_MTP=1`.
- **The drafter on any card (M8, written):** with `--draft-exe EXE --draft-gpu CARD` the MTP drafter is a process of its own (`ncx draft-worker`), as the picture encoder is. It holds the draft block with all 512 experts, its cells and the output head, about 2.2 GiB, and no layers. Without the options it stays in the host's process.
  - **The host decides everything.** It sends commands through a ring in shared memory (`draft_link.hpp`): `Begin`, `Note`, `Cells`, `Step`, `Save`, `Load`. Each one names the position it works at, so the drafter cannot fall out of step. The rows of the last layer travel in the same memory.
  - **Why not a thread in the first worker, as for Qwen:** the draft steps switch settings of `ncx` that hold for the whole process, and share its work buffers with the layers. A process of its own needs neither locks nor a second set of buffers in the worker, and works on any card, also on one without layers.
  - **On the first card with windows started ahead,** a draft step waits until that card has done its part of the window. The card is idle after that.
  - **Beside a stage on the 4070** that stage runs without its cache of repacked experts (`NCX_R4_EXPERTS=0`), so that there is room. The cache holds the same weights but adds them up in another order, so a word can change with it. Compare answers only with the same setting.
  - **A drafter that is lost costs speed, never a token:** the host goes on without drafts and says so in the log.

## 8. State and sessions

Every stage keeps the state of its own layers. No state crosses between cards.

| State | Size | On a checkpoint |
| --- | --- | --- |
| GDP recurrent state | 0.85 MiB per GDP layer, 27 MiB for all 32 | Copied |
| DSA attention cache | 1,280 bytes per token and layer (BF16), 1.25 GiB for 8 layers at 128K | Stays on the card, valid up to the restored position |
| Drafter state | With the drafter | Last hidden row, kept by the host |
| Token history | 4 bytes per token | Kept as the key |

### Checkpoints

- The host decides when to save, exactly where upstream does: every 4,096 prompt tokens, at the end of the prompt and at the end of the answer.
- It sends Snapshot with the token count, the key and the list of checkpoints it still holds. Each worker saves its part and drops every part not on that list.
- **A checkpoint counts only when every stage has saved it.** If one stage fails, the host drops its own copy too.
- The key is computed over all tokens up to the checkpoint, so a mismatch is found before any state changes.
- `ncx_ckpt_save`, `ncx_ckpt_restore`, `reset` and the commit table already loop over the loaded layers only. They work per stage without changes.

### Restoring

1. The host picks its longest matching checkpoint.
2. It sends Restore to every worker and waits for all replies.
3. Only then does it restore its own part.

If a worker no longer has the part, the host resets every stage and reads the whole prompt again. It must never continue with stages at different positions.

### Safe copies on AMD

`ncx` copies checkpoints from the card straight into ordinary RAM. On AMD, every such copy must go through a pinned buffer first. This applies to HIP workers and a HIP host, and it is a carried fix independent of the split option.

### Conversation cache in RAM

Upstream turns this cache on by itself, with up to 8 GiB. In a split it works only with an explicit `--conversation-cache-mib N` (M6, written). N is the sum of all processes.

- **The host decides, the workers store.** `ChatPark` (id, token count, key, checkpoint positions) makes every worker copy its attention rows and its parts of these checkpoints. The host keeps its own copy only when all workers have said yes. `ChatKeep` sends the ids of all conversations the host still holds, before a new one is stored, so that the workers make room first.
- **Order within a request:** park the live conversation, then `ChatResume` or `Restore` on the workers, then the host's own part. Nothing is parked after a worker has moved on.
- **A worker checks** token count and key of its state before it stores or resumes. After a stopped prompt the stages stand at different positions: then the conversation is not kept, and the next visit reads it again.
- **Size:** 10 KiB per token for all attention layers, 27 MiB per checkpoint, up to 12 checkpoints: about 1.3 GiB for 100,000 tokens.

## 9. Changes in `ncx`

All split code sits inside `#if defined(STRATA_MIXED_SPLIT)`. New code goes into `ncx_mixed.inc`. Upstream functions get calls into it, not logic of their own.

| Place | Change |
| --- | --- |
| `Engine` | New fields: layer range, first and last flags, and a pointer to the stage link |
| `Engine::load`, after `pack.open` | Narrow the model to the range (section 4) |
| `Engine::load`, trunk | Skip head, final norm and readout unless last. Skip the embedding table on middle stages |
| `Engine::plan` | Count only tensors of the range, and the head only on the host |
| `Engine::setup_experts` | Refuse to start unless all experts of the range fit in VRAM |
| `Engine::forward`, start | Host: call the workers first. Every stage but the first: load rows into `d_streams` instead of embedding |
| `Engine::forward`, end | Every stage but the last: apply a deferred write if there is one, copy `d_streams` to the slot, skip the final norm |
| `spec2_cycle`, at `launch_gdp_commit` | Host: send Commit with the same count |
| `run_serve_ncx` | Send Snapshot and Restore beside the local calls. Reset is sent from Engine::reset itself, so the engine’s test commands work with a split too |
| `main` | Read the split options. New command `front-stage` runs the worker loop |
| `ncx_ckpt_save`, `ncx_ckpt_restore` | Pinned buffer on HIP (carried fix, outside the split option) |
| Both `CMakeLists.txt` files | The build option, and linking `strata_mixed_split` |

Hooking `forward` covers prompt chunks, plain steps and draft windows at once, because all of them call it. The host derives the message from the engine’s own state:

- `record_hist` on: a check window, sent as `Run` with T > 1.
- One token: sent as `Run` with T = 1.
- Otherwise: a prompt chunk, sent as `Prefill`.

### Worker loop

The worker is a `FrontBackend` over one `Engine`. It starts like the server does, up to the point where upstream prints `READY`. It then answers the hello and serves the link instead of standard input. It prepares the commit table (`gdp_hist_setup`), because every worker commits its own layers.

### Changes in `mixed_split/`

- Identity fields and protocol 9.
- Environment variables for `WorkerProcess::launch`.
- A model fingerprint for a single file.
- Include path `../engine/include` in the CMake file, and no `cache_drop_test`, which tests a Qwen hook.

## 10. Placement

The cut must be calculated from the model file, because layers of the ISTA-DASLab builds differ in size. A stage fits when this sum stays within its card’s memory:

```latex
M_{stage} = C + W + S + B + E + D + R
```

| Term | Meaning | Value |
| --- | --- | --- |
| C | GPU runtime and kernels | 0.78 GiB, upstream’s figure |
| W | Trunk weights of the range, and the head on the host | from the file |
| S | Recurrent state, and attention cache for the full context | from the range |
| B | Working buffers for the chunk size | from `Engine::plan` |
| E | Routed experts of the range | from the file |
| D | Drafter, host only | 1.07 GiB, or 0.36 GiB below 22 GiB of VRAM |
| R | Reserve | 0.375 GiB plus 64 MiB |

### Rules

1. Each stage calculates its own sum with `Engine::plan` before it loads anything.
2. A planner command lists every cut that fits, with the free memory left per card.
3. The default is the cut with the largest free memory on its tightest card. `--front-layers` overrides it.
4. Once prompts overlap (M5), the default changes to the cut that gives both cards equal time per chunk.
5. The attention cache is allocated in full at the start (`NCX_ELASTIC_KV=0`). A worker must not run out of memory in the middle of an answer.
6. The cache format is set with `--kv`, the same on every stage. Otherwise `ncx` may lower it on one card by itself.

### Expected range for 4070 Ti SUPER + R9700

*Estimate* from upstream’s planner. It assumes equal layer sizes and charges each card for the full trunk, so the real range should be wider.

| Build | Context | Expert layers on the 4070 |
| --- | --- | --- |
| IQ3_XXS | 128K | 6 to 9 |
| IQ3_XXS | 256K | 7 to 9 |
| IQ3_S | 128K | 7 to 8 |
| IQ3_S | 256K | not confirmed to fit |

## 11. Launch, configuration and failures

### Options on the host

The names follow the Qwen split. Each `--front-exe` starts a new worker, in layer order, and the options after it belong to that worker.

| Option | Meaning |
| --- | --- |
| `--front-exe PATH` | Absolute path of the worker’s program |
| `--front-layers K` | Number of layers this worker runs |
| `--front-gpu ID` | The card it may see |
| `--front-arg ARG` | Passed on to the worker unchanged |

The host passes model path, context, chunk size and cache format to every worker, so they are written only once. In the run config, all of this goes into the existing `"args"`. No new config keys are added.

### Start

1. The host checks its options and calculates the plan for every stage.
2. It creates the shared memory and starts the workers.
3. All processes load their layers at the same time.
4. The host sends Hello to each worker and compares identities.
5. It resets all stages, then prints `INFO` with `stages=N` and each layer range, then `READY`.

**`ncx` ignores options it does not know.** A build without the split would start on one card without a word. The launch check must therefore look for `stages=N` in the `INFO` line and stop if it is missing.

### Failures

| Failure | Reaction |
| --- | --- |
| Identity differs, or a stage does not fit | No start. The message names the field or the missing GiB |
| Worker refuses an operation | The request ends with `ERR`. The host resets all stages and stays up |
| Reset fails as well | The host exits. The server reports the engine as stopped |
| Worker exits or the socket breaks | The link is closed for good. The host ends the request with `ERR` and exits |
| Reply takes too long | Same as a broken link. The limit is set after M2 measurements |
| Wrong sequence number in the ready word | Same as a broken link |
| Rows with invalid numbers | With the debug check on: the request ends and the hop is named |
| User stops an answer | Checked between windows and chunks, as upstream does |

**Ending a worker:** the host closes the socket and waits. It never sends a signal. A worker that does not end is reported with its process number and left alone.

## 12. Verification

Each milestone ends with a check that passes or fails. Work stops at the first failure.

1. **M0: go or no-go.** Nano on one R9700 against Qwen on one R9700, on real agent tasks. No split code.
   - **Pass:** the Human User decides to go on.
2. **M1: the cut is exact.** Two HIP processes, prompt and plain steps only, IQ2_XS.
   - **Pass:** logits are bit-identical to one HIP process with the same chunk size and all experts in VRAM. Tested with cuts before a GDP, a DSA and an expert layer.
3. **M2: drafting and serving.** Commit, sampling and the serve loop on two R9700s.
   - **Pass:** greedy output is the same with `--spec 1` and `--spec 0`, over prompts that force accepted, partly accepted and rejected windows.
4. **M3: sessions.** Snapshot, restore and reset on every stage.
   - **Pass:** an agent session with many restores gives the same greedy output as one process with the same requests. Every stage reports the same position and key after each step.
5. **M4: mixed cards.** CUDA worker, HIP host.
   - **Pass:** M2 and M3 hold on their own terms. Upstream’s reference test (`golden`) stays within the range of the two single-vendor results.
6. **M5: overlapped prompts, three stages.**
   - **Pass:** the same output as without read-ahead, and faster prompts than the serial split by more than the scatter.
7. **M6: conversation cache on all stages.**
   - **Pass:** switching between two parked conversations gives the same output as fresh reads.
8. **M7: pipelined windows.**
   - **Pass:** the same output as serial, including forced wrong guesses, and faster decode by more than the scatter.

### Checks without a GPU

- Protocol 9, three stages and every refused operation, using the existing mock worker.
- Wrong identity, lost worker and late reply.
- With the option off, the preprocessed `ncx` sources equal upstream plus the carried fix.

### What is measured

Each window records drafting, the time per stage, both copies, link round trips and waiting. Benchmarks follow the Qwen project’s rules. **The split must beat one R9700** on the same build, and the mixed setup must also beat two R9700s to be worth recommending on this machine.

## 13. Open decisions and risks

**To decide**

- [ ] Two R9700s before the mixed pair? This document assumes yes.
- [ ] Should Commit travel with the next Run? It saves one round trip per window but complicates error handling. Proposal: decide after M2 measurements.
- [ ] When should Ultra and Compact be supported? They need the deferred write and per-expert loading.

**Risks**

| Risk | Effect | Answer |
| --- | --- | --- |
| Cards take turns until M5 and M7 | Little or no speed gain at first | Judge M1 to M4 by correctness, not speed |
| IQ3_XXS fits 82% on one R9700 already | A small benefit from full VRAM | M0, and a comparison of IQ2_XS with IQ3_XXS on one card |
| CUDA and HIP round differently | Mixed output differs from one card | Compare with both single-vendor results |
| `ncx` changes quickly | Hooks break on updates | One include file, base pinned to 0.2.44 |
| AMD copies of saved state | Possible crash of the whole PC | Pinned buffer before any long session |

**Not verified yet**

- Everything here comes from reading the code. Nothing was built or run.
- Pinning one shared mapping in a CUDA and a HIP process works in the Qwen split. It has not been tried from `ncx`.
- The order of experts inside Strata’s own packs was not checked.

## 14. Sources

Read on 28 December 2026.

- **Upstream 0.2.44:** [`ncx_main.cu`](https://github.com/Niko1221/Strata/blob/v0.2.44/engine/src/nemochonk/ncx/ncx_main.cu) (load, plan, forward), [`ncx_spec2.inc`](https://github.com/Niko1221/Strata/blob/v0.2.44/engine/src/nemochonk/ncx/ncx_spec2.inc) (windows, commit), [`ncx_serve.inc`](https://github.com/Niko1221/Strata/blob/v0.2.44/engine/src/nemochonk/ncx/ncx_serve.inc) (sessions), [`ncx_pack.cpp`](https://github.com/Niko1221/Strata/blob/v0.2.44/engine/src/nemochonk/ncx/ncx_pack.cpp) (model file), [`ncx_arch.hpp`](https://github.com/Niko1221/Strata/blob/v0.2.44/engine/src/nemochonk/ncx/ncx_arch.hpp) (card settings), [fit planner](https://github.com/Niko1221/Strata/blob/v0.2.44/terminal/strata_control/nemochonk_fit.py)
- **Seam library:** [`front_link.hpp`](https://github.com/civcode/Strata-CrossBackendSplit/blob/feat/mistral-split/mixed_split/include/strata/mixed_split/front_link.hpp), [`front_stage.hpp`](https://github.com/civcode/Strata-CrossBackendSplit/blob/feat/mistral-split/mixed_split/include/strata/mixed_split/front_stage.hpp), [`shared_region.hpp`](https://github.com/civcode/Strata-CrossBackendSplit/blob/feat/mistral-split/mixed_split/include/strata/mixed_split/shared_region.hpp), [`front_session.hpp`](https://github.com/civcode/Strata-CrossBackendSplit/blob/feat/mistral-split/mixed_split/include/strata/mixed_split/front_session.hpp), [`worker_process.hpp`](https://github.com/civcode/Strata-CrossBackendSplit/blob/feat/mistral-split/mixed_split/include/strata/mixed_split/worker_process.hpp)
- **Qwen split:** [seam design](https://github.com/civcode/Strata-CrossBackendSplit/blob/release/mixed-split-preview/.ai/SEAM.md), [architecture](https://github.com/civcode/Strata-CrossBackendSplit/blob/release/mixed-split-preview/docs/ARCHITECTURE.md), [differences from upstream](https://github.com/civcode/Strata-CrossBackendSplit/blob/release/mixed-split-preview/.ai/DIVERGENCE.md), [hardening](https://github.com/civcode/Strata-CrossBackendSplit/blob/release/mixed-split-preview/.ai/HARDENING.md)
- **Earlier document:** “Mistral 5 Nano on MixedGPU: concept” (not in the repository). Where the two differ, this specification applies.
