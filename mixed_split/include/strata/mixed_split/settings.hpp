// The mixed split's environment variables, and which STRATA_MIXED_* ones in an environment are none of them: a typo or a name of
// an older version would otherwise be ignored without a word.  docs/MIXED_SPLIT.md describes them; test_settings.py keeps this
// list equal to what the code reads.
#pragma once

#include <algorithm>
#include <iterator>
#include <string>
#include <string_view>
#include <vector>

namespace strata::mixed_split {

inline constexpr std::string_view kSettings[] = {
    "STRATA_MIXED_DRAFT_GATE",
    "STRATA_MIXED_FINITE_CHECK_AFTER_PROMPT",
    "STRATA_MIXED_FRONT_DRAFTER",
    "STRATA_MIXED_FRONT_OWN_STAGE",
    "STRATA_MIXED_FRONT_WINDOW_PRIORITY",
    "STRATA_MIXED_KEEP_GPU_AWAKE_EVERY_MS",
    "STRATA_MIXED_LIMIT_HOST_SLOTS",
    "STRATA_MIXED_LOG_CHECKSUMS",
    "STRATA_MIXED_PINNED_RESTORE",
    "STRATA_MIXED_PREFILL_AHEAD",
    "STRATA_MIXED_PREFILL_AHEAD_PAST_CHECKPOINT",
    "STRATA_MIXED_PREFILL_CHUNK_COST",
    "STRATA_MIXED_RESIDENCY_PATCH",
    "STRATA_MIXED_SHARED_PREFILL_MEMORY",
    "STRATA_MIXED_SWAP_CHECK",
    "STRATA_MIXED_WINDOW_TIMEOUT_MS",
};

/// The names in `env` ("NAME=value" entries, a null pointer at the end) that start with STRATA_MIXED_ and are not in kSettings, sorted.
inline std::vector<std::string> unknown_settings(const char* const* env) {
    std::vector<std::string> out;
    for (; env != nullptr && *env != nullptr; ++env) {
        const std::string_view entry(*env), name = entry.substr(0, entry.find('='));
        if (name.substr(0, 13) != "STRATA_MIXED_") continue;
        if (std::find(std::begin(kSettings), std::end(kSettings), name) == std::end(kSettings)) out.emplace_back(name);
    }
    std::sort(out.begin(), out.end());
    return out;
}

}  // namespace strata::mixed_split
