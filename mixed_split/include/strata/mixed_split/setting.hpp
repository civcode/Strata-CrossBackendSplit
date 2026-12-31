// The settings of the mixed split that come from the environment. An empty value counts as not set, everywhere.
// Former names: mixed_split/tools/ncx_settings.py.
#pragma once
#include <cstdlib>

namespace strata::mixed_split {

inline const char* setting(const char* name) {
    const char* v = std::getenv(name);
    return v != nullptr && *v != 0 ? v : nullptr;
}
inline double setting(const char* name, double otherwise) {
    const char* v = setting(name);
    return v != nullptr ? std::atof(v) : otherwise;
}
inline bool setting_on(const char* name, bool otherwise = false) { return setting(name, otherwise ? 1.0 : 0.0) != 0; }

} // namespace strata::mixed_split
