// The picture encoder's stand-in: one row per 28x28 cell, made from the cell's pixels.  The files are read by ncx's own reader.
#include "ncx_vision.hpp"
#include <cstring>

struct NcxVisionImpl {};
NcxVision::NcxVision() = default;
NcxVision::~NcxVision() = default;
bool NcxVision::load(const std::string& pack, bool use_gpu, std::string& err) {
    if (pack.empty() || use_gpu) { err = "the stand-in encoder runs on the processor"; return false; }
    return true;
}
bool NcxVision::encode(const float* chw, int h, int w, std::vector<uint16_t>& out, int& gh, int& gw, std::string&) {
    gh = h / 28; gw = w / 28;
    out.assign((size_t)gh * gw * 3072, 0);
    for (int r = 0; r < gh; ++r)
        for (int c = 0; c < gw; ++c) {
            uint64_t v = 1469598103934665603ull;
            for (int ch = 0; ch < 3; ++ch)
                for (int y = 0; y < 28; ++y)
                    for (int x = 0; x < 28; ++x) {
                        uint32_t u;
                        std::memcpy(&u, chw + ((size_t)ch * h + r * 28 + y) * w + c * 28 + x, 4);
                        v = (v ^ u) * 1099511628211ull;
                    }
            v |= 1;
            std::memcpy(&out[((size_t)r * gw + c) * 3072], &v, 8);
        }
    return true;
}
size_t NcxVision::vram_bytes() const { return 0; }
size_t NcxVision::ram_bytes() const { return 0; }
bool NcxVision::on_gpu() const { return false; }
