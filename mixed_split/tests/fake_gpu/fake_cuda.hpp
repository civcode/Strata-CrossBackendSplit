#pragma once
#include <cstddef>
#include <functional>

namespace fake {
/// Runs `f` now, or records it when the calling thread captures a graph.
void enqueue(std::function<void()> f);
/// A kernel touches `bytes` from `p` on.  They must lie in one allocation of the card; if not, the program ends with a message.
/// (On a real card that is an illegal access, or silently another buffer's contents: report m0020.)
void need(const char* what, const void* p, size_t bytes);
}
