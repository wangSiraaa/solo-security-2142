# 离线整改台（虚构安全公告 1359）

零第三方依赖的 Python 标准库实现。所有部件号、版本、人员、PID、单据均为纸面虚构。

## 结论

在随仓库附带的三台机器确定性重演中：

| 机号 | 角色 | 当前结论 |
|---|---|---|
| **`TERM-YI`（乙桌）** | 批读 + 单读均有旧 `DCP-710 1.8.4`，今晚获得唯一换件窗口 | **能取得并持有有效的最终整改结单 `CL-YI-FINAL`**。新清点回执证明两个旧 PID 已退出，新 PID 运行 `2.0.1-fictional`。 |
| `TERM-JIA`（甲桌） | 同样有批读/单读旧件；已转人工并停用两个调用功能 | 昨天的临时结单 `CL-JIA-TMP-YDAY` 仍真实有效，范围只到 `SHIFT-2-FRI-PM`，且只承诺今晚人工最多完成 20 件。它还不是无条件最终结单；补一张覆盖两个实例的持久/可靠停用回执后，可按 `FUNCTIONS_DISABLED` 直接最终结单。 |
| `TERM-BING`（丙机） | 旧单读组件、不能停办、原有备用机 | 曾仅凭新现场清点直接结单；回退到旧进程/旧版本后，旧结单作为不可变纸面记录保留，但当前不再有效，工单重新打开。备用机 `SPARE-BING-1` 外借后，不能再许诺“不停业换件”。 |

因此，**按“撤回旧公告并由订正后的 R2 接替”的完整公告订正口径，当前能收到有效无条件最终整改结单的是乙桌 `TERM-YI`。**

如果“撤回旧公告”是指**只撤回、没有任何生效的订正公告**，则严格地说：任何终端都不能新开立“公告整改结单”；只能保留真实维修记录，或开立 `WITHDRAWN_BULLETIN` 公告撤回核销单。已有结单仍是真实历史凭证，但不再是当前生效公告下的整改结论。

## 运行

```bash
python3 -m remediation_desk.seed     # 重新生成 data/desk.json
python3 -m remediation_desk answer   # 查看结论
python3 -m remediation_desk board    # 工程师待办和所需新证据
python3 -m remediation_desk ticket TERM-YI
./desk show TERM-BING                # 等价包装脚本
python3 -m unittest discover -s tests -v
```

默认数据文件是 `data/desk.json`。多数命令也可用 `--data /tmp/other.json` 指定其他纸面台账；全局参数要放在子命令前：

```bash
python3 -m remediation_desk --data /tmp/desk.json show TERM-JIA
```

## 已实现的能力

- **公告订正**：公告按 `code + revision` 追加；旧版本可 `WITHDRAWN` 或 `SUPERSEDED`，不会就地改写历史。版本区间支持 `>=`、`<`、`<=`、`==` 等约束。
- **适用范围**：按部件号、受影响版本区间、功能启用条件匹配。整机镜像版本很新，也不会掩盖旧子部件。
- **终端清单上报**：清单是追加的不可变报告；可记录部件安装版本、功能开关、PID、运行版本和 `RUNNING/EXITED` 状态。
- **运行进程切换校验**：装了修正包但旧 PID/旧运行副本仍在运行时，换件路径不成立。必须证明旧 PID 退出，并有运行修正版的新进程清点回执。
- **维修回执**：记录换件、版本变化、覆盖的部件槽位和纸面回执号。
- **两种供应商认可的整改路径**：
  1. `REPLACED_NEW_PROCESS`：修正部件 + 旧进程退出 + 新进程清点；维修回执不是必需，合格的新清单本身可以作为证据。
  2. `FUNCTIONS_DISABLED`：持久、可靠地停用所有调用旧件的功能，旧进程退出，并有签署/锁定性质的停用回执。
- **临时控制结单**：有时限、容量边界和不依赖替班的范围说明；替班报告变化只追加新报告，不重写旧结单。
- **按机号查单**：`show` / `ticket` 输出整机版本、每个受影响实例、当前状态、解除待办所需证据、结单及当前效力。
- **备用资源事件**：备用机预留/外借只影响“不停业换件”的承诺，不会被误算成目标机已经整改。
- **纯标准库 JSON 存储**：适合离线环境和测试复制。

