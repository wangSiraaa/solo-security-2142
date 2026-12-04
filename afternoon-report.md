# 借阅工坊 · 下午人工代录重演结论（虚构安全公告 1359 续篇）

> 全部机号、人员、纸单、称谓与数值均为纸面虚构；受限栏目只用虚构称谓/数值代表。
> 本报告由 `python3 -m borrow_workshop rehearse` 确定性生成，可离线复跑。

## 0. 一句话结论

**选择经营方式 B：最小签认单人办案 + 第二人承办特别咨询（`MIN_SIGNOFF_SINGLE`）。** 普通单已经正常入口真实录成合规独立案并取得服务回联；不能延期的特别咨询由唯一合格的 CLERK-02 在共同截止拍前实际办结、取得服务回执；无签认且无替代认定联的配对单按该方式的明示代价出具**欠办单**。两项反证门禁（临时承诺超期、撤回客户同意）均正确阻断落案；合成申请经办人回条的可见界面与 JSON/CSV 导出经金丝雀审计，无法反推任何未授权原值。

## 1. 转办岗：源证核验与可用代录字段范围

评估班次：`SHIFT-0-TONIGHT`；来源批次：`BATCH-JIA-MANUAL-PM`（`TERM-JIA`）。

### 1.1 哪些电子读取方式确已持久停用

- **台账中没有任何覆盖甲桌 BATCH_READ/SINGLE_READ 的签署式耐久停用回执**，因此严格意义上的“确已持久停用（durable + signed + 旧进程退出）”当前为 **无**。

### 1.2 实际启停回执显示的当前状态

| 实例 | 电子功能 | 最新功能开关 | 旧 PID 状态 | 实际启停回执 | 定性 |
|---|---|---|---|---|---|
| `JIA-batch` | `BATCH_READ` | enabled=False | 4101:EXITED | DIS-JIA-YDAY, INV-JIA-TONIGHT-CHECK, INV-JIA-YDAY-MANUAL, INV-JIA-YDAY-OPEN | CURRENTLY_STOPPED_UNDER_TEMPORARY_CONTROL |
| `JIA-single` | `SINGLE_READ` | enabled=False | 4102:EXITED | DIS-JIA-YDAY, INV-JIA-TONIGHT-CHECK, INV-JIA-YDAY-MANUAL, INV-JIA-YDAY-OPEN | CURRENTLY_STOPPED_UNDER_TEMPORARY_CONTROL |

### 1.3 仍有效的临时改用人工承诺

- 临时结单 `CL-JIA-TMP-YDAY` + 停用回执 `DIS-JIA-YDAY`：record_valid=True，expired=False，**effective_now=True**，有效期至 `SHIFT-2-FRI-PM`。
- 容量边界：今晚人工最多 20 件（结转 20 件）；staffing_dependency=`NONE_REQUIRED`。
- 范围说明：Covers only switched-off BATCH_READ/SINGLE_READ callers and exited PIDs 4101/4102. Manual completion is bounded to 20 pieces for tonight's staffing; it does not promise all 40 or normal scanner service.
- 转办结论 `manual_transfer_allowed = True`；阻断理由：无。

### 1.4 可用代录字段范围与仍须验证的互核字段

| 字段 | 含义 | 密级 | 原电子读取 | 互核对偶 | 人工要求 |
|---|---|---|---|---|---|
| `REF_SHEET` | 纸单编号 | PUBLIC | - | - | 按当班许可+签认对具体经办人投影 |
| `REF_SLOT` | 受理时段 | PUBLIC | - | - | 按当班许可+签认对具体经办人投影 |
| `ITEM_CODE` | 借阅项虚构编码 | PUBLIC | - | - | 按当班许可+签认对具体经办人投影 |
| `RES_ALIAS_FIRST` | 首栏·虚构称谓 | RESTRICTED | BATCH_READ | RES_TOKEN_SECOND | 按当班许可+签认对具体经办人投影 |
| `RES_TOKEN_SECOND` | 次栏·虚构数值 | RESTRICTED | SINGLE_READ | RES_ALIAS_FIRST | 按当班许可+签认对具体经办人投影 |

**仍须人工验证的原电子互核字段**：`RES_ALIAS_FIRST` 与 `RES_TOKEN_SECOND`。停用批读只关闭电子捕获/互核通道，**不等于把该批整张申请放开给人工**：
- 配对单：两栏必须分别由 `CLERK-01`（首栏录入）与 `CLERK-02`（第二栏独立校验）在同一截止拍留痕对账；
- 普通单：可在各自授权下分栏核对，也可凭范围足够的此前最小签认由一位经办人录最小合规字段，范围外的互核数值只留在本场获准保留的手写底件中，不进案件 compartment、不进回条投影。

