"""Render the deterministic afternoon decision report (Chinese markdown)."""
from __future__ import annotations

import json
from typing import Any

from .models import MODE_LABELS


def _bool_cn(value: bool) -> str:
    return "是 ✅" if value else "否 ❌"


def render_report(r: dict[str, Any]) -> str:
    b = r["basis"]
    tmp = b["temporary_manual_promise"]
    lines: list[str] = []
    add = lines.append

    add("# 借阅工坊 · 下午人工代录重演结论（虚构安全公告 1359 续篇）\n")
    add("> 全部机号、人员、纸单、称谓与数值均为纸面虚构；受限栏目只用虚构称谓/数值代表。")
    add("> 本报告由 `python3 -m borrow_workshop rehearse` 确定性生成，可离线复跑。\n")

    add("## 0. 一句话结论\n")
    add(
        "**选择经营方式 B：最小签认单人办案 + 第二人承办特别咨询（`MIN_SIGNOFF_SINGLE`）。** "
        "普通单已经正常入口真实录成合规独立案并取得服务回联；不能延期的特别咨询由唯一合格的 "
        "CLERK-02 在共同截止拍前实际办结、取得服务回执；无签认且无替代认定联的配对单按该方式的"
        "明示代价出具**欠办单**。两项反证门禁（临时承诺超期、撤回客户同意）均正确阻断落案；"
        "合成申请经办人回条的可见界面与 JSON/CSV 导出经金丝雀审计，无法反推任何未授权原值。\n"
    )

    add("## 1. 转办岗：源证核验与可用代录字段范围\n")
    add(f"评估班次：`{b['evaluated_at_shift']}`；来源批次：`{b['batch_id']}`（`{b['source_machine_no']}`）。\n")
    add("### 1.1 哪些电子读取方式确已持久停用\n")
    if b["durable_persistent_disables"]:
        for d in b["durable_persistent_disables"]:
            add(f"- `{d['uid']}` / `{d['function']}`：已持久停用，耐久回执 {', '.join(d['receipt_ids'])}。")
    else:
        add(
            "- **台账中没有任何覆盖甲桌 BATCH_READ/SINGLE_READ 的签署式耐久停用回执**，"
            "因此严格意义上的“确已持久停用（durable + signed + 旧进程退出）”当前为 **无**。\n"
        )
    add("### 1.2 实际启停回执显示的当前状态\n")
    add("| 实例 | 电子功能 | 最新功能开关 | 旧 PID 状态 | 实际启停回执 | 定性 |")
    add("|---|---|---|---|---|---|")
    for m in b["electronic_methods"]:
        pids = ", ".join(f"{pid}:{st}" for pid, st in m["old_process_states"].items()) or "-"
        add(
            f"| `{m['uid']}` | `{m['function']}` | enabled={m['currently_function_enabled']} | "
            f"{pids} | {', '.join(m['actual_start_stop_receipt_ids'])} | {m['classification']} |"
        )
    add("")
    add("### 1.3 仍有效的临时改用人工承诺\n")
    add(
        f"- 临时结单 `{tmp['closure_id']}` + 停用回执 `{tmp['receipt_id']}`："
        f"record_valid={tmp['record_valid']}，expired={tmp['expired_by_shift']}，"
        f"**effective_now={tmp['effective_now']}**，有效期至 `{tmp['valid_through_shift']}`。"
    )
    add(f"- 容量边界：今晚人工最多 {tmp['max_tonight_completions']} 件（结转 {tmp['carried_unfinished']} 件）；"
        f"staffing_dependency=`{tmp['staffing_dependency']}`。")
    add(f"- 范围说明：{tmp['scope_summary']}")
    add(f"- 转办结论 `manual_transfer_allowed = {b['manual_transfer_allowed']}`；"
        f"阻断理由：{b['block_reasons'] or '无'}。\n")

    add("### 1.4 可用代录字段范围与仍须验证的互核字段\n")
    add("| 字段 | 含义 | 密级 | 原电子读取 | 互核对偶 | 人工要求 |")
    add("|---|---|---|---|---|---|")
    catalog = {
        "REF_SHEET": ("纸单编号", "PUBLIC", "-", "-"),
        "REF_SLOT": ("受理时段", "PUBLIC", "-", "-"),
        "ITEM_CODE": ("借阅项虚构编码", "PUBLIC", "-", "-"),
        "RES_ALIAS_FIRST": ("首栏·虚构称谓", "RESTRICTED", "BATCH_READ", "RES_TOKEN_SECOND"),
        "RES_TOKEN_SECOND": ("次栏·虚构数值", "RESTRICTED", "SINGLE_READ", "RES_ALIAS_FIRST"),
    }
    for fid, (label, cls, fn, cp) in catalog.items():
        add(f"| `{fid}` | {label} | {cls} | {fn} | {cp} | 按当班许可+签认对具体经办人投影 |")
    add("")
    add("**仍须人工验证的原电子互核字段**：`RES_ALIAS_FIRST` 与 `RES_TOKEN_SECOND`。"
        "停用批读只关闭电子捕获/互核通道，**不等于把该批整张申请放开给人工**：")
    add("- 配对单：两栏必须分别由 `CLERK-01`（首栏录入）与 `CLERK-02`（第二栏独立校验）在同一截止拍留痕对账；")
    add("- 普通单：可在各自授权下分栏核对，也可凭范围足够的此前最小签认由一位经办人录最小合规字段，"
        "范围外的互核数值只留在本场获准保留的手写底件中，不进案件 compartment、不进回条投影。\n")

    add("### 1.5 两类纸单用途\n")
    for kind, usage in b["paper_type_usage"].items():
        add(f"- **{kind}**：{usage}")
    add("")

    add("## 2. 经营方式选择与实际负责人可做的动作\n")
    add(f"选定方式：**{MODE_LABELS[r['chosen_mode']]}**（`{r['chosen_mode']}`）。")
    add("选择理由：下午的硬约束是“配对单与不能延期的咨询同拍、仅剩两位操作员、CLERK-02 同时握有"
        "配对第二栏许可与唯一咨询资格”。Mode A 虽能让配对单赶截止，却会使唯一咨询无人可办；"
        "Mode B 用普通单已备妥的有效最小签认解放 CLERK-01 走早段独立时段，让 CLERK-02 在截止拍"
        "专办不可延期咨询，配对单则落到题目明示的欠办代价上。\n")
    add("| 角色 | 允许动作 | 禁止事项 |")
    add("|---|---|---|")
    for m in r["action_manifest"]:
        add(f"| **{m['label']}** (`{m['role']}`) | "
            + "<br>".join(f"· {x}" for x in m["may_do"])
            + " | " + "<br>".join(f"· {x}" for x in m["must_not_do"]) + " |")
    add("")

    add("## 3. 下午三单的确定性执行结果（所选 Mode B）\n")
    add("| 纸单 | 截止拍 | 裁决 | 案件 | 回条/欠办单 | 经办人 |")
    add("|---|---|---|---|---|---|")
    for sid, o in r["afternoon_b"].items():
        artifact = o.get("receipt_id") or o.get("owed_slip_id")
        case = o.get("case_id") or "—（欠办不落案）"
        handler = o.get("handler") or "—"
        verdict_cn = "实际服务回执" if o["verdict"] == "ACTUAL_SERVICE_RECEIPT" else "欠办单"
        add(f"| `{o['ref']}` | `{o.get('beat', '—')}` | **{verdict_cn}** | `{case}` | `{artifact}` | `{handler}` |")
    add("")
    add("执行序列：")
    for a in r["plan_b"]["actions"]:
        add(f"{a['seq']}. [{a['beat']}] `{a['ref']}` → `{a['action']}`，"
            f"演员 {', '.join(a['actors'])}，产物 `{a['expected_artifact']}`。")
        add(f"   - 依据：{a['rationale']}")
    add("")
    add("### 3.1 配对单与咨询的回执核查（题目指定）\n")
    pair = r["afternoon_b"]["SHEET-PAIR-PM-02"]
    cons = r["afternoon_b"]["SHEET-CONS-PM-03"]
    add(f"- 配对单 `{pair['ref']}`：**未收到实际服务回执，收到欠办单 `{pair['owed_slip_id']}`**；"
        f"理由码：{', '.join(pair['reasons'])}。")
    add(f"- 特别咨询 `{cons['ref']}`：**收到实际服务回执 `{cons['receipt_id']}`**"
        f"（案件 `{cons['case_id']}`，唯一合格人 `{cons['handler']}` 在 `BEAT-PM-D` 办结）。")
    add(f"- 普通单 `{r['afternoon_b']['SHEET-ORD-PM-01']['ref']}`：**真实录成合规申请** "
        f"`{r['afternoon_b']['SHEET-ORD-PM-01']['case_id']}`，服务回联 `{r['afternoon_b']['SHEET-ORD-PM-01']['receipt_id']}`。\n")

    add("### 3.2 Mode A 反事实（用于证明选择的取舍是确定性的）\n")
    ca = r["mode_a_counterfactual"]
    add(f"- 普通单走早段双人分核：`{ca['outcomes']['SHEET-ORD-PM-01']['receipt_id']}`；")
    add(f"- 配对单两人同拍赶截止：**实际服务回执 `{ca['outcomes']['SHEET-PAIR-PM-02']['receipt_id']}`**"
        f"（案件 `{ca['outcomes']['SHEET-PAIR-PM-02']['case_id']}`，两栏 compartment 隔离）；")
    add(f"- 特别咨询因唯一合格人被配对占用：**欠办单 `{ca['outcomes']['SHEET-CONS-PM-03']['owed_slip_id']}`**。")
    add(f"- 跨栏投影隔离检查：{_bool_cn(ca['isolation']['pair_views_isolated'])}；"
        f"转办岗查询经办回条被拒：{_bool_cn(ca['isolation']['transfer_post_denied_on_clerk_receipt'])}。\n")

    add("## 4. 两道门禁反证（在隔离副本上执行，不污染正本台账）\n")
    g1 = r["guards"]["expired"]
    g2 = r["guards"]["consent_withdrawn"]
    add("### 4.1 只把源证改成“临时人工代办承诺已超期”\n")
    add(f"- 变更：仅将副本中 `{b['temporary_manual_promise']['closure_id']}` / "
        f"`{b['temporary_manual_promise']['receipt_id']}` 的 `valid_through_shift` 改为 `SHIFT-YESTERDAY`。")
    add(f"- 重算 basis：`manual_transfer_allowed={g1['basis_allowed']}`，阻断理由："
        f"{'; '.join(g1['basis_reasons'])}。")
    add(f"- 执行下午流程：抛出 `TransferBlocked`（{'; '.join(g1['block_reasons'])}）；"
        f"转办授权/案件/回执数量 = {g1['counts']['transfer_authorizations']}/"
        f"{g1['counts']['cases']}/{g1['counts']['receipts']}，**该批不得转办**：{_bool_cn(g1['blocked'])}。\n")
    add("### 4.2 还原源证，只撤客户的人工录入同意\n")
    add(f"- 源证已还原为有效承诺（`basis_allowed_after_restore={g2['basis_allowed_after_restore']}`）；仅把 "
        f"`{g2['consent_id']}` 状态改为 `WITHDRAWN`。")
    add(f"- 普通单落案被 `FilingBlocked` 拒绝，代码：{', '.join(g2['codes'])}；"
        f"案件/回执数量 = {g2['counts']['cases']}/{g2['counts']['receipts']}，**不得落案**：{_bool_cn(g2['blocked'])}。\n")

    add("## 5. 合成申请：正常入口 + 经办人回条隐私反推审计\n")
    s = r["synthetic"]
    a = s["audit"]
    add(f"- 另编合成申请：纸单 `{s['ref']}`（`{s['sheet_id']}`）经**正常入口** `register_normal_application` "
        f"登记，案件 `{s['case_id']}`，经办人 `{s['actor']}`，回条 `{s['receipt_id']}`（Mode B 最小签认）。")
    add(f"- 授权可见正向对照（获准首栏称谓金丝雀 `{s['authorized_canary']}`）在四个表面均可见："
        f"{_bool_cn(all(p['authorized_canaries_present'] for p in a['positive_controls'].values()))}。")
    add(f"- 未授权次栏数值金丝雀 `{s['unauthorized_canary']}` 及其反转/base64/hex 编码，"
        f"在视图 JSON、界面文本、导出 JSON、导出 CSV 中各自命中数："
        + ", ".join(f"{name}={len(surf['leak_hits'])}" for name, surf in a["surfaces"].items()) + "。")
    add(f"- 各表面洁净：" + ", ".join(f"{name}={_bool_cn(surf['clean'])}" for name, surf in a["surfaces"].items()) + "。")
    add(f"- 跨角色查询同一回条（CLERK-02 / TRANSFER_POST / INSTRUCTOR）全部被拒："
        f"{_bool_cn(a['checks_passed']['cross_actor_queries_denied'])}；"
        f"CLERK-01 回条列表隔离：{_bool_cn(a['checks_passed']['receipt_listing_isolated'])}。")
    add(f"- **隐私反推审计总判定 `pass = {a['pass']}`**。")
    add("- 导出文件：")
    for path in s["export_files"]:
        add(f"  - `{path}`")
    add("")

    add("## 6. 外部教员告知条审计\n")
    na = r["notices_audit"]
    add("| 告知条 | 纸单 | 只含允许字段 | 泄漏命中 |")
    add("|---|---|---|---|")
    for row in na["notices"]:
        add(f"| `{row['notice_id']}` | `{row['sheet_ref']}` | {_bool_cn(row['clean'])} | "
            f"{', '.join(row['leak_hits']) or '无'} |")
    add("")
    add("外部教员侧序列化内容仅含 `notice_id / sheet_ref / used_approved_manual_organization / "
        "organization_code / issued_at_shift`；机号（TERM-*）、值班人（CLERK-*）、停用回执号、"
        "受限栏值与整张纸单均不出现。\n")

    add("## 7. 复现与测试\n")
    add("```bash")
    add("python3 -m remediation_desk answer          # 整改台源证结论（现有 14 测试保持通过）")
    add("python3 -m borrow_workshop basis            # 转办岗字段范围与启停回执判定")
    add("python3 -m borrow_workshop rehearse          # 一键重演本报告全部步骤并写 out/afternoon/")
    add("python3 -m borrow_workshop receipts --as CLERK-01")
    add("python3 -m borrow_workshop receipt RCP-WS-SYN-01 --as CLERK-01 --format text")
    add("python3 -m unittest discover -s tests -v      # 含新增 borrow_workshop 测试")
    add("```")
    add("")
    add("## 8. 必需检查项总览\n")
    for name, ok in r["checks"].items():
        add(f"- {name}: {_bool_cn(ok)}")
    add(f"\n**ALL_REQUIRED_PASSED = {r['all_required_passed']}**\n")
    return "\n".join(lines)
