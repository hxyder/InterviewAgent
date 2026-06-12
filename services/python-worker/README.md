# ShadowTwin Python Worker

Run from the repository root:

```powershell
pnpm run sync:worker
pnpm run dev:worker
```

The worker defaults to mock LLM mode unless `SHADOWTWIN_MOCK_LLM=false` and `DEEPSEEK_API_KEY` are set.

For GPU ASR on Windows, install the worker with the `audio` and `gpu` extras. The worker defaults to `SHADOWTWIN_ASR_DEVICE=auto`, prefers CUDA/FP16 when the NVIDIA runtime DLLs are present, and falls back to CPU/int8 unless `SHADOWTWIN_ASR_ALLOW_CPU_FALLBACK=false`.