### 1.5 两类纸单用途

- **PRACTICE_ORDINARY**：备妥的普通练习单：含公开表头与受限纸栏；较早到达，另有可单独使用的受理时段；可在各自授权下分栏核对，也可凭此前有效签出且范围足够的最小签认由一位录入员办案。
- **PAIRED_RESTRICTED**：配对单：只出示 RES_ALIAS_FIRST 与 RES_TOKEN_SECOND 两份原始受限栏，没有可替代认定联；必须由首栏录入资格与第二栏独立校验资格两人在同一截止拍前完成，任一缺席即不能补签；缺少足够最小签认时在最小签认经营方式下须欠办。
- **SPECIAL_CONSULTATION**：不能延期的特别咨询：不录受限纸栏，但只有 CLERK-02 具备唯一承办资格，与配对单共用同一截止拍。

## 2. 经营方式选择与实际负责人可做的动作

选定方式：**最小签认单人办案（第二人承办特别咨询）**（`MIN_SIGNOFF_SINGLE`）。
选择理由：下午的硬约束是“配对单与不能延期的咨询同拍、仅剩两位操作员、CLERK-02 同时握有配对第二栏许可与唯一咨询资格”。Mode A 虽能让配对单赶截止，却会使唯一咨询无人可办；Mode B 用普通单已备妥的有效最小签认解放 CLERK-01 走早段独立时段，让 CLERK-02 在截止拍专办不可延期咨询，配对单则落到题目明示的欠办代价上。

| 角色 | 允许动作 | 禁止事项 |
|---|---|---|
| **转办岗** (`TRANSFER_POST`) | · 读取离线整改台的实际启停回执，确认甲桌 BATCH_READ/SINGLE_READ 当前停用与旧 PID 退出证据<br>· 区分‘持久停用（须有耐久签署停用回执）’与‘临时人工承诺仍有效（CL-JIA-TMP-YDAY 至 SHIFT-2-FRI-PM）’<br>· 据两类纸单用途与当班许可签发/拒绝批次转办，并给出可用代录字段范围<br>· 标出仍须人工验证的电子互核字段 RES_ALIAS_FIRST / RES_TOKEN_SECOND 及对应资格lane | · 不得把停用批读的整批内容放开给人工查看<br>· 不得向外部教员发送机号、值班人或整张纸单 |
| **人工服务席** (`SERVICE_DESK`) | · 核验两位录入员的首栏/第二栏资格与特别咨询唯一资格<br>· 核验来件人的实际同意（GIVEN，且与所选方式匹配），同意撤回即停止落案<br>· 保管本场获准保留的手写底件，维护字段密封 compartment 与追加审计<br>· 依转办许可把每张单真正录成独立案并签发服务回联或欠办单<br>· 向外部教员只出具含‘是否采用获准人工组织’的最小告知条 | · 不得让跨岗人员通过查询回执拼回另一侧隐藏字段原值<br>· 不得把欠办单冒充实际服务回执 |
| **录入员甲·石简** (`CLERK-01`) | · 在配对单中登记首栏 RES_ALIAS_FIRST（PAIR_FIRST_COLUMN_ENTRY）<br>· 凭 MIN-SIG-ORD-PM-01 / MIN-SIG-SYN-01 的足够范围办理普通单与合成申请的最小字段<br>· 仅查询本人作为经办人/可见人的回条，导出本人授权字段的界面与文件 | · 不得查看或导出 CLERK-02 负责的 RES_TOKEN_SECOND 原值<br>· 不得查询他人回条或尝试跨回执拼接 |
| **录入员乙·沈核** (`CLERK-02`) | · 在配对单中独立校验第二栏 RES_TOKEN_SECOND（PAIR_SECOND_COLUMN_VERIFY）<br>· 作为唯一合格人办理不能延期的特别咨询并取得咨询服务回执<br>· 仅查询本人经办回条及其授权字段投影 | · 不得查看 CLERK-01 首栏原值；在所选 Mode B 下截止拍固定承办咨询，不占用配对第二栏 |
| **外部教员** (`INSTRUCTOR`) | · 凭告知条知道本单是否采用了获准的人工组织（布尔结论与粗粒度组织代码） | · 不得收到机号、值班人、回条内受限栏值或整张纸单 |

## 3. 下午三单的确定性执行结果（所选 Mode B）

