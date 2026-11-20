# backtest-anchor

区块链锚定的多策略组合回测与执行框架（MSBD5017 Trade 轨道）。

将每次回测运行的完整上下文（数据、代码、参数、输出）通过 SHA-256 提交为运行清单
`manifest.json`，再把清单哈希锚定到链上 Solidity 注册合约；CLI 验证器可独立复现与检测篡改。

## 目录结构

```
engine/       回测引擎（backtester / portfolio / metrics / cost）
strategies/   策略（momentum / mean_reversion）
data/         版本化数据（prices_v1.csv，冻结不可变）
manifest/     清单与哈希（canonical / hashing / manifest）
contracts/    Solidity 注册合约 ManifestRegistry.sol
chain/        链上交互（编译 / 部署 / anchor）
cli/          anchor 命令
run.py        离线流水线（回测 -> 输出 -> 清单）
verify.py     验证与篡改检测
demo.py       中期汇报演示脚本
```

## 安装依赖

```bash
pip install -r requirements.txt
```

## 快速开始

```bash
# 1) 生成合成数据（只需一次）
python data/generate_data.py

# 2) 离线回测：数据 -> 回测 -> 输出 -> 清单
python run.py --run-id demo-001 --out-dir runs/demo-001

# 3) 回测 + 上链锚定（默认 eth_tester 内存链，无需外部节点）
python -m cli.anchor --run-id demo-001

# 4) 中期汇报演示（回测 -> 上链 -> 篡改检测 -> 验证通过）
python demo.py

# 5) 跑多组场景，产出 JSON + 可视化到 results/
python experiments.py
```

> 功能与链路说明见 [demo-explanation.md](demo-explanation.md)。
> 各组结果的意义解读见 [results/results_analysis.md](results/results_analysis.md)。

若要指向本地 anvil/hardhat 节点（持久链、跨进程验证）：

```bash
anvil &   # 或 npx hardhat node
ETH_RPC_URL=http://127.0.0.1:8545 python -m cli.anchor --run-id demo-001
```

## 核心概念

- **manifest_hash**：覆盖 data/code/config/outputs/environment 的确定性哈希（不含
  run_id/时间戳），相同输入必得相同哈希，任何改动都会改变哈希。
- **上链只存 32 字节哈希**，完整运行包留在链下（`runs/<run_id>/`）。
- **篡改检测**：`verify.py` 重算各组件哈希并定位被改组件（data / code / config / output:*）。

## 评估指标（对应 Proposal）

| 指标 | 如何获得 |
|------|----------|
| 复现性 | 同一配置重复运行 manifest_hash 一致（见 `demo.py` 或对比两次 `run.py`） |
| 篡改检出 | `demo.py` STEP 3 改参数被定位为 `config` |
| 验证耗时 | 计时 `verify_integrity` |
| gas 消耗 | `anchor gas`（demo/CLI 输出），实测约 117k（含冷 SSTORE + 字符串存储） |