## 常用写入命令

```bash
# 上报一份完整清单（JSON 中给 components 数组，或 {"components": [...]}）
python3 -m remediation_desk inventory TERM-JIA --file /tmp/inv.json

# 维修回执
python3 -m remediation_desk receipt TERM-YI \
  --receipt-id RR-1 --part DCP-710 \
  --from-version 1.8.4 --to-version 2.0.1-fictional \
  --uid YI-batch --uid YI-single

# 持久停用回执；临时控制加 --temporary --until SHIFT-2-FRI-PM
python3 -m remediation_desk disable TERM-JIA \
  --uid JIA-batch --uid JIA-single \
  --function BATCH_READ --function SINGLE_READ

# 人员/备用机报告均为追加事件
python3 -m remediation_desk staffing --desk DESK-YI --shift SHIFT-1-FRI-AM --unavailable
python3 -m remediation_desk resource SPARE-BING-1 --event LOANED_OUT \
  --linked-machine TERM-OTHER-9 --available false

# 证据足够时结单
python3 -m remediation_desk close TERM-JIA --kind final --route FUNCTIONS_DISABLED
python3 -m remediation_desk close TERM-JIA --kind temporary

# 撤回公告，或用 JSON 追加订正公告
python3 -m remediation_desk withdraw ADV-DCP710-R2 --reason "supplier recall"
python3 -m remediation_desk correct-advisory --file examples/correct-advisory.json
```

## 今晚窗口和班次承诺

确定性排班结论由 `remediation_desk/scheduling.py` 生成，也存于 `data/desk.json` 的 `plans`：

1. **唯一换件窗口给乙桌 `TERM-YI`**：明早 10 件已约，当前无可靠人工代录；不停业/不换件无法满足明早正常开台。换件后必须拿到 `INV-YI-NEW-PROCESS` 才承诺明早 normal service。
2. **甲桌 `TERM-JIA` 先做功能性停用并转人工**：它正在暴露中，但有安全人工通道；批读和单读两个调用方都必须停用，旧 PID 4101/4102 必须退出。
3. **承诺边界**：甲桌今晚只能承诺人工完成 20 件，剩余 20 件结转；不能承诺今晚清完 40 件。临时控制持续到 `SHIFT-2-FRI-PM`，下一个换件窗口 `WINDOW-NEXT-AFTER-TWO-SHIFTS` 后再恢复完整功能或最终结单。甲桌明天休息，因此不对外承诺明早 scanner service。
4. **替班报告变化**：追加新的排班报告并重算当前能力；昨天的 `CL-JIA-TMP-YDAY` 因明确写了 `staffing_dependency=NONE_REQUIRED` 和容量上限，不会因替班消息翻转而被改写或夸大。未经确认的反复报告不足以移动今晚已经按硬约束做出的窗口决定。
5. **底线**：任何一桌照常开放时，要么有当前有效的最终结单，要么所有受影响调用功能保持可靠停用且旧进程已退出。

## 丙机的状态迁移

测试和种子数据完整覆盖题目要求的三段：

1. 有备用机且不能停办 → 可开立 `NO_DOWNTIME_REPLACE` 工单/承诺。
2. 新的现场清单证明旧 PID `6101 EXITED`、新 PID `6201` 运行 `2.0.0-fictional` → 即使没有单独维修回执，也直接开立过 `CL-BING-BRIEF-FINAL`。
3. 后续清单显示旧版本 `1.9.4` 和旧运行副本 PID `6301 RUNNING`，且备用机外借 → 工单重开，旧结单当前无效，`promise.status=IMPOSSIBLE`。借备用机给别人不是整改，也不能继续承诺不停业换件。

## 代码结构

- `remediation_desk/versions.py`：虚构版本和区间。
- `remediation_desk/models.py`：枚举、JSON 存储默认值。
- `remediation_desk/desk.py`：写入侧/仓储操作。
- `remediation_desk/rules.py`：公告匹配、实例同步、结单资格、结单效力核验。
- `remediation_desk/scheduling.py`：今晚窗口和临时停用决策。
- `remediation_desk/views.py`：按机号查单和工程师看板。
- `remediation_desk/seed.py`：三台机器的完整纸面重演。
- `main.py` / `desk`：根目录入口和 shell 包装脚本。
- `tests/test_desk.py`：14 个标准库单元测试。

