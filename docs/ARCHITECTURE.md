# Architecture of the mixed split

This page describes how the mixed split works inside Strata: what it reuses, what it adds and how prompt processing
and speculative decoding stay pipelined across two GPU vendors. For an overview in plain words, see the
[README](../README.md); for setting it up, [MIXED_SPLIT.md](MIXED_SPLIT.md). The full list of changes to vanilla files
and the reason for each is in [.ai/DIVERGENCE.md](../.ai/DIVERGENCE.md); the design of the link between the two
processes is in [.ai/SEAM.md](../.ai/SEAM.md).

## Native heterogeneous GPU inference

Mixed Split extends Strata's existing inference architecture with three core capabilities:

- **Heterogeneous layer splitting.** Distribute a single model across NVIDIA and AMD GPUs using their native CUDA and
  HIP backends.
- **Pipelined prefill.** Overlap prompt processing across GPU vendors using shared, double-buffered activation memory.
- **Pipelined MTP speculative decoding.** Preserve Strata's native speculative decoding pipeline, including
  overlapping verification windows, distributed session state and speculative rollback.

Mixed Split focuses on CUDA/HIP interoperability while reusing vanilla Strata's inference algorithms, GPU kernels and
generation logic wherever possible.

## Vanilla Strata wherever possible

Vanilla Strata already splits a model across GPUs of one make. Each GPU runs a stage of layers, and a stage hands its
activations to the next through **mapped pinned host memory**, with a ready flag the next GPU waits on. The mixed split
keeps that design and moves one boundary of it between two processes: a CUDA process for the NVIDIA card and the
ordinary HIP Strata process for the AMD cards. The activations that cross the boundary are exactly what vanilla already
puts in host memory between its stages, now in a shared memory mapping that both processes see. With the MTP drafter on
the NVIDIA card (the default), its input and its guesses cross the boundary too.

**Vanilla Strata: a native layer split**

```mermaid
flowchart LR
    V0["GPU 0<br/>Verifier / Prefill"]
    VB["Mapped Pinned<br/>Host Memory"]
    V1["GPU 1<br/>Verifier / Prefill"]
    VB2["Mapped Pinned<br/>Host Memory"]
    V2["GPU 2<br/>Verifier / Prefill<br/>+ Output Head"]

    V0 ==> VB ==> V1 ==> VB2 ==> V2

    classDef vanilla fill:#dbeafe,stroke:#2563eb,color:#172554
    classDef memory fill:#fef3c7,stroke:#d97706,color:#78350f

    class V0,V1,V2 vanilla
    class VB,VB2 memory
```

**The mixed split: two processes, with the exact data paths**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="media/mixedgpu-paths-dark.svg">
  <img alt="The data paths of the mixed split. The NVIDIA cards write the intermediate results of the first layers into shared memory, where the AMD cards read them. The AMD cards compute the other layers; the output head scores the words and passes them to the generation loop. The results of the last layer go through shared memory to the drafter, and the guessed words go through shared memory to the generation loop. A control link carries commands and replies between the two processes." src="media/mixedgpu-paths-light.svg">
</picture>

Each side runs vanilla's layer split across its own cards. The picture shows overlapping decode windows, the default with
two or more AMD cards. More than one NVIDIA card is planned.

The HIP process is the host: it runs vanilla's generation loop, output head, sampler, prompt and conversation caches and
the serving API, and it starts the CUDA process. The CUDA process is a **front stage**: a vanilla Strata engine started
for the first layers only, driven over a small control protocol (FrontLink) instead of the serving API. By default it
also runs the MTP drafter; if the NVIDIA card cannot load it, the last AMD card does. `STRATA_MIXED_FRONT_DRAFTER=0`
keeps it there.

| Reused from vanilla Strata, unchanged | Added by the mixed split |
| --- | --- |
| GPU kernels (CUDA and HIP), weights and expert caches | The front-stage worker process and its launcher |
| Verifier, prefill, layer-split stages and their hand-off format | A shared memfd region for activations, ready flags and the drafter's input and guesses |
| Generation loop, sampling, MTP speculative decoding, pipelined windows | FrontLink: a control protocol for windows, prompt chunks, the drafter and session operations |
| Prompt cache, conversation snapshots, parking and restore | Mirroring of session operations on the front stage |
| Server, OpenAI- and Anthropic-compatible API, setup | `--front-exe` / `--front-layers` options and a setup choice |

The seam library in `mixed_split/` is about 2,400 lines. The hooks in vanilla's engine touch 13 C++ files, and every one
is inside `#if defined(STRATA_MIXED_SPLIT)`. Built without that option, these files are vanilla 0.2.15 with three
backported upstream changes; [`mixed_split/tools/check_off_is_vanilla.py`](../mixed_split/tools/check_off_is_vanilla.py)
checks this without a GPU. The full list of changes and the reasons for them: [.ai/DIVERGENCE.md](../.ai/DIVERGENCE.md).

## What crosses between the two processes

The overview in the [README](../README.md) shows the order of the steps. This section lists the exact paths.

**Shared memory** carries the data. Both processes map it and register it with their GPU runtime:

| Data | From | To |
| --- | --- | --- |
| Activations of a decode window, with a ready flag (a second set for overlapping windows) | NVIDIA card | first AMD card |
| Activations of a prompt chunk, in two row buffers used in turn | NVIDIA card | first AMD card |
| Final rows of the last layer: the drafter's input, for decode windows and for prompt chunks | last AMD card | drafter on the NVIDIA card |
| Guesses, when decode windows overlap | drafter | generation loop |

The guesses never go straight to the layers on the NVIDIA card. The generation loop reads them, decides what the next
window holds and sends its tokens to the front stage. When decode windows do not overlap (the default with one AMD card),
the guesses come back in the reply on the control link instead of through shared memory.

**FrontLink**, a socket between the two processes, carries commands and replies. The host sends a command and the front
stage answers each one. The only message the front stage sends unasked is at the start: whether it could load the drafter.

| Command | What it does |
| --- | --- |
| Hello, Shutdown | Compare the model, the layer split and the protocol version, hand over the shared memory; end the front stage |
| Run, Commit; PlRun, PlCommit, PlUndo | Compute a decode window, keep its accepted tokens; the same for overlapping windows, which can also be undone |
| Prefill; PfStart, PfWait | Read a prompt chunk; start the next one early and wait for it |
| MtpPrefill, MtpDraft, MtpChain, MtpChainExtend, MtpKvRestore | Feed the drafter, ask it for guesses, roll its state back |
| Session | Mirror what the host does with a conversation: reset, snapshot, restore, park, unpark, drop |
| Images | Hand over a request's image data |

## Two builds, two processes

The mixed split runs two engines built from the same source: a HIP build on the AMD cards and a CUDA build on the
NVIDIA card, each in its own process. This is a design decision, not a limitation to work around later:

- **Vanilla builds one backend at a time.** Strata's CMake refuses `STRATA_ENABLE_CUDA` and `STRATA_ENABLE_HIP`
  together. The kernels, the graph capture and the memory handling are compiled for one GPU runtime per binary.
  Putting both into one program would mean changing vanilla's build and engine throughout, which the mixed split
  avoids on purpose.
- **Each runtime stays alone in its process.** The CUDA and HIP runtimes, their drivers, streams and memory
  registrations never share an address space, so neither can disturb the other.
- **Each side stays vanilla.** The HIP process is the ordinary Strata engine with its generation loop, head, caches
  and server; the CUDA process is the same engine started for the first layers only. The mixed split adds the link
  between them, not a second way of running a model.
- **The seam is where vanilla already has one.** A layer split already hands activations between stages through
  pinned host memory; between two processes that memory is a shared mapping, and a small control protocol replaces
  the in-process calls.

The two builds must come from the same commit; `mixed_split/tools/check_launch.py` checks that before a start, and
setup builds both together. The commands for a manual build are in
[MIXED_SPLIT.md](MIXED_SPLIT.md#build-by-hand).

## Pipelined prefill

A long prompt is read in chunks. While the AMD cards process chunk *c*, the NVIDIA card already computes chunk *c+1*
into the second of two shared row buffers, so the two sides work at the same time. Vanilla's chunk plan is unchanged.
Where a checkpoint is due, the front stage saves its part as soon as its own chunk is done and then reads ahead past it.

```mermaid
sequenceDiagram
    participant N as NVIDIA GPU (CUDA process)
    participant B as Shared rows (buffers A and B)
    participant A as AMD GPUs (HIP process)
    N->>B: chunk 1 into buffer A
    par
        B->>A: AMD GPUs read chunk 1 from buffer A
    and
        N->>B: chunk 2 into buffer B
    end
    par
        B->>A: AMD GPUs read chunk 2 from buffer B
    and
        N->>B: chunk 3 into buffer A
    end
```

## Pipelined MTP speculative decoding

Strata drafts several tokens with the model's own MTP layer and verifies them in one window. With
`--pipeline-windows 2` it starts the next window before the current one is judged, guessing that all drafts will be
accepted. The mixed split keeps this: the front stage has two verifiers (one per window parity), snapshots its state
before each launch, and on a wrong guess restores it and replays the commit with the real count. The guessing and
rollback logic is vanilla's.

Setup turns the overlap on with two or more AMD cards. The NVIDIA card is then a pipeline stage of its own in front of
the AMD stages (`STRATA_MIXED_C3=1`). With one AMD card setup writes `--pipeline-windows 0`: the next window starts after
the check. The overlap is a preview option there; see [MIXED_SPLIT.md](MIXED_SPLIT.md).

```mermaid
sequenceDiagram
    participant L as Vanilla generation loop (HIP)
    participant F as Front stage (NVIDIA)
    participant D as MTP drafter (NVIDIA)
    participant H as AMD stages and head
    L->>F: run window n
    F->>H: activations and ready flag (shared memory)
    L->>F: commit window n and run window n+1, on the guess that n is fully accepted
    F->>H: activations of window n+1
    H-->>L: tokens for window n
    Note over L: compare them with the guesses
    alt all guesses right
        Note over L,F: window n+1 goes on
    else a guess was wrong
        L->>F: undo window n+1, commit window n with the real count
    end
    H->>D: final rows of window n (shared memory)
    L->>D: draft the next tokens
    D-->>L: guesses (shared memory)
```

Session operations travel the same way: when vanilla snapshots, restores, parks or drops a conversation, the front
stage does the same for its layers, so long agent sessions with caching and compaction work across both processes.
