// A stand-in for the CUDA runtime, so the real ncx program runs on a machine without a GPU (README.md).
//
// "Card memory" is ordinary memory, every launch runs at once on the calling thread, graphs are recorded and replayed.
// The kernels are not computed.  fake_kernels.cpp replaces the launch functions of ncx's decode and prompt paths; every
// other launch does nothing.
#include "fake_cuda.hpp"

#include <cublas_v2.h>
#include <cuda_runtime_api.h>
#include <cstdio>
#include <cxxabi.h>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <map>
#include <string>
#include <mutex>
#include <sys/mman.h>
#include <vector>

namespace fake {
static std::mutex g_mu;
static std::map<const void*, std::string>& names() { static std::map<const void*, std::string> m; return m; }
static std::map<void*, size_t>& blocks() { static std::map<void*, size_t> m; return m; }
static std::map<std::string, long>& counts() { static std::map<std::string, long> m; return m; }
static size_t g_used = (size_t)600 << 20;
static size_t total() { static const size_t t = (size_t)(1073741824.0 * (std::getenv("FAKE_GPU_GIB") ? std::atof(std::getenv("FAKE_GPU_GIB")) : 32.0)); return t; }
static cudaError_t g_last = cudaSuccess;


struct Graph { std::vector<std::function<void()>> ops; };
static thread_local Graph* g_capture = nullptr;
void enqueue(std::function<void()> f) { if (g_capture) g_capture->ops.push_back(std::move(f)); else f(); }

void need(const char* what, const void* p, size_t bytes) {
    std::lock_guard<std::mutex> lk(g_mu);
    auto it = blocks().upper_bound(const_cast<void*>(p));
    size_t room = 0;
    if (it != blocks().begin()) {
        --it;
        const size_t at = (size_t)((const char*)p - (const char*)it->first);
        room = at < it->second ? it->second - at : 0;
    }
    if (room >= bytes) return;
    std::fprintf(stderr, "[fake card] %s: %zu bytes from %p, and only %zu are allocated there\n", what, bytes, p, room);
    std::fflush(stderr);
    std::_Exit(66);
}

// zero pages stay untouched, so the sparse toy model costs no memory
static void copy(void* d, const void* s, size_t n) {
    static const char zero[4096] = {};
    for (size_t at = 0; at < n; at += 4096) {
        const size_t k = std::min<size_t>(4096, n - at);
        const char* sp = (const char*)s + at;
        char* dp = (char*)d + at;
        if (std::memcmp(sp, zero, k) == 0 && std::memcmp(dp, zero, k) == 0) continue;
        std::memmove(dp, sp, k);
    }
}
static cudaError_t launch(const void* f) {
    std::string name;
    { std::lock_guard<std::mutex> lk(g_mu); name = names()[f]; ++counts()[name]; }
    return cudaSuccess;
}
struct Report { Report() { counts(); } ~Report() {
    if (!std::getenv("FAKE_GPU_LOG")) return;
    for (auto& c : counts()) std::fprintf(stderr, "[fake] %8ld %s\n", c.second, c.first.c_str());
} } g_report;
}  // namespace fake
using namespace fake;