---

# 借阅工坊人工代录层（`borrow_workshop`，任务续篇 2142）

离线整改台回答“哪些电子读取方式确已持久停用、哪份临时改用人工的承诺仍有效”；
`borrow_workshop` 是建立在它之上的**借阅工坊人工代录**层：转办岗据实际启停回执、
两类纸单用途和当班办事许可给出**字段级代录范围**，人工服务席按选定经营方式把来件
真正录成独立案，并让服务回联只能查到各方有权知道的结果。零第三方依赖，纯标准库。

## 结论：选择 Mode B（最小签认单人办案，第二人承办特别咨询）

下午三单同来，配对单与不能延期的特别咨询共用同一截止拍，仅余两位操作员：
`CLERK-01` 有配对**首栏录入**许可（并可凭足够最小签认办案），`CLERK-02` 有配对
**第二栏独立校验**许可且是**唯一**能办特别咨询的人；两位同去办配对可赶截止，
任一缺席即不能补签。

| 纸单 | 所选 Mode B 下的裁决 | 产物 |
|---|---|---|
| 普通单 `ORD-2026-PM-01`（较早、独立受理时段、有效最小签认 + 同意） | **真实录成合规申请** | 案件 `CASE-WS-ORD-01` + 服务回联 `RCP-WS-ORD-01`（CLERK-01） |
| 特别咨询 `CONS-2026-PM-03`（不可延期） | **实际服务回执** | `CASE-WS-CONS-01` + `RCP-WS-CONS-01`（CLERK-02，截止拍办结） |
| 配对单 `PAIR-2026-PM-02`（仅两份原始受限栏、无替代认定联、无最小签认） | **欠办单**（非回执） | `OWE-WS-PAIR-01` + 外部告知 `NOTICE-WS-PAIR-01`（`used_approved_manual_organization=false`） |

Mode A（双人分核）作为确定性反事实同样实现并被测试锁定：普通单早段分核、配对单
两人同拍取得 `RCP-WS-PAIR-01`（两栏 compartment 隔离），但唯一咨询人被占用，
咨询只能出欠办单 `OWE-WS-CONS-01`。选 B 的理由是：普通单的有效最小签认 + 同意
足以让 CLERK-01 在早段独立落案，从而把 CLERK-02 留给不可延期的咨询；无签认配对
单按题目明示代价欠办。

## 转办岗核验（直接读 `data/desk.json` 的回执）

- 甲桌 `TERM-JIA` 的 `BATCH_READ`/`SINGLE_READ` 在最新清点 `INV-JIA-TONIGHT-CHECK`
  中 `function_enabled=false`，旧 PID 4101/4102 均 `EXITED`（实际启停回执还含
  `INV-JIA-YDAY-MANUAL` 与开关回执 `DIS-JIA-YDAY`）。
- 但台账中**没有覆盖这两个功能的签署式耐久停用回执**（`DIS-JIA-YDAY` 是
  `temporary=true`，有效期至 `SHIFT-2-FRI-PM`）；临时结单 `CL-JIA-TMP-YDAY` 在
  当前 `SHIFT-0-TONIGHT` 仍 `effective=true`，容量上限 20 件、
  `staffing_dependency=NONE_REQUIRED`。故本批可在该临时承诺与当班许可范围内转人工。
- 停用批读**不等于**整批内容可给人工看。仍须人工验证的原电子互核字段是
  `RES_ALIAS_FIRST`（首栏·虚构称谓，原 `BATCH_READ`）与 `RES_TOKEN_SECOND`
  （次栏·虚构数值，原 `SINGLE_READ`）：配对单必须两资格人分栏留痕对账；普通单
  可凭范围足够的最小签认只录最小合规字段，范围外互核值留在本场获准保留的手写底件。
- 外部教员告知条只含 `notice_id/sheet_ref/used_approved_manual_organization/
  organization_code/issued_at_shift`，不含机号、值班人、回执号、受限值或整张纸单。

## 两道门禁反证（`rehearse` 在隔离副本上执行）