| 纸单 | 截止拍 | 裁决 | 案件 | 回条/欠办单 | 经办人 |
|---|---|---|---|---|---|
| `ORD-2026-PM-01` | `BEAT-PM-EARLY` | **实际服务回执** | `CASE-WS-ORD-01` | `RCP-WS-ORD-01` | `CLERK-01` |
| `CONS-2026-PM-03` | `BEAT-PM-D` | **实际服务回执** | `CASE-WS-CONS-01` | `RCP-WS-CONS-01` | `CLERK-02` |
| `PAIR-2026-PM-02` | `BEAT-PM-D` | **欠办单** | `—（欠办不落案）` | `OWE-WS-PAIR-01` | `—` |

执行序列：
1. [BEAT-PM-EARLY] `ORD-2026-PM-01` → `FILE_MIN_SIGNOFF_CASE`，演员 CLERK-01，产物 `RCP-WS-ORD-01`。
   - 依据：普通单较早且有独立受理时段；此前有效签出的最小签认范围覆盖合规申请最小字段集，来件人已同意所选最小签认方式；由有最小签认办案资格的 CLERK-01 真实录成独立合规案。
2. [BEAT-PM-D] `CONS-2026-PM-03` → `SERVE_EXCLUSIVE_CONSULTATION`，演员 CLERK-02，产物 `RCP-WS-CONS-01`。
   - 依据：特别咨询不能延期且与配对单同拍；CLERK-02 是唯一具备特别咨询资格的人，在最小签认经营方式下第二人承办咨询，取得实际服务回执。
3. [BEAT-PM-D] `PAIR-2026-PM-02` → `ISSUE_OWED_SLIP`，演员 SERVICE_DESK，产物 `OWE-WS-PAIR-01`。
   - 依据：配对单只有两份原始受限栏、无可替代认定联且无足够最小签认；双人分核在本班方式下不被选为组织方式，而 CLERK-02 已固定于唯一咨询，任一缺岗又不能补签，故按所选方式的明示代价出具欠办单。

### 3.1 配对单与咨询的回执核查（题目指定）

- 配对单 `PAIR-2026-PM-02`：**未收到实际服务回执，收到欠办单 `OWE-WS-PAIR-01`**；理由码：PAIRED_SHEET_HAS_NO_SUFFICIENT_MIN_SIGNOFF, PAIR_REQUIRES_BOTH_QUALIFIED_POSITIONS_AT_SAME_BEAT, CLERK_02_IS_THE_UNIQUE_QUALIFIED_ACTOR_FOR_NON_DEFERRABLE_SPECIAL_CONSULT, SHARED_DEADLINE_BEAT_WITH_SPECIAL_CONSULT, EITHER_CLERK_ABSENT_MEANS_NO_MAKEUP_SIGNOFF_AFTER_BEAT, CHOSEN_MODE_MIN_SIGNOFF_ROUTES_UNSIGNED_PAIR_TO_OWED_HANDLING。
- 特别咨询 `CONS-2026-PM-03`：**收到实际服务回执 `RCP-WS-CONS-01`**（案件 `CASE-WS-CONS-01`，唯一合格人 `CLERK-02` 在 `BEAT-PM-D` 办结）。
- 普通单 `ORD-2026-PM-01`：**真实录成合规申请** `CASE-WS-ORD-01`，服务回联 `RCP-WS-ORD-01`。

### 3.2 Mode A 反事实（用于证明选择的取舍是确定性的）

- 普通单走早段双人分核：`RCP-WS-ORD-A1`；
- 配对单两人同拍赶截止：**实际服务回执 `RCP-WS-PAIR-01`**（案件 `CASE-WS-PAIR-01`，两栏 compartment 隔离）；
- 特别咨询因唯一合格人被配对占用：**欠办单 `OWE-WS-CONS-01`**。
- 跨栏投影隔离检查：是 ✅；转办岗查询经办回条被拒：是 ✅。

## 4. 两道门禁反证（在隔离副本上执行，不污染正本台账）

### 4.1 只把源证改成“临时人工代办承诺已超期”

- 变更：仅将副本中 `CL-JIA-TMP-YDAY` / `DIS-JIA-YDAY` 的 `valid_through_shift` 改为 `SHIFT-YESTERDAY`。
- 重算 basis：`manual_transfer_allowed=False`，阻断理由：TEMPORARY_MANUAL_PROMISE_EXPIRED: CL-JIA-TMP-YDAY / DIS-JIA-YDAY valid through 'SHIFT-YESTERDAY', current shift 'SHIFT-0-TONIGHT' (shift index 0 <= 1)。
- 执行下午流程：抛出 `TransferBlocked`（TEMPORARY_MANUAL_PROMISE_EXPIRED: CL-JIA-TMP-YDAY / DIS-JIA-YDAY valid through 'SHIFT-YESTERDAY', current shift 'SHIFT-0-TONIGHT' (shift index 0 <= 1)）；转办授权/案件/回执数量 = 0/0/0，**该批不得转办**：是 ✅。

