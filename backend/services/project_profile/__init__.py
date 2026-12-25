"""项目源码档案与静态情报服务包（TASK-PI-001）

模块划分：

- `git_reader`：4 条只读 git 查询 + 路径校验（不发网络请求、不写仓库）；
- `detectors`：12 类项目的静态识别（只看文件存在性与清单内容）；
- `scanner`：静态读取源码，产出语言/依赖/配置/入口/模块/风险；
- `profile`：档案与扫描记录的持久化、证据留存、审计留痕。

不含任何"执行"能力：不跑仓库脚本、不装依赖、不构建、不测试、不部署。
"""

from backend.services.project_profile import detectors, git_reader, profile, scanner

__all__ = ["detectors", "git_reader", "profile", "scanner"]
