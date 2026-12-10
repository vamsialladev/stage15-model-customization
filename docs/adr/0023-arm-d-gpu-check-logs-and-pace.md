# ADR 0023: Arm D's GPU check reads what llama.cpp b13006 prints; server logs come back; the fallback is paced

- **Status:** Accepted (2026-12-10, owner decision N, after session `m4s3r2` measured everything but arm D)
- **Context:** in `m4s3r2` (verification rows 98–99) the CUDA `llama-server` answered its health check, but the job
  found no "offloaded N/M layers to GPU" line in its log, treated it as a CPU run and stopped it. The registered
  fallback (the CPU build, one thread per visible CPU: 48) answered 2 of 10 cases in 1.6 h, and the in-pod deadline
  ended the job. The server's log stayed on the pod, so the cause could not be read. The pinned source (llama.cpp
  `b13006`, commit `0379ee26`) gives it:
  - `common/common.h`: `params.verbosity = 3` (the log threshold); `common/log.cpp`: `common_log_get_verbosity`
    maps the library's INFO messages to level 4 (TRACE), and `common_log_default_callback` drops anything above the
    threshold. So at the default, **none of the model-loading lines are printed**.
  - `src/llama-model.cpp` `load_tensors`: "offloaded %d/%d layers to GPU" is printed from the *requested* layer count
    whenever the build supports GPU offload, whatever the device did; then "%12s model buffer size = %8.2f MiB" per
    buffer. CUDA device buffers are named `CUDA<n>` (`ggml-cuda.cu`, `GGML_CUDA_NAME + device`); its pinned host
    memory is `CUDA_Host`. The input layer always stays on the CPU.
  - `tools/server/server-context.cpp`: the timing lines ("prompt eval time =", "eval time =", "total time =") are
    printed at the default; prompt tokens only at debug (5).
  The original check was written before llama.cpp had run anywhere (verification row 48), and its test's fake server
  printed a line the real one never prints at default settings: a test passing for the wrong reason.
- **Decision (owner, 2026-12-10):**
  - **The GPU server runs with `--verbosity 4`** (`steps.LLAMA_LOAD_LOG_VERBOSITY`), and arm D counts as on the GPU
    only if both hold (`steps.all_on_gpu`): every layer offloaded (N = M), **and** the `CUDA<n>` model buffers hold at
    least half of all model buffer bytes. The job logs the check's reason either way.
  - **Every llama.cpp server's log comes back** in `out/logs/<name>.log` (fetched with the results): the whole load
    section as soon as the server answers, rewritten on stop with the warning, error and timing lines after it. Info
    and trace lines after the load are dropped, so no request text comes back.
  - **Threads from the pod's CPU share** (`steps.cpu_share`): the cgroup quota (`cpu.max`, or the v1 cfs files),
    rounded down, at most the visible CPUs, at least 1; logged. The GPU server and the CPU fallback use it; the latency
    server keeps its registered 4 pinned threads and refuses a share below 4.
  - **A request loop that cannot finish stops early** (`steps.check_pace`, `pod_job.Paced`): before each request, the
    requests left times the *fastest* request so far (divided by the requests in flight) must fit before the job's
    stop time (the in-pod deadline minus 8 minutes); otherwise the step stops with "error: step stopped early" and the
    job exits 1, so `wait` saves, fetches and tears down. The fastest request is a lower bound, so this never stops a
    loop that could have finished. It applies to every evaluation and throughput loop.
  - **Session `m4s3d`**: session 3 from the merge on (data, inputs, merge, arm D dev, arm D latency), nothing else.
    Its merge takes the median seed from `results/m4/median_seed.json`, written on the laptop by
    `scripts/median_seed.py` from C's dev runs scored by the repo's scorer (C13: 270, C42: 268, C1234: 274 of 300;
    median C13). `up` refuses `m4s3d` and `m5` until that record exists.
- **Tradeoff:**
  - The TRACE threshold makes the GPU server's own log longer; only the load section and timing lines come back.
  - The 50% buffer rule is a floor, not a measurement of speed; the timing lines and the per-request times are the
    measurement.
  - The pace check reads the job's stop time from the pod's environment; without it (laptop, tests) nothing is paced.
  - The fallback is still the registered one; it now uses a sane thread count and cannot burn the session.
- **Tests:** `tests/test_arm_d.py` (the check against b13006's formats, the threshold, the CPU share, the pace check,
  the kept log; two rehearsals of `m4s3d`'s job: the real `Server` starts a stand-in `llama-server` process,
  `tests/fake_llama_server.py`, that logs by b13006's rules, once with a GPU and once without one, where the fallback
  is stopped after one request), `tests/test_pod_job.py` (servers, fallback, share, pace), `tests/test_pod_parts.py`
  (the `m4s3d` plan, the median seed record re-scored from the committed runs), `tests/test_pod_session.py` (`up`
  refuses without the record; the laptop side of `m4s3d` end to end with no manual step). 19 planted bugs (guards "Arm
  D GPU check", "Server logs come back", "CPU share", "Pace check", "Arm D only session"), and the old "Arm D on the
  GPU" bug re-pointed at the new check.
