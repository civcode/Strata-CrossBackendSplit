#!/bin/bash
# build.sh OUTDIR: the real ncx with the mixed split, linked against the fake GPU runtime (README.md).
# Needs nvcc and the CUDA 13 headers, no GPU.  CUDA=/usr/local/cuda-13.0 build.sh /tmp/ncx-fake   (optional: BUILD_ID=name)
set -e
CUDA=${CUDA:-/usr/local/cuda-13.0}; O=${1:?output directory}; mkdir -p "$O"; O=$(cd "$O" && pwd)
F=$(cd "$(dirname "$0")" && pwd); R=$(cd "$F/../../.." && pwd); E=$R/engine; N=$E/src/nemochonk; Z=$E/third_party/zstd-dec
mkdir -p "$O/gen"; printf '#pragma once\n#define NCX_MIXED_BUILD_ID "%s"\n' "${BUILD_ID:-fake}" > "$O/gen/ncx_build_id.hpp"
INC="-I$CUDA/include -I$N -I$N/ncx -I$O/gen -I$E/include -I$E -I$E/src/quant -I$R/mixed_split/include -I$E/third_party/stb -I$Z"
DEF=(-DNCX_VERSION=\"fake\" ${MIXED--DSTRATA_MIXED_SPLIT=1})
# device code is compiled without optimization: it is never run
cu() { local o=$O/$(basename "$1" .cu).o; [ "$o" -nt "$1" ] && [ -z "$2" ] || "$CUDA/bin/nvcc" -std=c++17 -O1 -arch=sm_89 --expt-relaxed-constexpr -Xptxas -O0 -w $INC "${DEF[@]}" -c "$1" -o "$o"; }
cx() { local o=$O/$(basename "$1" .cpp).o; [ "$o" -nt "$1" ] && [ -z "$3" ] || g++ -std=c++20 -O1 -w $2 $INC "${DEF[@]}" -c "$1" -o "$o"; }
# ncx_main.cu from a folder of links, with a toy drafter in front of the real one (fake_dmtp.inc)
rm -rf "$O/src"; mkdir -p "$O/src"; ln -s $N/ncx/* "$O/src/"; rm "$O/src/ncx_dmtp.inc" "$O/src/ncx_spec2.inc"
{ cat $F/fake_dmtp.inc; sed -e '/^bool Engine::load_dmtp(/a if (toy_dmtp::load(*this, path)) return true;' -e '/^void Engine::mtp_begin_request(/a if (toy_dmtp::on) { toy_dmtp::begin(); return; }' \
  -e '/^ncx::MtpProxyResult Engine::mtp_draft_step(/a if (toy_dmtp::on) return toy_dmtp::step(*this, tok_or_null, cell_pos, step_kind);' $N/ncx/ncx_dmtp.inc; } > "$O/src/ncx_dmtp.inc"
sed -e '/^static void mtp_kv_only(.*{$/a if (toy_dmtp::on) { toy_dmtp::cells(e, tok, hidden, N, save_last_anchor); return; }' $N/ncx/ncx_spec2.inc > "$O/src/ncx_spec2.inc"
[ $(grep -c "toy_dmtp::on)\|toy_dmtp::load(" "$O/src/ncx_dmtp.inc") = 3 ] && grep -q "toy_dmtp::cells" "$O/src/ncx_spec2.inc"
(cu $N/ncx/ncx_kernels.cu; cu $N/ncx/ncx_vision.cu; cu $N/ncx/ncx_peer.cu) & A=$!
(cu $N/nc_kernels.cu; cu $N/nc_kquant_kernels.cu; cu $O/src/ncx_main.cu always) & B=$!
wait $A; wait $B
for f in $N/ncx/ncx_sm120_stub.cpp $N/ncx/ncx_pack.cpp $N/ncx/ncx_vision_img.cpp $N/ncx/ncx_cpu_expert.cpp $E/src/spec/suffix_drafter.cpp; do cx $f; done
cx $N/ncx/ncx_vision_cpu.cpp "-mavx2 -mfma -mf16c"
for f in shared_region front_link worker_process; do cx $R/mixed_split/src/$f.cpp "" always; done
for f in $Z/common/*.c $Z/decompress/*.c; do o=$O/z_$(basename $f .c).o; [ -f $o ] || gcc -O1 -w -DZSTD_DISABLE_ASM=1 -I$Z -I$Z/common -c $f -o $o; done
g++ -std=c++20 -O2 -w -I$CUDA/include -c $F/fake_cuda.cpp -o $O/fake_cuda.obj
g++ -std=c++20 -O2 -w -fpermissive $INC "${DEF[@]}" -c $F/fake_kernels.cpp -o $O/fake_kernels.obj
g++ -std=c++20 -O2 -w $INC -c $F/fake_vision.cpp -o $O/fake_vision.obj
g++ -Wl,-z,muldefs $O/fake_kernels.obj $O/fake_vision.obj $O/*.o $O/fake_cuda.obj -lpthread -ldl -o $O/ncx
echo "$O/ncx"
