#pragma once
#include <functional>

namespace fake {
/// Runs `f` now, or records it when the calling thread captures a graph.
void enqueue(std::function<void()> f);
}
