// The picture encoder's stand-in: one row per 28x28 cell, made from the cell's pixels.  The files are read by ncx's own reader.
#include "ncx_vision.hpp"
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <thread>

struct NcxVisionImpl { bool gpu = false, helper = false; int done = 0; };
NcxVision::NcxVision() = default;
NcxVision::~NcxVision() = default;
bool NcxVision::load(const std::string& pack, bool use_gpu, std::string& err) {
    const char* f = std::getenv("NCX_FAKE_VISION");
    if (use_gpu && f && !std::strcmp(f, "load")) { err = "no load, for a test"; return false; }
    if (use_gpu && f && !std::strcmp(f, "exit")) std::_Exit(7);
    const char* cards = std::getenv("CUDA_VISIBLE_DEVICES");
    const bool helper = !use_gpu && cards && !std::strcmp(cards, "-1");  // a helper on the processor
    if (helper && f && !std::strcmp(f, "exit-cpu")) std::_Exit(7);
    impl = std::make_unique<NcxVisionImpl>();
    impl->helper = helper;
    impl->gpu = use_gpu;
    return !pack.empty();
}
bool NcxVision::encode(const float* chw, int h, int w, std::vector<uint16_t>& out, int& gh, int& gw, std::string& err, const std::function<bool()>&) {
    const char* f = std::getenv("NCX_FAKE_VISION");
    if (!impl) { err = "not loaded"; return false; }
    if (impl->helper && f && !std::strcmp(f, "die-cpu") && ++impl->done == 2) std::_Exit(8);
    if (impl->helper && f && !std::strcmp(f, "slow-cpu") && ++impl->done == 2) std::this_thread::sleep_for(std::chrono::seconds(12));
    if (impl->gpu && f && ++impl->done == 2) {  // the second picture of a helper fails
        if (!std::strcmp(f, "error")) { err = "no picture, for a test"; return false; }
        if (!std::strcmp(f, "die")) std::_Exit(8);
        if (!std::strcmp(f, "hang")) std::this_thread::sleep_for(std::chrono::seconds(6));
    }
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
bool NcxVision::on_gpu() const { return impl && impl->gpu; }
// upstream's encoder on demand (0.2.47): here it is simply loaded
bool NcxVision::prepare_ondemand(const std::string& pack, bool use_gpu, std::string& err) { return load(pack, use_gpu, err); }
bool NcxVision::ensure_gpu_loaded(std::string&) { return impl != nullptr; }
void NcxVision::unload_gpu() {}
void NcxVision::set_borrow_arena(void*, size_t) {}
bool NcxVision::encode_cpu_fallback(const float* chw, int h, int w, std::vector<uint16_t>& out, int& gh, int& gw, std::string& err, const std::function<bool()>& stop) { return encode(chw, h, w, out, gh, gw, err, stop); }
bool NcxVision::is_ondemand_gpu() const { return false; }
bool NcxVision::is_warm_keep() const { return false; }
void NcxVision::set_warm_keep(bool) {}
size_t NcxVision::estimated_weight_bytes() const { return 0; }
void NcxVision::release_scratch() {}
size_t NcxVision::scratch_bytes_for(int, int) const { return 0; }
size_t NcxVision::scratch_bytes_held() const { return 0; }
