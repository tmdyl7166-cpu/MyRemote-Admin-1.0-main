# LOCAL_AI P3-B 云端运行环境审计报告 (P3B-02)

- 任务：P3-B 阶段（P3B-02 云端运行环境审计）
- 审计日期：2026-12-26（UTC+8）
- 执行环境：GitHub Codespaces (Linux, x86_64)
- 机器证据：本报告采集自 `uname`、`lscpu`、`free`、`df`、`python3`、`cmake`、`g++`、`curl` 等只读命令；未安装任何 llama.cpp 或模型。

## 1. 硬件与操作系统（实测）

| 检查项 | 实测值 | 命令/来源 |
|---|---|---|
| 操作系统 | Ubuntu 20.04.6 LTS (Focal Fossa) | `cat /etc/os-release` |
| 内核 | Linux 6.8.0-1073-azure #82~22.04.1-Ubuntu SMP x86_64 | `uname -a` |
| 架构 | x86_64 | `lscpu` / `uname -m` |
| CPU 型号 | AMD EPYC 7763 64-Core Processor | `lscpu` |
| CPU 核心/线程 | 4 vCPU；Socket 1，Core 2，Thread/core 2 | `lscpu` |
| 内存总量 | 15 Gi | `free -h` |
| 内存可用 | 10 Gi | `free -h` |
| 交换分区 | 0 B（无 Swap） | `free -h` |
| GPU | 不可用（`nvidia-smi` NOT FOUND、`nvcc` NOT FOUND、无 `/dev/nvidia*`） | `command -v` / `ls` |
| CUDA | 不支持（无 NVIDIA 工具链） | `command -v nvcc` |
| 磁盘总量（根） | 32 Gi（overlay） | `df -h /` |
| 磁盘可用（根） | 14 Gi（54% 已用） | `df -h /` |
| 磁盘已用（根） | 16 Gi | `df -h /` |

## 2. 软件与编译环境（实测）

| 检查项 | 实测值 | 命令/来源 |
|---|---|---|
| Python | 3.12.1 (`/home/codespace/.python/current/bin/python3`) | `python3 --version` |
| CMake | 3.16.3 | `cmake --version` |
| 编译器 g++ | 9.4.0 (Ubuntu 9.4.0-1ubuntu1~20.04.2) | `g++ --version` |
| 编译器 gcc | 9.4.0 (Ubuntu 9.4.0-1ubuntu1~20.04.2) | `gcc --version` |
| GNU Make | 4.2.1 | `make --version` |
| llama.cpp (`llama-server`) | **NOT FOUND** | `which llama-server` (exit 1) |
| llama.cpp (`llama-cli`) | **NOT FOUND** | `command -v llama-cli` |
| llama.cpp 源码目录 | `~/llama.cpp` NOT FOUND；`/usr/local/bin/llama*`、`/usr/bin/llama*`、`/opt/llama*` 均不存在 | `ls` |

## 3. 网络可用性（实测）

| 检查项 | 实测值 |
|---|---|
| Hugging Face (`https://huggingface.co`) | HTTP/2 200 —— **可达** |
| GitHub (`https://github.com`) | HTTP/2 200 —— **可达** |

## 4. Codespaces 环境确认

| 检查项 | 实测值 |
|---|---|
| CODESPACES 环境变量 | `true` |
| cgroup 内存限制 (`memory.max`) | `max`（无显式 cgroup 硬限制，受宿主机可用内存约束） |
| 实际可用内存 | 约 10 Gi |

## 5. 环境审计结论

| 验收条件 | 状态 | 说明 |
|---|---|---|
| 云端环境审计完成 | DONE | 以上全部实测采集 |
| 是否存在 GPU | 否 | 无 NVIDIA/CUDA，按 **CPU 模式** 设计验证 |
| GPU 是否可被环境访问 | N/A | 无 GPU，标记 N/A |
| 磁盘容量是否足够 | 是 | 根分区可用 14 Gi，足够下载小型 GGUF 模型与编译 llama.cpp |
| 是否具备编译 llama.cpp 的条件 | 是 | cmake 3.16.3 + g++ 9.4.0 + make 4.2.1 均已安装 |
| 模型下载是否受网络限制 | 否 | Hugging Face 与 GitHub 均可达 (HTTP 200) |
| llama.cpp 当前是否已安装 | 否 | 需在 P3B-04 通过源码编译安装 |
| 内存限制 | 15 Gi 总 / 10 Gi 可用 | 适合加载小型量化 GGUF（1–3B 参数，Q4/Q8），不适合大型模型 |

**P3B-02 结论：环境审计完成。无 GPU，按 **CPU 模式** 进行。内存 15 Gi/可用 10 Gi、磁盘可用 14 Gi、网络可达、具备编译条件。建议选择适合 CPU 推理的小型量化 GGUF 模型（如 1–3B 参数 Q4_0），不得虚报 GPU 推理能力。**

（完）