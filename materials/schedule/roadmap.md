# 项目执行计划与分工

> **项目**：区块链锚定的多策略组合回测与执行框架（Trade 轨道）
> **小组**：CHEN, Yongfan; LI, Linglang; WU, Biyang
> **更新日期**：2026-11-20
> 配套文档：[design-document.md](design-document.md)

---

## 1. 总体策略

中期前做**一条能完整走通的"垂直切片"（vertical slice）**：每一层都碰、但每层只做最小可用，让
"数据 → 回测 → 哈希 → 上链 → 验证 → 篡改检测" 这条主线从头跑到尾。中期后再把各层做深、做满。

---

## 2. 中期前完成（约 30–40%）

### P0 — 必须跑通（中期核心）

| 模块 | 具体交付 | 对应文件 |
|------|----------|----------|
| 数据层（最小版） | 1 份小数据集（合成价格序列），冻结 + 哈希 | `data/`、`data/data_manifest.json` |
| 回测引擎 | 事件循环 + 2 策略（动量/均值回归）+ 等权组合 + 成本模型 + Sharpe/最大回撤 | `engine/`、`strategies/` |
| 清单与哈希 | canonical 序列化 + 组件哈希 + 生成 manifest + manifest_hash | `manifest/` |
| 合约 + 锚定 | ManifestRegistry.sol 部署到 anvil + web3.py 发 anchor 交易 | `contracts/` |
| CLI anchor | 一条命令：跑回测 → 出清单 → 上链 | `cli/anchor.py` |

### P1 — 演示加分项（中期尽量做）

| 模块 | 交付 |
|------|------|
| CLI verify | 重算哈希 + 查链上 + 重跑，输出 PASS/FAIL |
| CLI detect | 改参数/数据能精确指出被改组件（演示亮点） |
| demo.py | 一键演示脚本 + equity curve 图 |

---

## 3. 中期后三人分工（剩余约 60%）

按架构三层分，与 [design-document.md](design-document.md) §16 里程碑对齐，各自主导一层。

### 成员 1 — 引擎与策略层（Engine & Strategies）

- 第 3 个策略、更细的成本模型、做空/多资产支持
- 纸面交易执行器 `paper/executor.py`
- 确定性强化（跨平台容差、平台记录）
- 引擎单测补全 + 评估基准（复现性、验证耗时）

### 成员 2 — 区块链层（Blockchain & Anchoring）

- 合约增强（访问控制选项、gas 优化、事件完善）
- 链下存储扩展：IPFS / Merkle 树（可选加分）
- 部署脚本 + 合约测试（forge/hardhat test）
- gas 计量基准报告

### 成员 3 — 清单/验证/报告层（Manifest & Verification & Report）

- CLI verify/detect 完善（详细 diff 报告）
- 篡改检测测试套件（覆盖数据/参数/日志/代码四类改动）
- 最终研究报告 + 汇报材料 + 文档

> 中期前 P0/P1 三人协作完成（每人主导自己那层），中期后各自推进上述分工，交叉 review。

---

## 4. 演示框架方案

**结论：需要，但只做轻量 CLI + 演示脚本，不做 Web dashboard。**

`scripts/demo.py` — 一条命令跑全程，20–30 秒 live 演示：

1. 跑回测 → 打印 Sharpe、最大回撤，画 equity curve
2. 生成 manifest → 打印 manifest_hash
3. 上链 → 打印 tx hash / 出块号
4. **篡改演示（亮点）**：脚本自动改一个参数 → `detect` 打印 FAIL 并指出具体文件
5. 恢复 → `verify` 打印 PASS

**演示要点**：数据小、秒级跑完；equity curve 图和交易回执提前存图，PPT 备用。
叙事线：结果 → 锚定 → 有人动手脚 → 被检测到 → 恢复可验证。**"篡改检测"是评委记住的点。**

---

## 5. 里程碑一览

| 阶段 | 交付物 | 主导 |
|------|--------|------|
| M0（中期前） | 数据层 + 引擎 + 2 策略 + 清单哈希 + 合约 + CLI anchor | 全体 |
| M1（中期前） | verify/detect + demo.py + equity curve | 全体 |
| M2 | 第 3 策略 + 纸面交易 + 引擎基准 | 成员 1 |
| M3 | 合约增强 + IPFS/Merkle + gas 报告 | 成员 2 |
| M4 | 验证器完善 + 篡改套件 + 研究报告 | 成员 3 |
