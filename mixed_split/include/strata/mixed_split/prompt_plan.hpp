// Prompts of one chunk beside a front stage (handoff 0190): read in several smaller chunks, so that the front stage's card and the
// host's cards read at the same time.  As one chunk they read one after the other, and the read ahead across the link starts
// with the second chunk.  The chunk is vanilla's rule (Prefill::pipeline_chunk) with the front stage counted as a stage.
#pragma once

#include <cstdint>
#include <cstdio>
#include <cstdlib>

namespace strata::mixed_split {

/// STRATA_MIXED_PREFILL_CHUNK_COST: the ratio of that rule (what a chunk costs whatever its length, in tokens of reading time).  Unset, 0 or
/// anything up to 1: off.  "@FILE": the number in FILE, read again at every request (measuring several on one server; a file that
/// cannot be read is off).
inline double prompt_plan_ratio(const char* env) {
    if (env == nullptr) return 0.0;
    double r = 0.0;
    if (env[0] != '@') r = std::atof(env);
    else if (std::FILE* f = std::fopen(env + 1, "r")) {
        if (std::fscanf(f, "%lf", &r) != 1) r = 0.0;
        std::fclose(f);
    }
    return r > 1.0 && r <= 1048576.0 ? r : 0.0;
}

/// Whether the prompt buffers as they are laid out now can read `tokens` in chunks of `chunk`: the layout holds the chunk, and
/// a chunk below the stream floor (each of them, or the last) fits its tail.  Else run_impl refuses that chunk and the
/// request ends; the caller reads the segment as without a plan.
constexpr bool layout_reads_in(int64_t tokens, int64_t chunk, int64_t layout_chunk, int64_t tail_room, int64_t floor) {
    if (tokens <= 0 || chunk <= 0 || chunk > layout_chunk) return false;
    const int64_t last = tokens - (tokens - 1) / chunk * chunk;
    const int64_t small = chunk < floor ? chunk : last < floor ? last : 0;
    return small <= tail_room;
}

}  // namespace strata::mixed_split
