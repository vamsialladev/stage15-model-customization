"""A stand-in for llama.cpp b13006's `llama-server` start-up, for the arm D rehearsal ($0, no GPU, no sockets: the
tests never open one, loopback included).

It writes the load log the way the pinned source does (common/log.cpp, src/llama-model.cpp at commit 0379ee26):
lines "<time> <level> <text>"; the library's INFO lines (devices, "offloaded N/M layers to GPU", model buffer sizes)
count as verbosity 4 and appear only with `--verbosity 4` or more (the default is 3). Then it says it is listening
and waits to be stopped. Requests are played by the test's endpoint, which appends the server's request and timing
lines to the same log. Environment:

    FAKE_LLAMA_MODE   gpu (the device takes the layers) | no-device (CUDA build, no usable GPU: the offload line
                      is printed from the requested count, every buffer is on the CPU)
"""

from __future__ import annotations

import argparse
import os
import sys
import time

T0 = time.perf_counter()


def line(level: str, text: str) -> None:
    ms = int((time.perf_counter() - T0) * 1000)
    print(f"0.{ms // 60000:02d}.{ms // 1000 % 60:03d}.{ms % 1000:03d} {level} {text}", flush=True)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("-m")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, required=True)
    p.add_argument("-t", type=int, default=1)
    p.add_argument("-ngl", type=int, default=0)
    p.add_argument("--verbosity", type=int, default=3)
    args, _ = p.parse_known_args()
    mode = os.environ.get("FAKE_LLAMA_MODE", "gpu")
    trace = args.verbosity >= 4  # b13006: library INFO -> verbosity 4

    line("I", f"common_init: verbosity = {args.verbosity} (adjust with the `-lv N` CLI arg)")
    if trace:
        if mode == "gpu":
            line("I", "ggml_cuda_init: found 1 CUDA devices (Total VRAM: 22563 MiB):")
        line("I", "load_tensors: loading model tensors, this can take a while... (mmap = true)")
        if args.ngl > 0:  # llama_supports_gpu_offload() is true in a CUDA build, whatever the device did
            n = min(args.ngl, 37)
            line("I", "load_tensors: offloading output layer to GPU")
            line("I", f"load_tensors: offloading {max(0, n - 1)} repeating layers to GPU")
            line("I", f"load_tensors: offloaded {n}/37 layers to GPU")
        if mode == "gpu" and args.ngl > 0:
            line("I", "load_tensors:        CUDA0 model buffer size =  2103.45 MiB")
            line("I", "load_tensors:   CPU_Mapped model buffer size =   303.75 MiB")
        else:
            line("I", "load_tensors:   CPU_Mapped model buffer size =  2407.20 MiB")
    line("I", f"main: server is listening on http://{args.host}:{args.port}")
    while True:
        time.sleep(1)


if __name__ == "__main__":
    sys.exit(main())
