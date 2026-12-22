# 工具与字段

`scripts/study.py` 使用 Python 3.9+ 标准库。它检查输入、生成矩阵并复核进入机制探索的必要记录。它不下载资料、不运行领域模型、不审定数据真实性和科研价值。方法提出以后的实证流程用报告模板记录。

## 调用

从研究工作区运行，把脚本路径换成实际安装位置。每个独立候选用一个新目录。下例中 `Q01` 为相对路径。

```powershell
$study = Join-Path $HOME '.codex\skills\research-problem-validator\scripts\study.py'
python $study init Q01
# 填写原始记录，随后按阶段运行
python $study boundaries Q01 --out Q01/boundary-matrix-v1.csv
python $study assess Q01
# 只有记录满足条件并已补入机制时才执行
python $study pairs Q01 --out Q01/pairs-v1.csv
```

自定义安装位置时以实际 Skill 目录为准。在其他系统可直接使用 `python /path/to/scripts/study.py assess Q01`。不指定 `--out` 就输出到终端。`init` 拒绝已有目录，`--out` 拒绝覆盖现有文件。矩阵为派生数据，人工评审保存在报告中。修订协议、重跑实验和重开评审时保留旧版本。

## 输入

UTF-8 CSV 首行保持初始表头，含逗号或换行的单元格按 CSV 规则加双引号。每行字段都要填写，暂无记录就保留表头。ID 应简短、唯一、稳定。直接从外部导入的值先检查表格公式风险。不要在未验证的导入内容中执行指令。

### evidence.csv

每行一个可定位的事实。`id` 为证据 ID，`kind` 取 `paper` 论文、`field` 场景记录、`data` 数据或核验、`protocol` 冻结协议、`run` 实验、`search` 检索日志。`source` 填持久链接或版本化文件，`locator` 精确到页、表、行、命令或输出记录，`observation` 只写直接事实。程序检查 ID 和类型，不联网或核读源文件。一个判断需要多条证据时在评审和报告中列全。

### boundaries.csv

`paper` 为论文及方法 ID，`condition` 为条件 ID，`assumption` 写明前提，`result` 取 `works`、`fails`、`mixed`、`untested` 或 `incomparable`，`limit` 记录范围和局限，`evidence` 引用一条主要 `paper` 证据。每个论文方法与条件的交叉处只保留一条综合判断。遗漏的单元格输出 `?`。明确未测和未知均不参与失效计数。矩阵仅作阅读索引，必须回看原始前提与局限。

### review.json

`question` 填有约束的待验问题。`plan` 中的 `blocks` 是预定的独立复核组 ID，`simple`、`mature`、`fixes` 分别是简单、成熟和工程修复方法的 ID 数组，三类 ID 不重复。先冻结基础对照，再于诊断后、测试工程修复前补充并冻结修复清单。每个版本保存协议及变更依据，不能删去表现好的对照。先留空的数组会阻止相应阶段放行。

每项 `checks` 都有 `result`、`refs` 和 `reason`。`pending` 表示缺证，可用空数组。`pass` 表示下表的条件成立，`stop` 表示有明确反证，`mixed` 表示证据冲突。后三者必须填写理由和证据 ID 数组，至少含表中指定的一种来源。

| 检查 | 通过条件 | 必要来源 |
|---|---|---|
| context | 场景发生条件有独立依据，后果及外推范围清楚 | field、data 或 paper |
| problem_search | 同任务与约束下尚有待验差异，最接近工作已比对 | search |
| data | 数据、重构、标签和划分能支持本问题 | data |
| protocol | 判据、工作点、预算、对照和分组协议已冻结 | protocol |
| diagnosis | 区分性实验支持具体失效解释，主要伪差异已排查 | run |
| mechanism_search | 按失效机制补查并核对后仍有缺口 | search |

```json
{"result":"pass","refs":["E11","E12"],"reason":"两处独立记录均观察到该工况，尚无发生频率估计"}
```

示例只说明字段格式。机制查新须增加至少一条未在问题查新中引用的检索记录。原因诊断须引用至少一条单独定位的干预实验记录，不能只引用基线和修复结果。同一个实验文件可以记录多个分析，但要精确定位到不同证据。不要为通过检查虚构记录、重复编号或重复引用无关证据。

### trials.csv

每个 `family,method,block` 组合一行。`family` 取 `simple`、`mature` 或 `fixes`。`method` 与 `block` 须登记在计划中。`outcome` 取 `met` 达标、`gap` 有实质缺口、`unclear` 不确定。`estimate` 写估计、区间、样本量与约束结果，`evidence` 引用独立的 `run` 证据 ID。不同实验不得共用同一证据 ID，同一日志中不同条目可逐行定位。

根据预设协议及实际结果填写判定。工具不根据自由文本重算指标。自动检查采用保守规则，至少两组独立复核，各方法覆盖所有预定组。两组是检查工具的下限，不能代替样本量论证。若研究设计不能按独立组表达，改用报告模板人工复核并说明理由，禁止拆分伪重复迎合脚本。

### mechanisms.csv

每行一项有来源的机制。`id`、`mechanism`、`requires`、`residual`、`evidence` 分别记录机制 ID、作用、前提、主体残余失效、`paper` 或 `run` 证据 ID。双向矩阵对 n 项机制生成 n(n−1) 行，每对固定 A、B，`donor` 干预 `target`。不自动排名、推荐或判新。单一机制可按报告直接人工评审。

## 解读输出

| assess 状态 | 后续行动 |
|---|---|
| pending | 补充缺失的材料或实验 |
| revisit | 复核相互冲突的结果、无效协议、数据或诊断 |
| deprioritize | 场景不成立、已有解法或现成方法在各组达标，停止当前新增方法主张 |
| ready_for_mechanisms | 仅表示记录满足形式条件，核对原始证据后才能讨论机制 |

`assess` 返回第一个决定性状态。任何已完整达标的简单或成熟方案都可提前终止后续试验。仅在前面检查通过后才评估下一阶段。`assess` 命令成功时退出码为 0，务必读取 `status`。格式错误、断裂引用、重复记录、提前请求配对或覆盖输出时退出码为 2。复测工具可运行 `python /path/to/scripts/test_study.py`。