static thread_local struct { dim3 g, b; size_t sm; cudaStream_t st; } g_cfg;
extern "C" {
void** __cudaRegisterFatBinary(void*) { static void* h; return &h; }
void __cudaRegisterFatBinaryEnd(void**) {}
void __cudaUnregisterFatBinary(void**) {}
void __cudaRegisterVar(void**, char*, char*, const char*, int, size_t, int, int) {}
void __cudaRegisterFunction(void**, const char* host, char*, const char* dev, int, void*, void*, void*, void*, int*) {
    std::string s = dev;
    int rc = 0;
    if (char* d = abi::__cxa_demangle(dev, nullptr, nullptr, &rc)) { s = d; std::free(d); }
    if (s.rfind("void ", 0) == 0) s = s.substr(5);
    for (size_t p; (p = s.find("(anonymous namespace)::")) != std::string::npos;) s.erase(p, 23);
    size_t e = s.find_first_of("(<");
    s = s.substr(0, e);
    const size_t c = s.rfind("::");
    names()[host] = c == std::string::npos ? s : s.substr(c + 2);
}
unsigned __cudaPushCallConfiguration(dim3 g, dim3 b, size_t sm, struct CUstream_st* st) { g_cfg.g = g; g_cfg.b = b; g_cfg.sm = sm; g_cfg.st = st; return 0; }
cudaError_t __cudaPopCallConfiguration(dim3* g, dim3* b, size_t* sm, void* st) { *g = g_cfg.g; *b = g_cfg.b; *sm = g_cfg.sm; *(cudaStream_t*)st = g_cfg.st; return cudaSuccess; }
cudaError_t __cudaGetKernel(cudaKernel_t* k, const void* f) { *k = (cudaKernel_t)f; return cudaSuccess; }
cudaError_t __cudaLaunchKernel(cudaKernel_t k, dim3, dim3, void**, size_t, cudaStream_t) { return launch((const void*)k); }
cudaError_t __cudaLaunchKernel_ptsz(cudaKernel_t k, dim3, dim3, void**, size_t, cudaStream_t) { return launch((const void*)k); }
#undef cudaLaunchKernelExC
cudaError_t cudaLaunchKernelExC(const cudaLaunchConfig_t*, const void* f, void**) { return launch(f); }

cudaError_t cudaMalloc(void** p, size_t n) {
    std::lock_guard<std::mutex> lk(g_mu);
    n = std::max<size_t>(n, 1);
    if (g_used + n > total()) { *p = nullptr; return cudaErrorMemoryAllocation; }
    *p = mmap(nullptr, n, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    blocks()[*p] = n; g_used += n;
    return cudaSuccess;
}
cudaError_t cudaFree(void* p) {
    std::lock_guard<std::mutex> lk(g_mu);
    auto it = blocks().find(p);
    if (it != blocks().end()) { munmap(p, it->second); g_used -= it->second; blocks().erase(it); }
    return cudaSuccess;
}
cudaError_t cudaMallocHost(void** p, size_t n) { *p = std::calloc(1, std::max<size_t>(n, 1)); return cudaSuccess; }
cudaError_t cudaHostAlloc(void** p, size_t n, unsigned) { return cudaMallocHost(p, n); }
cudaError_t cudaFreeHost(void* p) { std::free(p); return cudaSuccess; }
cudaError_t cudaHostRegister(void*, size_t, unsigned) { return cudaSuccess; }
cudaError_t cudaHostUnregister(void*) { return cudaSuccess; }
cudaError_t cudaHostGetDevicePointer(void** d, void* h, unsigned) { *d = h; return cudaSuccess; }
cudaError_t cudaMemcpy(void* d, const void* s, size_t n, cudaMemcpyKind) { copy(d, s, n); return cudaSuccess; }
cudaError_t cudaMemcpyAsync(void* d, const void* s, size_t n, cudaMemcpyKind, cudaStream_t) { enqueue([=] { copy(d, s, n); }); return cudaSuccess; }
cudaError_t cudaMemcpyPeerAsync(void* d, int, const void* s, int, size_t n, cudaStream_t) { copy(d, s, n); return cudaSuccess; }
cudaError_t cudaMemcpy2DAsync(void* d, size_t dp, const void* s, size_t sp, size_t w, size_t h, cudaMemcpyKind, cudaStream_t) {
    enqueue([=] { for (size_t i = 0; i < h; ++i) std::memmove((char*)d + i * dp, (const char*)s + i * sp, w); });
    return cudaSuccess;
}
cudaError_t cudaMemcpyBatchAsync(void *const *dsts, const void *const *srcs, const size_t *sizes, size_t count, struct cudaMemcpyAttributes *attrs, size_t *attrsIdxs, size_t numAttrs, cudaStream_t stream) {
    for (size_t i = 0; i < count; ++i) copy(const_cast<void*>((const void*)dsts[i]), srcs[i], sizes[i]);
    return cudaSuccess;
}
cudaError_t cudaMemset(void* p, int v, size_t n) {
    static const char zero[4096] = {};
    for (size_t at = 0; at < n; at += 4096) {
        const size_t k = std::min<size_t>(4096, n - at);
        if (v == 0 && std::memcmp((char*)p + at, zero, k) == 0) continue;
        std::memset((char*)p + at, v, k);
    }
    return cudaSuccess;
}
cudaError_t cudaMemsetAsync(void* p, int v, size_t n, cudaStream_t) { enqueue([=] { cudaMemset(p, v, n); }); return cudaSuccess; }
cudaError_t cudaMemGetInfo(size_t* f, size_t* t) { *t = total(); *f = total() - g_used; return cudaSuccess; }

cudaError_t cudaGetDeviceCount(int* n) { *n = 1; return cudaSuccess; }
cudaError_t cudaGetDevice(int* d) { *d = 0; return cudaSuccess; }
cudaError_t cudaSetDevice(int d) { return d == 0 ? cudaSuccess : cudaErrorInvalidDevice; }
cudaError_t cudaSetDeviceFlags(unsigned) { return cudaSuccess; }
cudaError_t cudaDeviceSynchronize(void) { return cudaSuccess; }
cudaError_t cudaDeviceReset(void) { return cudaSuccess; }
cudaError_t cudaDeviceCanAccessPeer(int* c, int, int) { *c = 0; return cudaSuccess; }
cudaError_t cudaDeviceEnablePeerAccess(int, unsigned) { return cudaErrorInvalidDevice; }
cudaError_t cudaDeviceDisablePeerAccess(int) { return cudaSuccess; }
cudaError_t cudaDeviceGetAttribute(int* v, cudaDeviceAttr a, int) {
    switch (a) {
        case cudaDevAttrComputeCapabilityMajor: *v = 8; break;
        case cudaDevAttrComputeCapabilityMinor: *v = 9; break;
        case cudaDevAttrMultiProcessorCount: *v = 66; break;
        case cudaDevAttrMaxSharedMemoryPerBlockOptin: *v = 101376; break;
        case cudaDevAttrIntegrated: *v = 0; break;
        default: *v = 256;
    }
    return cudaSuccess;
}
cudaError_t cudaGetDeviceProperties(cudaDeviceProp* p, int) {
    std::memset(p, 0, sizeof *p);
    std::strcpy(p->name, "Fake GPU"); p->major = 8; p->minor = 9; p->totalGlobalMem = total(); p->multiProcessorCount = 66;
    p->memoryBusWidth = 256; p->maxThreadsPerBlock = 1024;
    return cudaSuccess;
}
cudaError_t cudaFuncGetAttributes(cudaFuncAttributes* a, const void*) { std::memset(a, 0, sizeof *a); a->maxThreadsPerBlock = 1024; return cudaSuccess; }
cudaError_t cudaFuncSetAttribute(const void*, cudaFuncAttribute, int) { return cudaSuccess; }
cudaError_t cudaGetDriverEntryPointByVersion(const char *symbol, void **funcPtr, unsigned int cudaVersion, unsigned long long flags, enum cudaDriverEntryPointQueryResult *driverStatus) { *funcPtr = nullptr; return cudaErrorNotSupported; }
cudaError_t cudaGetLastError(void) { const cudaError_t e = g_last; g_last = cudaSuccess; return e; }
const char* cudaGetErrorString(cudaError_t e) { return e == cudaSuccess ? "no error" : e == cudaErrorMemoryAllocation ? "out of memory" : "fake error"; }

cudaError_t cudaStreamCreate(cudaStream_t* s) { *s = (cudaStream_t)std::malloc(8); return cudaSuccess; }
cudaError_t cudaStreamCreateWithFlags(cudaStream_t* s, unsigned) { return cudaStreamCreate(s); }
cudaError_t cudaStreamDestroy(cudaStream_t s) { std::free((void*)s); return cudaSuccess; }
cudaError_t cudaStreamSynchronize(cudaStream_t) { return cudaSuccess; }
cudaError_t cudaStreamWaitEvent(cudaStream_t, cudaEvent_t, unsigned) { return cudaSuccess; }
cudaError_t cudaEventCreate(cudaEvent_t* e) { *e = (cudaEvent_t)std::malloc(8); return cudaSuccess; }
cudaError_t cudaEventCreateWithFlags(cudaEvent_t* e, unsigned) { return cudaEventCreate(e); }
cudaError_t cudaEventDestroy(cudaEvent_t e) { std::free((void*)e); return cudaSuccess; }
cudaError_t cudaEventRecord(cudaEvent_t, cudaStream_t) { return cudaSuccess; }
cudaError_t cudaEventSynchronize(cudaEvent_t) { return cudaSuccess; }
cudaError_t cudaEventElapsedTime(float* ms, cudaEvent_t, cudaEvent_t) { *ms = 1; return cudaSuccess; }
cudaError_t cudaStreamBeginCapture(cudaStream_t, cudaStreamCaptureMode) { g_capture = new Graph(); return cudaSuccess; }
cudaError_t cudaStreamIsCapturing(cudaStream_t, cudaStreamCaptureStatus* s) { *s = g_capture ? cudaStreamCaptureStatusActive : cudaStreamCaptureStatusNone; return cudaSuccess; }
cudaError_t cudaStreamEndCapture(cudaStream_t, cudaGraph_t* g) { *g = (cudaGraph_t)g_capture; g_capture = nullptr; return cudaSuccess; }
cudaError_t cudaGraphInstantiate(cudaGraphExec_t* x, cudaGraph_t g, unsigned long long) { *x = (cudaGraphExec_t) new Graph(*(Graph*)g); return cudaSuccess; }
cudaError_t cudaGraphDestroy(cudaGraph_t g) { delete (Graph*)g; return cudaSuccess; }
cudaError_t cudaGraphLaunch(cudaGraphExec_t x, cudaStream_t) { for (auto& f : ((Graph*)x)->ops) f(); return cudaSuccess; }

cublasStatus_t cublasCreate(cublasHandle_t* h) { *h = (cublasHandle_t)std::malloc(8); return CUBLAS_STATUS_SUCCESS; }
cublasStatus_t cublasDestroy(cublasHandle_t h) { std::free((void*)h); return CUBLAS_STATUS_SUCCESS; }
cublasStatus_t cublasSetStream(cublasHandle_t, cudaStream_t) { return CUBLAS_STATUS_SUCCESS; }
cublasStatus_t cublasSetWorkspace(cublasHandle_t, void*, size_t) { return CUBLAS_STATUS_SUCCESS; }
cublasStatus_t cublasGemmEx(cublasHandle_t, cublasOperation_t, cublasOperation_t, int, int, int, const void*, const void*, cudaDataType, int, const void*, cudaDataType, int,
                            const void*, void*, cudaDataType, int, cublasComputeType_t, cublasGemmAlgo_t) { return CUBLAS_STATUS_SUCCESS; }
cublasStatus_t cublasGemmStridedBatchedEx(cublasHandle_t, cublasOperation_t, cublasOperation_t, int, int, int, const void*, const void*, cudaDataType, int, long long, const void*, cudaDataType, int, long long,
                                          const void*, void*, cudaDataType, int, long long, int, cublasComputeType_t, cublasGemmAlgo_t) { return CUBLAS_STATUS_SUCCESS; }
cublasStatus_t cublasSgemmStridedBatched(cublasHandle_t, cublasOperation_t, cublasOperation_t, int, int, int, const float*, const float*, int, long long, const float*, int, long long, const float*, float*, int, long long, int) { return CUBLAS_STATUS_SUCCESS; }
}