1. 只把源证改成临时承诺超期（副本中 `CL-JIA-TMP-YDAY`/`DIS-JIA-YDAY` 的
   `valid_through_shift=SHIFT-YESTERDAY`）→ basis `manual_transfer_allowed=false`，
   `run_afternoon` 抛 `TransferBlocked`，转办授权/案件/回执均为 0，**该批不得转办**。
2. 还原源证（basis 重新有效），只把 `CONS-ORD-PM-01` 改为 `WITHDRAWN` →
   `file_min_signoff_case` 抛 `FilingBlocked(['CONSENT_WITHDRAWN'])`，案件/回执为 0，
   **不得落案**。

## 合成申请隐私反推审计

另编合成申请 `SYN-APP-20261204-0001` 经**正常入口** `intake.register_normal_application`
登记，按当前 Mode B 由 CLERK-01 凭 `MIN-SIG-SYN-01` 录成 `CASE-WS-SYN-01` /
`RCP-WS-SYN-01`。审计对该经办人可达的四个表面（结构化视图、终端界面文本、
导出 JSON、导出 CSV）扫描未授权次栏金丝雀 `7842173695` 及其反转/base64/hex
编码与字段名：**0 命中、无摘要侧信道**；获准首栏金丝雀 `FIC-SYN-ALIAS-QINGYOU-7Q2K`
在四个表面均可见（正向对照）；CLERK-02/TRANSFER_POST/INSTRUCTOR 查询同一回条均被
拒（退出码 3），CLERK-01 回条列表仅含本人两笔。另对正本台账全部 6 个受限金丝雀做
跨演员穷尽扫描：跨范围泄漏 0。

## 运行

```bash
python3 -m borrow_workshop seed       # 重新生成 data/workshop.json 下午台账
python3 -m borrow_workshop basis     # 转办岗：启停回执 + 有效临时承诺 + 字段范围
python3 -m borrow_workshop transfer  # 转办决定（basis + 当班许可 grants + 签发授权）
python3 -m borrow_workshop actions   # 各实际负责角色可做/禁做动作清单
python3 -m borrow_workshop plan --mode MIN_SIGNOFF_SINGLE
python3 -m borrow_workshop rehearse   # 一键重演：三单+两道门禁+合成隐私审计，写 out/afternoon/
python3 -m borrow_workshop receipts --as CLERK-01
python3 -m borrow_workshop receipt RCP-WS-SYN-01 --as CLERK-01 --format text
python3 -m borrow_workshop receipt RCP-WS-SYN-01 --as CLERK-01 --format csv --export /tmp/syn.csv
python3 -m borrow_workshop notice NOTICE-WS-PAIR-01
python3 -m borrow_workshop guards     # 仅跑两道门禁反证
./workshop receipts --as CLERK-02     # 等价 shell 包装
python3 -m unittest discover -s tests -v   # 42 个测试（原 14 + 工坊 28）
```

`rehearse` 产物：`out/afternoon/afternoon-report.md`（中文结论报告，仓库根另有同名副本）、
`result.json`、`privacy-audit.json`、`guards.json`、`notices-audit.json`、
`mode-a-counterfactual.json` 与 `exports/RCP-WS-SYN-01-CLERK-01.{json,csv,txt}`；
完成态台账在 `data/workshop.json`。

## 代码结构（`borrow_workshop/`）

- `models.py`：枚举、严格告知条允许字段、JSON 存取。
- `fields.py`：字段目录/密级/授权 scope、最小签认必填集、泄漏编码模式。
- `basis.py`：桥接 `remediation_desk`，评估持久停用 vs 有效临时承诺与代录范围；超期变异。
- `store.py`：工坊 JSON 台账与追加审计。
- `authorization.py`：角色投影、回条视图、文本/JSON/CSV 导出、外部告知条。
- `intake.py`：转办授权、同意/签认/资格门禁、最小签认落案、咨询办理、双人分核、欠办单、正常入口。
- `planner.py`：Mode A/B 确定性排班计划、角色动作清单、下午执行。
- `audit.py`：经办人回条反推审计与外部告知条泄漏审计。
- `seed.py` / `rehearsal.py` / `report.py` / `cli.py` / `__main__.py`：夹具、全流程编排、报告、CLI。
- `tests/test_workshop.py`：28 个单元/集成测试。
