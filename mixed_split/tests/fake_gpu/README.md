# ncx without a GPU

The real `ncx` program, linked against a stand-in for the CUDA runtime. It checks the mixed split with real processes,
sockets and shared memory on any Linux PC with a CUDA 13 toolkit. No card is touched.

```bash
CUDA=/usr/local/cuda-13.0 mixed_split/tests/fake_gpu/build.sh /tmp/ncx-fake
python3 mixed_split/tests/fake_gpu/run_split_tests.py /tmp/ncx-fake
```

- `fake_cuda.cpp`: card memory is ordinary memory, launches run at once, graphs are recorded and replayed.
- `fake_kernels.cpp`: ncx's launch functions without the arithmetic. Each row is one 64-bit value that depends on its input,
  the weights, the recurrent state and the cached rows.
- `fake_vision.cpp`: one row per picture cell, made from its pixels, in place of the picture encoder.
- `fake_dmtp.inc`: a drafter that checks the bookkeeping of its cells (`--dmtp5 toy`), in either process.
- `make_toy_dmtp.py`: a drafter's file without weights, for the real loader and the real draft steps.
- `make_toy_gguf.py`: a sparse model with the real tensor shapes and 8 blocks.

The drafter's launches are not imitated, but each one checks that the memory it touches is allocated (`fake::need`). A launch that
reaches beyond ends the program with `[fake card] ...`.

**It finds** wrong layers or weights, lost or doubled state steps, wrong positions, incomplete copies, and errors in the
protocol and in process handling. **It cannot find** wrong arithmetic, wrong stream order on a real card, driver problems,
or anything in the HIP build. Speeds mean nothing here.