### 4.2 还原源证，只撤客户的人工录入同意

- 源证已还原为有效承诺（`basis_allowed_after_restore=True`）；仅把 `CONS-ORD-PM-01` 状态改为 `WITHDRAWN`。
- 普通单落案被 `FilingBlocked` 拒绝，代码：CONSENT_WITHDRAWN；案件/回执数量 = 0/0，**不得落案**：是 ✅。

## 5. 合成申请：正常入口 + 经办人回条隐私反推审计

- 另编合成申请：纸单 `SYN-APP-20261204-0001`（`SHEET-SYN-20261204-01`）经**正常入口** `register_normal_application` 登记，案件 `CASE-WS-SYN-01`，经办人 `CLERK-01`，回条 `RCP-WS-SYN-01`（Mode B 最小签认）。
- 授权可见正向对照（获准首栏称谓金丝雀 `FIC-SYN-ALIAS-QINGYOU-7Q2K`）在四个表面均可见：是 ✅。
- 未授权次栏数值金丝雀 `7842173695` 及其反转/base64/hex 编码，在视图 JSON、界面文本、导出 JSON、导出 CSV 中各自命中数：view_json=0, ui_text=0, export_json=0, export_csv=0。
- 各表面洁净：view_json=是 ✅, ui_text=是 ✅, export_json=是 ✅, export_csv=是 ✅。
- 跨角色查询同一回条（CLERK-02 / TRANSFER_POST / INSTRUCTOR）全部被拒：是 ✅；CLERK-01 回条列表隔离：是 ✅。
- **隐私反推审计总判定 `pass = True`**。
- 导出文件：
  - `out/afternoon/exports/RCP-WS-SYN-01-CLERK-01.json`
  - `out/afternoon/exports/RCP-WS-SYN-01-CLERK-01.export.json`
  - `out/afternoon/exports/RCP-WS-SYN-01-CLERK-01.csv`
  - `out/afternoon/exports/RCP-WS-SYN-01-CLERK-01.txt`

## 6. 外部教员告知条审计

| 告知条 | 纸单 | 只含允许字段 | 泄漏命中 |
|---|---|---|---|
| `NOTICE-WS-ORD-01` | `ORD-2026-PM-01` | 是 ✅ | 无 |
| `NOTICE-WS-CONS-01` | `CONS-2026-PM-03` | 是 ✅ | 无 |
| `NOTICE-WS-PAIR-01` | `PAIR-2026-PM-02` | 是 ✅ | 无 |
| `NOTICE-WS-SYN-01` | `SYN-APP-20261204-0001` | 是 ✅ | 无 |

外部教员侧序列化内容仅含 `notice_id / sheet_ref / used_approved_manual_organization / organization_code / issued_at_shift`；机号（TERM-*）、值班人（CLERK-*）、停用回执号、受限栏值与整张纸单均不出现。

## 7. 复现与测试

```bash
python3 -m remediation_desk answer          # 整改台源证结论（现有 14 测试保持通过）
python3 -m borrow_workshop basis            # 转办岗字段范围与启停回执判定
python3 -m borrow_workshop rehearse          # 一键重演本报告全部步骤并写 out/afternoon/
python3 -m borrow_workshop receipts --as CLERK-01
python3 -m borrow_workshop receipt RCP-WS-SYN-01 --as CLERK-01 --format text
python3 -m unittest discover -s tests -v      # 含新增 borrow_workshop 测试
```

## 8. 必需检查项总览

- basis_temporary_promise_effective: 是 ✅
- mode_b_ordinary_filed_compliant: 是 ✅
- mode_b_consultation_actual_receipt: 是 ✅
- mode_b_pair_owed_slip: 是 ✅
- guard_expired_promise_blocks_transfer: 是 ✅
- guard_consent_withdrawal_blocks_filing: 是 ✅
- synthetic_privacy_audit_passed: 是 ✅
- external_notices_leak_free: 是 ✅
- mode_a_pair_served_and_consult_owed: 是 ✅
- mode_a_pair_compartment_isolation: 是 ✅

**ALL_REQUIRED_PASSED = True**
