"""LyncUI 性能基线工具。

- ``benchmarks.bench_headless``：Tier 1 无头微基准（CI 可跑、确定性）
- ``benchmarks.bench_e2e``：Tier 2 Windows 端到端帧基准（真实 Direct2D）
- ``benchmarks.compare``：与基线 JSON 对比，超阈值回归报警

运行方式见 ``benchmarks/README.md``。本目录不参与 pytest 收集
（``pyproject.toml`` 的 ``norecursedirs`` 已排除）。
"""
