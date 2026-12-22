#!/usr/bin/env python3
"""不需網路、不需 API key 的自測：驗證 diff 解析、finding 正規化、Markdown 產生。

用法：python3 tools/selftest.py
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent


def indented_block(text: str, header: str) -> str:
    """回傳 strip 後等於 header 的那一行，連同底下縮排更深的行（到下一個同層的行為止）；找不到回空字串。

    用縮排界定區塊、不用 regex：`key:(?:\\n\\s+.*)*?\\n\\s+default:` 這種寫法有巢狀量詞，
    CodeQL 報 py/redos（2026-09-28）。
    """
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.strip() != header:
            continue
        indent = len(line) - len(line.lstrip())
        block = [line]
        for nxt in lines[i + 1 :]:
            if nxt.strip() and len(nxt) - len(nxt.lstrip()) <= indent:
                break
            block.append(nxt)
        return "\n".join(block)
    return ""


def workflow_step(workflow_text: str, name: str) -> str:
    """回傳 `- name: <name>` 那個 step 的整段文字，找不到回空字串。"""
    return indented_block(workflow_text, f"- name: {name}")


def step_env_keys(step_text: str) -> set[str]:
    """step 的 `env:` 底下有哪些 key。"""
    keys: set[str] = set()
    env_indent: int | None = None
    for line in step_text.splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if line.strip() == "env:":
            env_indent = indent
            continue
        if env_indent is not None:
            if indent <= env_indent:
                env_indent = None
                continue
            m = re.match(r"\s+([A-Z_][A-Z0-9_]*):", line)
            if m:
                keys.add(m.group(1))
    return keys


def run_cli(module, argv: list[str], env: dict[str, str]) -> tuple[int, str, str]:
    """在同一個 process 裡跑 module.main()：換掉 sys.argv 與環境變數、收 stdout／stderr，跑完還原。"""
    saved_argv = sys.argv
    saved_env = {key: os.environ.get(key) for key in env}
    out, err = io.StringIO(), io.StringIO()
    try:
        sys.argv = [module.__name__, *argv]
        os.environ.update(env)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = module.main()
            except SystemExit as exc:
                rc = exc.code if isinstance(exc.code, int) else 1
    finally:
        sys.argv = saved_argv
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    return rc, out.getvalue(), err.getvalue()


def input_default(workflow_text: str, name: str) -> str | None:
    """在 reusable workflow 裡找某個 input 的 default，只看那個 input 自己的區塊。

    用 regex 一路往下吃「key: value」行的寫法，遇到該 input 沒寫 default 時會越界抓到
    下一個 input 的 default（2026-09-24 實測：抓到 max-inline 的 8）。這裡以縮排界定區塊，
    區塊內的註解行照樣略過。只用標準函式庫，不引入 YAML 解析器。
    """
    lines = workflow_text.splitlines()
    for i, line in enumerate(lines):
        if line.strip() != f"{name}:":
            continue
        indent = len(line) - len(line.lstrip())
        for nxt in lines[i + 1 :]:
            if nxt.strip() and len(nxt) - len(nxt.lstrip()) <= indent:
                return None
            m = re.match(r"[ \t]+default:[ \t]*([0-9.]+)[ \t]*$", nxt)
            if m:
                return m.group(1)
        return None
    return None


def workflow_uses(workflow_text: str) -> list[tuple[int, str, str]]:
    """列出外部 action 的 `uses:`：(行號, 引用, 同一行 `#` 後面的註解)。

    跳過註解行、`./` 本地引用、`/.github/workflows/` 的 reusable workflow 引用——
    「強制釘 SHA」只管 action，reusable workflow 仍然可以用 tag 引用（USAGE「第 2 步」）。
    """
    found = []
    for no, line in enumerate(workflow_text.splitlines(), 1):
        m = re.match(r"\s*(?:-\s+)?uses:\s*(\S+)\s*(?:#\s*(.*?))?\s*$", line)
        if not m:
            continue
        ref = m.group(1)
        if ref.startswith("./") or "/.github/workflows/" in ref:
            continue
        found.append((no, ref, m.group(2) or ""))
    return found


INPUT_EXPR = re.compile(r"\$\{\{\s*(?:github\.event\.)?inputs\.")


def run_block_input_refs(workflow_text: str) -> list[int]:
    """回傳 `run:` 裡直接內插 input 的行號（含單行 `run:`）。

    `'${{ inputs.x }}'` 是先展開才交給 shell，值裡有單引號就會提前結束引號；input 要先進 `env:`。
    區塊以縮排界定：`run:` 這個 key 之後、縮排比它深的行都屬於它。shell 註解照樣算，
    因為 expression 早於 shell 解析，寫在註解裡一樣會展開。
    """
    lines = workflow_text.splitlines()
    hits: list[int] = []
    i = 0
    while i < len(lines):
        m = re.match(r"(\s*(?:-\s+)?)run:(.*)$", lines[i])
        i += 1
        if not m:
            continue
        key_col = len(m.group(1))
        rest = m.group(2).strip()
        if not rest.startswith(("|", ">")):
            if INPUT_EXPR.search(rest):
                hits.append(i)
            continue
        while i < len(lines):
            nxt = lines[i]
            if nxt.strip() and len(nxt) - len(nxt.lstrip()) <= key_col:
                break
            if INPUT_EXPR.search(nxt):
                hits.append(i + 1)
            i += 1
    return hits


# 最後一個 step 是 `- run: |` 接同一個 step 的 env:。2026-09-26 PR #39 的 AI review 建議把 key_col
# 改成只算前導空白（不含 `- `）：照改的話這個 env: 會被算進 run 區塊，而前面幾個 case 照樣全過。
RUN_PROBE = """\
jobs:
  a:
    steps:
      - name: env 在 run 前面
        env:
          OK_ENV: ${{ inputs.a }}
        run: |
          echo "$OK_ENV"
          echo '${{ inputs.b }}'
      - uses: actions/checkout@v7
        with:
          ref: ${{ inputs.c }}
      - run: echo ${{ github.event.inputs.d }}
      - name: env 在 run 後面
        run: |
          echo "$LATE"
        env:
          LATE: ${{ inputs.e }}
      - run: |
          echo '${{ inputs.f }}'
        env:
          DASH: ${{ inputs.g }}
"""


def load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


SAMPLE_DIFF = """diff --git a/src/handler.ts b/src/handler.ts
--- a/src/handler.ts
+++ b/src/handler.ts
@@ -10,6 +10,9 @@
   const user = req.user;
+  const id = req.query.id;
+  db.query("SELECT * FROM t WHERE id=" + id);
+  return user.name;
 }
diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -1,2 +1,2 @@
 # Title
+new line
"""


def main() -> int:
    reviewer = load(".github/scripts/deepseek_review.py", "deepseek_review")
    poster = load(".github/scripts/post_review.py", "post_review")
    failures: list[str] = []

    def check(label: str, condition: bool, detail: object = "") -> None:
        if condition:
            print(f"  PASS  {label}")
        else:
            failures.append(label)
            print(f"  FAIL  {label}  {detail}")

    print("[1] parse_valid_lines：行號必須精準對到新增側")
    valid = poster.parse_valid_lines(SAMPLE_DIFF)
    check("新增行被辨識", valid.get("src/handler.ts") == {10, 11, 12, 13, 14}, valid)
    check("第二個檔案被辨識", valid.get("README.md") == {1, 2}, valid)

    print("[2] normalize：過濾壞資料、排序、補 verdict")
    result = reviewer.normalize(
        {
            "summary": "s",
            "findings": [
                {"path": "a.ts", "line": 3, "severity": "nit", "confidence": 0.5},
                {"path": "src/handler.ts", "line": 12, "severity": "blocker", "confidence": 0.9, "title": "SQLi", "body": "x"},
                {"path": "", "line": 1, "severity": "major", "confidence": 0.9},
                {"path": "x.ts", "line": "NaN", "severity": "major"},
            ],
        }
    )
    check("verdict 自動升級為 request_changes", result["verdict"] == "request_changes", result["verdict"])
    check("依嚴重度排序且壞資料被丟棄", [f["severity"] for f in result["findings"]] == ["blocker", "nit"], result["findings"])

    print("[3] extract_json：容忍 code fence 與前後綴")
    check("code fence", reviewer.extract_json('```json\n{"a":1}\n```') == {"a": 1})
    check("雜訊前後綴", reviewer.extract_json('好的：\n{"a": 2}\n以上。') == {"a": 2})

    print("[4] truncate：超大 diff 要在檔案邊界截斷")
    big, truncated = reviewer.truncate(SAMPLE_DIFF * 20, 1200)
    check("有標記截斷", truncated and "已被截斷" in big)
    check("保留整數個檔案區塊", big.count("diff --git") >= 2, big.count("diff --git"))

    print("[5] render_markdown：產出可貼的 Markdown")
    md = reviewer.render_markdown(
        result,
        {"number": 7, "base_ref": "main", "head_sha": "abc123"},
        "deepseek-flash",
        {"prompt_tokens": 10, "completion_tokens": 5, "prompt_cache_hit_tokens": 8},
        True,
    )
    check("含標記註解", "<!-- deepseek-review -->" in md)
    check("含嚴重度與模型資訊", "Blocker" in md and "deepseek-flash" in md)

    print("[6] post_review 過濾：不在 diff 行號內的 finding 必須被跳過")
    candidates = [
        {"path": "src/handler.ts", "line": 12},
        {"path": "src/handler.ts", "line": 999},
    ]
    selected = [f for f in candidates if f["line"] in valid.get(f["path"], set())]
    check("只留下合法行號", len(selected) == 1 and selected[0]["line"] == 12, selected)

    print("[7] existing_inline_keys：gh 失敗要回 None，不能回空集合")
    # 為什麼這條值得一個測試：前一版用 `gh(check=False)` 配 `except RuntimeError`，
    # 而 check=False 失敗時只 log warning、不拋例外——那個 except 是死碼。
    # 結果 gh 一失敗就回空集合，呼叫端讀成「一則都沒貼過」，每次 push 重貼一輪。
    # 空集合與 None 必須是兩種語意：前者是「查到了，沒有」，後者是「查不到」。
    original_gh = poster.gh
    try:
        poster.gh = lambda args, check=True: (_ for _ in ()).throw(
            RuntimeError("gh api 失敗：HTTP 403")
        )
        check("gh 失敗回 None", poster.existing_inline_keys("o/r", "1") is None)

        poster.gh = lambda args, check=True: ""
        check(
            "gh 成功但無結果回空集合",
            poster.existing_inline_keys("o/r", "1") == set(),
        )

        poster.gh = lambda args, check=True: "src/a.ts:12\nsrc/b.ts:7\n"
        check(
            "gh 成功時正確解析 path:line",
            poster.existing_inline_keys("o/r", "1") == {("src/a.ts", 12), ("src/b.ts", 7)},
        )
    finally:
        poster.gh = original_gh

    print("[8] 貼摘要的 `gh pr review` 必須帶 --repo")
    # 為什麼值得一個測試：`gh pr` 子命令靠**當前目錄的 git remote** 推斷 repo。
    # 走 reusable workflow 時 kit 被 checkout 到 `.kit` 子目錄，工作目錄根沒有 git repo，
    # 少了 --repo 就會 `fatal: not a git repository`——而 check=False 把它吞掉，
    # 結果是摘要一則都沒貼、job 卻回報 success（2026-09-21 在 PR #5 實際踩到）。
    #
    # ⚠️ 這是**靜態檢查**不是行為測試：它只確認呼叫參數裡有 --repo，
    # 擋的是「有人重構時把它拿掉」這種回歸，擋不了 args.repo 傳錯值。
    src = (ROOT / ".github/scripts/post_review.py").read_text(encoding="utf-8")
    m = re.search(r'\[\s*"pr",\s*"review".*?\]', src, re.S)
    check("原始碼中找得到 gh pr review 的呼叫", m is not None)
    if m:
        check("該呼叫帶 --repo", '"--repo"' in m.group(0), m.group(0)[:120])

    print("[9] locate：行號要由片段文字比對算出來，不能照抄模型報的")
    # 為什麼值得一組測試：2026-09-21 拿八次真實 review 的 artifact 實測（n=16），
    # 模型報的行號只有 1 筆真的指向它自己 evidence 引用的那段 code，
    # 其餘 15 筆偏移 +1 到 +24 行。最誇張的一筆，evidence 明寫
    # 「第 48 行：`BASE='...base.sha'`」，而那行實際在 55。
    locator = load(".github/scripts/locate.py", "locate")
    index = locator.index_diff(SAMPLE_DIFF)
    check(
        "index_diff 留下行內容而不只是行號",
        index.get("src/handler.ts", {}).get(12) == '  db.query("SELECT * FROM t WHERE id=" + id);',
        index.get("src/handler.ts", {}).get(12),
    )

    # 模型把行號報錯（說 10，實際在 12），片段唯一命中要把它拉回來。
    drifted = {
        "path": "src/handler.ts",
        "line": 10,
        "existing_code": 'db.query("SELECT * FROM t WHERE id=" + id);',
    }
    line, how = locator.resolve_line(drifted, index)
    check("片段唯一命中時修正錯誤行號", line == 12, f"{line} / {how}")

    # 片段在該檔找不到 → 退回模型行號，不要自己猜一個。
    missing = {"path": "src/handler.ts", "line": 12, "existing_code": "this_string_is_not_in_the_diff_at_all()"}
    line, how = locator.resolve_line(missing, index)
    check("片段定不到時退回模型行號", line == 12 and "退回模型行號" in how, f"{line} / {how}")

    # 片段與模型行號都定不到 → 誠實回 None，交給呼叫端降級。
    hopeless = {"path": "src/handler.ts", "line": 999, "existing_code": "still_not_here_either()"}
    line, how = locator.resolve_line(hopeless, index)
    check("兩者都定不到時回 None", line is None, f"{line} / {how}")

    # 多重命中一律不猜：挑一個等於拿錯位置換錯位置。
    dup_diff = SAMPLE_DIFF.replace("+  return user.name;", "+  return user.name;\n+  const id = req.query.id;")
    dup_index = locator.index_diff(dup_diff)
    ambiguous = {"path": "src/handler.ts", "line": 999, "existing_code": "const id = req.query.id;"}
    line, how = locator.resolve_line(ambiguous, dup_index)
    check("多重命中時拒絕定位", line is None and "多重命中" in how, f"{line} / {how}")

    # finding 掛錯檔案但內容引對了 → 跨檔唯一命中要改寫 path。
    wrong_file = {"path": "README.md", "line": 1, "existing_code": 'db.query("SELECT * FROM t WHERE id=" + id);'}
    line, how = locator.resolve_line(wrong_file, index)
    check(
        "跨檔唯一命中時改寫 path",
        line == 12 and wrong_file["path"] == "src/handler.ts",
        f"{line} / {wrong_file['path']} / {how}",
    )

    # 太短的片段不拿來定位（`}`、`fi` 這類到處都命中）。
    check("過短的片段被忽略", locator.extract_snippets("`fi`", "`}`") == [], locator.extract_snippets("`fi`", "`}`"))

    # ⚠️ 紅綠對照：existing_code 是整段程式碼，而程式碼的 docstring／註解裡含反引號
    # 是完全正常的。舊版把 existing_code 與 evidence 走同一條路徑，看到反引號就去挖
    # 裡面的內容當片段 → 拿 `helper.func` 比對，命中了 docstring 裡提到它的那一行，
    # 而不是這段程式碼的開頭。2026-09-21 在真實 PR 上實際錯位 3 行。
    backtick_diff = (
        "diff --git a/m.py b/m.py\n--- a/m.py\n+++ b/m.py\n@@ -1,0 +1,5 @@\n"
        "+def normalize_ws(text):\n"
        '+    """壓縮空白。\n'
        "+\n"
        "+    公開的原因：`helper.func` 驗證時要用同一套正規化。\n"
        '+    """\n'
    )
    bt_index = locator.index_diff(backtick_diff)
    code_with_backticks = (
        'def normalize_ws(text):\n    """壓縮空白。\n\n    公開的原因：`helper.func` 驗證時要用同一套正規化。\n    """'
    )
    check(
        "literal_snippets 不挖反引號，整段當一個片段",
        locator.literal_snippets(code_with_backticks) == [code_with_backticks],
        locator.literal_snippets(code_with_backticks),
    )
    bt_finding = {"path": "m.py", "line": 1, "existing_code": code_with_backticks}
    line, how = locator.resolve_line(bt_finding, bt_index)
    check("含反引號的整段程式碼定位到它的第一行", line == 1, f"{line} / {how}")
    # 對照組：同樣內容放在 evidence（散文欄位）才該挖反引號
    check(
        "散文欄位仍然挖反引號",
        "helper.func" in locator.extract_snippets("依據：`helper.func` 這個呼叫"),
        locator.extract_snippets("依據：`helper.func` 這個呼叫"),
    )

    # 摘要表格與 inline comment 必須指同一個位置。定位若放在下游的 post_review，
    # inline 會貼在修正後的行、而 review.md 還印著模型原本報的行號——
    # 兩邊對不起來，讀的人會以為系統壞了。所以定位在產 markdown 之前做。
    drift_result = {
        "summary": "s",
        "verdict": "comment",
        "findings": [
            {
                "path": "src/handler.ts",
                "line": 10,
                "side": "RIGHT",
                "severity": "blocker",
                "confidence": 0.9,
                "title": "SQLi",
                "body": "x",
                "existing_code": 'db.query("SELECT * FROM t WHERE id=" + id);',
                "evidence": "",
            }
        ],
    }
    for fnd in drift_result["findings"]:
        resolved, _ = locator.resolve_line(fnd, index)
        if resolved is not None:
            fnd["line"] = resolved
    md_after = reviewer.render_markdown(
        drift_result, {"number": 7, "base_ref": "main", "head_sha": "abc"}, "m", {}, False
    )
    check("摘要用的是修正後的行號", "src/handler.ts:12" in md_after, md_after[:0])
    check("摘要不再出現模型報錯的行號", "src/handler.ts:10" not in md_after, md_after[:0])

    print("[10] select_rules：依 diff 的檔案型態挑補充規則")
    RULES = ROOT / "prompts/rules"
    text, used = reviewer.select_rules(SAMPLE_DIFF, str(RULES))
    check("純 ts/markdown 的 diff 不套任何補充規則", used == [], used)

    wf_diff = "diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml\n+  run: echo hi\n"
    text, used = reviewer.select_rules(wf_diff, str(RULES))
    check("workflow 檔案套到 github-workflows.md", used == ["github-workflows.md"], used)
    check("規則內容真的被讀進來", "pull_request_target" in text, len(text))

    py_diff = "diff --git a/tools/x.py b/tools/x.py\n+import os\n"
    text, used = reviewer.select_rules(py_diff, str(RULES))
    check("py 檔案套到 python.md", used == ["python.md"], used)

    both = wf_diff + py_diff
    text, used = reviewer.select_rules(both, str(RULES))
    check("混合 diff 兩份都套且不重複", used == ["github-workflows.md", "python.md"], used)

    # 一般 YAML 不該吃到 workflow 規則——順序敏感，RULE_MAP 靠 pattern 而非副檔名
    plain_yaml = "diff --git a/config/app.yml b/config/app.yml\n+key: v\n"
    _, used = reviewer.select_rules(plain_yaml, str(RULES))
    check("非 workflow 的 yml 不套 workflow 規則", used == [], used)

    _, used = reviewer.select_rules(wf_diff, "/nonexistent/dir")
    check("規則目錄不存在時安靜跳過", used == [], used)

    # 補充規則是 prompt，裡面不能有寫給人看的元評論——那會進到模型的輸入裡
    for rf in sorted(RULES.glob("*.md")):
        body = rf.read_text(encoding="utf-8")
        check(
            f"{rf.name} 沒有元評論標記",
            not re.search(r"(實測無效|待驗證|TODO|FIXME|這條沒用|先留著)", body),
            rf.name,
        )

    print("[11] truncation_error：輸出被 max_tokens 砍斷要講實話，不要讓它偽裝成解析失敗")
    check(
        "正常結束不報錯",
        reviewer.truncation_error("stop", '{"summary":"x"}', 8192, "disabled") is None,
    )
    check(
        "沒有 finish_reason 不報錯",
        reviewer.truncation_error(None, '{"summary":"x"}', 8192, "disabled") is None,
    )
    cut = reviewer.truncation_error("length", '{"summary":"半截', 8192, "disabled")
    check("截斷時回傳訊息", cut is not None, cut)
    check("訊息點出 max_tokens 與數值", cut is not None and "max_tokens=8192" in cut, cut)
    check("訊息給的是調高額度的指示", cut is not None and "--max-tokens" in cut, cut)
    # thinking 開啟時 reasoning tokens 與輸出共用額度，content 會是空字串——
    # 同樣是 finish_reason=length，但要修的地方不一樣。
    empty = reviewer.truncation_error("length", "", 8192, "high")
    check(
        "thinking 吃光額度時指向 thinking 而不是 max_tokens",
        empty is not None and "--thinking disabled" in empty,
        empty,
    )
    check(
        "thinking=disabled 但內容空白時仍走一般訊息",
        (reviewer.truncation_error("length", "", 8192, "disabled") or "").find("--max-tokens") != -1,
    )
    # 2026-09-19 實測：max-tokens 給到 32768 仍被 reasoning 吃光（用掉 31408），
    # 而那次 content 是有東西的。只按「content 空不空」分流會在這裡給錯建議。
    partial = reviewer.truncation_error("length", '{"summary":"半截', 8192, "high")
    check(
        "thinking 開著且已有部分輸出時仍指向 thinking",
        partial is not None and "--thinking disabled" in partial,
        partial,
    )
    # content 在 OpenAI 相容回應裡可能是 null，不能讓偵測本身先崩掉
    none_content = reviewer.truncation_error("length", None, 8192, "disabled")
    check("content 為 None 時不崩潰且仍回訊息", none_content is not None, none_content)

    print("[12] review-local.sh：本機入口的參數必須跟 CI 對齊")
    local_sh = (ROOT / "review-local.sh").read_text(encoding="utf-8")
    # 少了 --rules-dir，同一份 diff 在本機與 CI 會得到不同結果，而兩邊都不提示。
    check("有傳 --rules-dir", "--rules-dir" in local_sh, "review-local.sh")
    check("指向 prompts/rules", "prompts/rules" in local_sh, "review-local.sh")
    # 截斷訊息叫使用者調高 --max-tokens，本機入口就必須真的調得動。
    check("--max-tokens 可由環境變數覆寫", "MAX_TOKENS" in local_sh, "review-local.sh")

    print("[13] extract_json：內容不完整不可以偽裝成格式錯誤")
    # 2026-09-22：第二層 fallback 的 rfind("}") 會抓到「中途某一筆的收尾 }」，
    # 切出來的片段必然語法錯誤，於是錯誤訊息指向片段裡的奇怪位置（實例：column 92）
    # ——讀起來像模型吐了畸形 JSON，真因卻是內容少了尾巴。
    # 與 [11] 是不同路徑：那條看 finish_reason == "length"，這條 finish_reason 正常。
    def parse_err(text: str) -> str:
        try:
            reviewer.extract_json(text)
        except Exception as err:  # noqa: BLE001 - 這裡要驗的就是錯誤訊息本身
            return str(err)
        return ""

    # 字串都收好了，但 { [ { 三層沒收尾
    cut_obj = (
        '{"verdict": "changes_requested", "findings": ['
        '{"path": "a.py", "line": 3, "evidence": "ok"}, {"path": "b.py", "line": 9,'
    )
    msg = parse_err(cut_obj)
    check("物件中途截斷講的是不完整", "不完整" in msg, msg)
    check("物件中途截斷點出還差幾層括號", "括號" in msg, msg)
    # 真實截斷最常見的樣子：前面有一筆完整的 finding，後面切在 evidence 字串中途。
    # rfind("}") 在這裡抓得到第一筆的收尾 }，正是偽裝發生的地方。
    cut_mixed = (
        '{"verdict": "changes_requested", "findings": ['
        '{"path": "a.py", "line": 3, "evidence": "ok"}, '
        '{"path": "b.py", "line": 9, "evidence": "這裡被切'
    )
    check("有完整前綴的截斷也不偽裝", "不完整" in parse_err(cut_mixed), parse_err(cut_mixed))
    check(
        "字串中途截斷指向字串沒收尾",
        "字串中途" in parse_err('{"summary": "講到一半就沒了'),
        parse_err('{"summary": "講到一半就沒了'),
    )
    # 有開頭 { 卻連一個 } 都沒有，舊版報「找不到 JSON 物件」會把人帶去查格式
    check("有 { 無 } 報不完整", "不完整" in parse_err('{"findings": [{"path": "a.py"'), "")
    # 誤報探針：以下兩種是真的畸形，不可以被講成「不完整」
    check("括號平衡但語法錯仍報格式錯誤", "不完整" not in parse_err('{"a": }'), parse_err('{"a": }'))
    # `{"a": 1}}` 兩種實作都解析不了（Extra data），這裡要驗的是它**不會被講成**
    # 「不完整」——收尾多過開頭是畸形，方向剛好相反。
    check("收尾多過開頭不判成不完整", "不完整" not in parse_err('{"a": 1}}'), parse_err('{"a": 1}}'))
    # never-break 護欄：字串裡的括號與跳脫引號不可以被當成結構
    check("字串內的括號不誤判", reviewer.extract_json('{"msg": "a } b { c"}') == {"msg": "a } b { c"})
    check("跳脫引號不誤判", reviewer.extract_json(r'{"msg": "說\"嗨\""}') == {"msg": '說"嗨"'})

    # 2026-09-22 真實事故：模型在 finding 的 body 裡寫 markdown code fence 給修正建議，
    # 而舊版「先剝 fence 再 json.loads」的 re.search 會抓到**那一段**，把整份合法 JSON
    # 換成 body 裡的 YAML 片段，再從裡面切出 `{{ secrets.FOO }}`
    # → Expecting property name ... line 1 column 2。AI review 給建議時本來就會寫
    # code fence，所以這不是罕見輸入，是必然會再發生的。
    fenced_body = json.dumps(
        {
            "verdict": "comment",
            "findings": [{"body": "建議修正為：\n```yaml\nFOO: ${{ secrets.FOO }}\n```\n就這樣"}],
        },
        ensure_ascii=False,
    )
    parsed_fenced = reviewer.extract_json(fenced_body)
    check(
        "body 裡含 code fence 的合法 JSON 仍解析得出來",
        parsed_fenced.get("verdict") == "comment",
        parsed_fenced,
    )
    check(
        "body 內容沒有被 fence 剝壞",
        parsed_fenced["findings"][0]["body"].startswith("建議修正為"),
        parsed_fenced["findings"][0]["body"][:40],
    )
    # 同一形狀但被截斷（真實那次就是這樣）：要報不完整，不可以報 column
    cut_fenced = fenced_body[: fenced_body.index("就這樣")]
    check("body 含 fence 又被截斷時報不完整", "不完整" in parse_err(cut_fenced), parse_err(cut_fenced))
    # never-break：原本就支援的三種輸入不可以因為調順序而壞掉
    check("純 JSON 仍可解析", reviewer.extract_json('{"a": 1}') == {"a": 1})
    check("整份被 fence 包住仍可解析", reviewer.extract_json('```json\n{"a": 1}\n```') == {"a": 1})
    check("前後綴雜訊仍可解析", reviewer.extract_json('好的：\n{"a": 2}\n以上。') == {"a": 2})
    check(
        "前後綴雜訊 + fence 包 JSON 仍可解析",
        reviewer.extract_json('結果如下：\n```json\n{"a": 3}\n```\n以上。') == {"a": 3},
    )

    print("[14] diagnostic_excerpt：解析失敗要印得出斷點")
    # 原本只印 content[:2000]。內容不完整時斷點在尾巴，印開頭正好把唯一
    # 有診斷價值的地方切掉，而且看不出總長度——「被切斷」和「從頭就亂吐」在 log 上同形。
    big = "H" * 3000 + "TAILMARK"
    excerpt = reviewer.diagnostic_excerpt(big)
    check("有講總長度", str(len(big)) in excerpt, excerpt[:60])
    check("印得到尾巴", "TAILMARK" in excerpt, "尾巴被切掉了")
    check("短內容整份印出", reviewer.diagnostic_excerpt("abc").endswith("abc"))
    check("content 為 None 時不崩潰", isinstance(reviewer.diagnostic_excerpt(None), str))
    # 函式對了但沒接上去等於沒修：釘住解析失敗那條路徑真的走這個函式。
    # 只看那一行，不掃全檔——docstring 裡留著 `content[:2000]` 講歷史，掃全檔會誤判。
    src = (ROOT / ".github/scripts/deepseek_review.py").read_text(encoding="utf-8")
    fail_path = [ln for ln in src.splitlines() if "無法解析模型輸出" in ln]
    check("找得到解析失敗那行", len(fail_path) == 1, fail_path)
    check(
        "解析失敗路徑有接上 diagnostic_excerpt",
        any("diagnostic_excerpt(content)" in ln for ln in fail_path),
        fail_path,
    )
    check(
        "沒有退回只印開頭的寫法",
        not any("content[:2000]" in ln for ln in fail_path),
        fail_path,
    )

    print("[15] 送出前掃描：禁用詞命中就拒送，而且訊息不可以洩漏內容")
    # 這組有一半在驗「它不做什麼」：清單本身就是不該公開的東西，
    # 介面回傳的是「第幾條」不是值，錯誤訊息也只給條號。
    terms, ignored = reviewer.load_blocked_terms("alpha-secret\nbeta-private\n")
    check("正常清單解析出兩條", terms == ["alpha-secret", "beta-private"], terms)
    check("正常清單沒有東西被忽略", ignored == [], ignored)
    # ⚠️ 空字串 `in` 任何字串都成立 —— 沒濾掉就變成「永遠拒送」，
    # 而那個故障看起來像「掃描很嚴格」，不會有人發現。
    terms_blank, _ = reviewer.load_blocked_terms("\n# 這是註解\nalpha-secret\n   \n")
    check("空行與 # 註解被略過", terms_blank == ["alpha-secret"], terms_blank)
    check(
        "空行沒有讓掃描擋下一切",
        reviewer.blocked_terms_hits({"x": "完全無關的內容"}, terms_blank) == [],
        "空字串混進清單會 match 一切",
    )
    # 過短同理：兩個字元的詞幾乎必然出現在任何 diff 裡
    terms_short, ignored_short = reviewer.load_blocked_terms("ab\nalpha-secret\n")
    check("過短的詞被忽略", terms_short == ["alpha-secret"], terms_short)
    check("忽略時回報的是行號不是值", ignored_short == [1], ignored_short)
    # 大小寫：leak-guard 的舊規則只攔小寫形式，實測放行 45%
    check(
        "大寫形式仍然命中",
        len(reviewer.blocked_terms_hits({"diff": "這裡有 ALPHA-SECRET"}, ["alpha-secret"])) == 1,
    )
    check(
        "命中回報正確區段",
        reviewer.blocked_terms_hits({"rubric": "乾淨", "user": "含 alpha-secret"}, ["alpha-secret"])
        == [("user", 1)],
    )
    check("沒命中就不擋", reviewer.blocked_terms_hits({"user": "乾淨"}, ["alpha-secret"]) == [])
    check("未設清單等於不掃", reviewer.load_blocked_terms(None) == ([], []))
    # 核心安全性質：回傳值不可以帶出禁用詞本身，否則下一個人就會把它寫進錯誤訊息
    leaked = str(reviewer.blocked_terms_hits({"user": "含 alpha-secret"}, ["alpha-secret"]))
    check("回傳值不含禁用詞本身", "alpha-secret" not in leaked, leaked)
    # 函式對了但訊息印出值等於沒做：釘住錯誤訊息那幾行
    # 限定到 log( 那行：docstring 的離開碼說明也含同一串字，不限定會抓到兩行
    scan_lines = [ln for ln in src.splitlines() if "送出前掃描命中" in ln and "log(" in ln]
    check("找得到掃描的錯誤訊息", len(scan_lines) == 1, scan_lines)
    check("錯誤訊息沒有內插禁用詞", not any("term" in ln for ln in scan_lines), scan_lines)
    check("命中時走離開碼 3", "return 3" in src)

    print("[16] extract_snippets：『』 沒有收尾時不可以退化成平方時間")
    # 2026-09-23 CodeQL `py/polynomial-redos`：舊版用 `『(.+?)』`（re.S），遇到沒有收尾的 『
    # 每個 『 都各自往後掃到字串尾。實測 64K 字元 5.4 秒、128K 字元 21.7 秒；輸入是模型
    # 輸出的 evidence / body，diff 裡的 prompt injection 可以左右它。
    # 前五項釘「結果沒變」，新舊版都該 PASS；後兩項釘「不再平方」，舊版必須 FAIL。
    check(
        "『』 與反引號都挖得出來",
        locator.extract_snippets("看『foo_bar_baz()』和 `qux_quux()`") == ["foo_bar_baz()", "qux_quux()"],
        locator.extract_snippets("看『foo_bar_baz()』和 `qux_quux()`"),
    )
    check(
        "巢狀：從第一個 『 取到第一個 』",
        locator.extract_snippets("『outer『inner_code()』") == ["outer『inner_code()"],
        locator.extract_snippets("『outer『inner_code()』"),
    )
    check(
        "緊接在 『 後面的 』 算內容（.+? 至少吃一個字元）",
        locator.extract_snippets("『』long_enough』") == ["』long_enough"],
        locator.extract_snippets("『』long_enough』"),
    )
    check(
        "內容可以跨行（re.S 語意）",
        locator.extract_snippets("『line_one\nline_two』") == ["line_one\nline_two"],
        locator.extract_snippets("『line_one\nline_two』"),
    )
    check(
        "沒有收尾就沒有片段",
        locator.extract_snippets("『unclosed_one『unclosed_two") == [],
        locator.extract_snippets("『unclosed_one『unclosed_two"),
    )
    # 第二種形狀擋的是「先查字串裡有沒有 』 再跑 regex」這種修法：』 在最前面照樣平方。
    for label, text in (
        ("『 沒有收尾", "『" + "『a" * 32_000),
        ("唯一的 』 在最前面", "』" + "『a" * 32_000),
    ):
        started = time.perf_counter()
        locator.extract_snippets(text)
        elapsed = time.perf_counter() - started
        check(f"64K 字元、{label}：0.5 秒內跑完", elapsed < 0.5, f"{elapsed:.2f}s")

    print("[17] rubric 講給模型聽的門檻，必須等於 min-confidence 的預設值")
    # 2026-09-24 rubric 改成直接告訴模型「0.7 以上貼成行內留言」：同一份合成標的各跑 30 次，
    # 信心當排序訊號時 AUC 0.825 → 0.876。這個數字同時是 reusable workflow 與 post_review.py
    # 的預設門檻——三處寫同一件事，改一處漏一處時 rubric 會安靜地講錯，模型照錯的門檻給分。
    rubric_text = (ROOT / "prompts/review-rubric.md").read_text(encoding="utf-8")
    stated = re.search(r"\*\*([0-9.]+) 以上貼成行內留言，低於 \1 只列在摘要表\*\*", rubric_text)
    wf_text = (ROOT / ".github/workflows/reusable-ai-review-post.yml").read_text(encoding="utf-8")
    wf_default = input_default(wf_text, "min-confidence")
    post_text = (ROOT / ".github/scripts/post_review.py").read_text(encoding="utf-8")
    post_match = re.search(r'"--min-confidence", type=float, default=([0-9.]+)', post_text)
    post_default = post_match.group(1) if post_match else None
    check("rubric 寫了門檻", stated is not None)
    for where, found in (("reusable workflow", wf_default), ("post_review.py", post_default)):
        check(
            f"rubric 的門檻 = {where} 的預設值",
            stated is not None and found is not None and float(stated.group(1)) == float(found),
            (stated and stated.group(1), found),
        )

    print("[18] workflow：外部 action 釘 commit SHA，input 不直接內插進 run")
    # 2026-09-24 實測：caller 開了「強制 action 釘 SHA」時，擋下來的是 kit 裡面的 tag 引用，
    # caller 自己怎麼釘都沒用。v1.4.1 起全部釘 SHA；這個承諾壞掉時本 repo 的 CI 照樣全綠
    # （本 repo 沒開那個政策，03/04 又跑已發布的 @v1），所以只能在這裡擋。
    # 註解要寫完整的 vX.Y.Z 並放在行尾，Dependabot 換 SHA 時才會一起更新。
    wf_paths = sorted([*(ROOT / ".github/workflows").glob("*.yml"), *(ROOT / ".github/workflows").glob("*.yaml")])
    ext_uses: list[str] = []
    unpinned: list[str] = []
    run_hits: list[str] = []
    for wf_path in wf_paths:
        text = wf_path.read_text(encoding="utf-8")
        for no, ref, comment in workflow_uses(text):
            where = f"{wf_path.name}:{no}"
            ext_uses.append(where)
            if not (
                re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref)
                and re.fullmatch(r"v\d+\.\d+\.\d+", comment)
            ):
                unpinned.append(f"{where} {ref} #{comment}")
        run_hits += [f"{wf_path.name}:{no}" for no in run_block_input_refs(text)]
    check("找得到外部 action 的 uses:", bool(ext_uses), len(ext_uses))
    check(
        "外部 action 全部釘 40 字元 SHA，行尾註解是完整版本號",
        not unpinned,
        f"{len(unpinned)} 處，例如 {unpinned[:3]}",
    )
    check("run: 裡沒有直接內插 input", not run_hits, run_hits)
    probe_hits = run_block_input_refs(RUN_PROBE)
    check("探針：run: 裡的內插抓得到（含 `- run: |`），env:／with: 的值不算", probe_hits == [9, 13, 20], probe_hits)

    print("[19] repo 規範檔：切條目、逐字渲染、接在 diff 後面")
    # v1.5.0 的 opt-in 功能（rules-loop 實驗的 D0f）。呈現逐字沿用實驗的 v01：
    # 那一版盲標驗過，改一個字就等於換了一個沒量過的 prompt，所以整段逐字釘住。
    # 切法是子超 2026-09-28 裁定的「條目為主」。
    rules_a = "# Review rules\n## Python\n- 不要用 print，用 logger\n- 例外要帶 context\n## API 回應\n回應欄位一律用 camelCase，\n既有的 snake_case 欄位不要改。\n"
    block_a, ids_a = reviewer.render_repo_rules(reviewer.parse_repo_rules(rules_a))
    expected_block_a = (
        "## 這個 repo 的規範\n\n以下是這個 repo 自己訂的規範，和上面的通用要求一起適用於這次改動。\n\n"
        "- [R01] （Python）不要用 print，用 logger\n"
        "- [R02] （Python）例外要帶 context\n"
        "- [R03] **API 回應**\n  回應欄位一律用 camelCase，\n  既有的 snake_case 欄位不要改。\n\n"
        "如果某個 finding 是違反上面的某一條規範，請在它的 `title` 開頭標出規範編號，"
        "例如 `[R03] …`；一個 finding 只標一條。\n"
    )
    check("渲染結果逐字等於 v01 的呈現（開頭說明、清單、標編號那句）", block_a == expected_block_a, block_a)
    check(
        "編號對到每條的第一行（分組標籤一起）",
        ids_a == {"R01": "（Python）不要用 print，用 logger", "R02": "（Python）例外要帶 context", "R03": "API 回應"},
        ids_a,
    )
    rules_b = textwrap.dedent(
        """\
        前言不送
        - 節外的條目
          它的續行

          空行之後的縮排續行
        不縮排的散文：結束上一條，而且不送
        ## 有條目的節
        節裡的散文不送
        - 條目一
        ### 小標是一般文字：結束條目一，不送
        ## 只有散文的節
        第一行
        ```python
        # 這不是標題
        ```
        """
    )
    parsed_b = reviewer.parse_repo_rules(rules_b)
    check("條目、有條目的節、只有散文的節：切成 3 條", len(parsed_b) == 3, parsed_b)
    if len(parsed_b) == 3:
        check(
            "縮排續行跟著條目，空行不中斷",
            parsed_b[0]["head"] == "節外的條目" and parsed_b[0]["rest"] == ["它的續行", "", "空行之後的縮排續行"],
            parsed_b[0],
        )
        check("節外的條目沒有分組標籤", parsed_b[0]["label"] is None, parsed_b[0])
        check("節裡的條目帶節標題；節裡的散文與 ### 小標不送", parsed_b[1] == {"kind": "item", "label": "有條目的節", "head": "條目一", "rest": []}, parsed_b[1])
        check(
            "code block 裡的 `# ` 不被當成標題，整段留在那一節",
            parsed_b[2]["kind"] == "section" and parsed_b[2]["head"] == "只有散文的節"
            and parsed_b[2]["rest"] == ["第一行", "```python", "# 這不是標題", "```"],
            parsed_b[2],
        )
    # PR #47 AI review 第二輪 G1（部分成立）：條目那一行直接開 code block 時，開頭沒被當成 fence，
    # 結尾那行 ``` 反而被當成「開」，後面的條目全被吞進第一條
    inline_fence = "- ```python\n  print(\"hello\")\n  ```\n- 下一條\n- 再下一條\n"
    check(
        "條目那一行就開 code block（`- ```python`）：結尾的 ``` 是收尾，後面的條目照樣切開",
        [r["head"] for r in reviewer.parse_repo_rules(inline_fence)] == ["```python", "下一條", "再下一條"],
        [(r["head"], r["rest"]) for r in reviewer.parse_repo_rules(inline_fence)],
    )
    check("整份都是散文：0 條", reviewer.parse_repo_rules("# 標題\n只有散文\n") == [])
    check("`*` 也算條目", [r["head"] for r in reviewer.parse_repo_rules("* 星號條目\n")] == ["星號條目"])

    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        diff_r = (
            "diff --git a/app/svc.py b/app/svc.py\n--- a/app/svc.py\n+++ b/app/svc.py\n"
            "@@ -1,2 +1,4 @@\n import os\n+print(\"debug\")\n+value = compute()\n def run():\n"
        )
        (tdp / "pr.diff").write_text(diff_r, encoding="utf-8")
        (tdp / "rules.md").write_text(rules_a, encoding="utf-8")
        rubric_path = ROOT / "prompts/review-rubric.md"
        model_findings = [
            {"path": "app/svc.py", "line": 2, "severity": "minor", "confidence": 0.9, "title": "[R01] 用了 print",
             "body": "改用 logger。", "existing_code": 'print("debug")'},
            {"path": "app/svc.py", "line": 3, "severity": "major", "confidence": 0.8, "title": "compute 可能丟例外",
             "body": "沒有處理。", "existing_code": "value = compute()"},
            {"path": "app/svc.py", "line": 3, "severity": "minor", "confidence": 0.8, "title": "[R99] 不存在的編號",
             "body": "", "existing_code": "value = compute()"},
            {"path": "app/svc.py", "line": 3, "severity": "minor", "confidence": 0.7, "title": "例外沒帶 context",
             "body": "違反 （R02）。", "existing_code": "value = compute()"},
            {"path": "app/svc.py", "line": 2, "severity": "minor", "confidence": 0.7, "title": "[R99] 標錯",
             "body": "其實是 [R01]", "existing_code": 'print("debug")'},
        ]
        calls: list[dict] = []

        def fake_completion(base_url, api_key, payload, timeout, retries):
            calls.append(payload)
            content = json.dumps({"summary": "s", "verdict": "comment", "findings": model_findings}, ensure_ascii=False)
            return {"choices": [{"message": {"content": content}, "finish_reason": "stop"}], "usage": {}}

        real_completion = reviewer.chat_completion
        reviewer.chat_completion = fake_completion
        try:
            base_args = ["--diff", str(tdp / "pr.diff"), "--rubric", str(rubric_path),
                         "--rules-dir", str(ROOT / "prompts/rules")]
            env = {"DEEPSEEK_API_KEY": "sk-selftest", "REVIEW_BLOCKED_TERMS": "",
                   "GITHUB_STEP_SUMMARY": str(tdp / "summary.md")}
            rc_n, _, _ = run_cli(reviewer, [*base_args, "--out", str(tdp / "n.md"),
                                            "--findings-out", str(tdp / "n.json")], env)
            rc_r, _, err_r = run_cli(reviewer, [*base_args, "--repo-rules", str(tdp / "rules.md"),
                                                "--out", str(tdp / "r.md"), "--findings-out", str(tdp / "r.json")], env)
            check("一般那次與規範那次都跑完（假 API）", rc_n == 0 and rc_r == 0 and len(calls) == 2, (rc_n, rc_r, err_r[-300:]))
            if len(calls) == 2:
                normal_user = calls[0]["messages"][1]["content"]
                rules_user = calls[1]["messages"][1]["content"]
                check("system prompt 兩次都是同一份 rubric", calls[0]["messages"][0]["content"] == calls[1]["messages"][0]["content"])
                check("規範區塊逐字出現在 user message", expected_block_a in rules_user)
                check("一般那次沒有規範區塊", reviewer.REPO_RULES_HEADER not in normal_user)
                pos_diff = rules_user.find("value = compute()")
                pos_rules = rules_user.find(reviewer.REPO_RULES_HEADER)
                pos_typed = rules_user.find("## 這次改動涉及的檔案型態")
                check("順序：diff → repo 規範 → 補充規則（同 v01）", 0 < pos_diff < pos_rules < pos_typed, (pos_diff, pos_rules, pos_typed))
                common = os.path.commonprefix([normal_user, rules_user])
                # meta 與 diff 各一對 ``` ：到 diff 收尾為止兩次逐字相同（命中快取的前提，不保證命中）
                check("到 diff 收尾為止兩次呼叫逐字相同", common.count("```") >= 4 and "value = compute()" in common, common[-80:])
            kept = json.loads((tdp / "r.json").read_text(encoding="utf-8"))
            check(
                "只留標了有效編號的：[R01] 留、沒標丟、[R99] 丟、只標在 body 的收、title 標錯不退去 body",
                [(f["title"], f.get("rule")) for f in kept] == [("[R01] 用了 print", "R01"), ("例外沒帶 context", "R02")],
                [(f["title"], f.get("rule")) for f in kept],
            )
            check("留下的帶著規範第一行", [f.get("rule_text") for f in kept] == ["（Python）不要用 print，用 logger", "（Python）例外要帶 context"], kept)
            summary_text = (tdp / "summary.md").read_text(encoding="utf-8")
            check(
                "Step Summary：規範那次只寫一行統計，不出現第二份完整 review",
                summary_text.count("DeepSeek Code Review") == 1 and "### repo 規範那次呼叫" in summary_text,
                summary_text[-200:],
            )
            # 規範檔也是外送內容：禁用詞只出現在規範檔時，照樣要在送出前擋下
            (tdp / "secret-rules.md").write_text("- 內部代號 zz-rule-secret 不要外流\n", encoding="utf-8")
            before = len(calls)
            rc_b, _, err_b = run_cli(reviewer, [*base_args, "--repo-rules", str(tdp / "secret-rules.md"), "--out", str(tdp / "b.md"),
                                                "--findings-out", str(tdp / "b.json")], {**env, "REVIEW_BLOCKED_TERMS": "zz-rule-secret"})
            check("禁用詞只在規範檔裡：拒送（離開碼 3）、沒有呼叫 API", rc_b == 3 and len(calls) == before, (rc_b, err_b[-200:]))
            check("拒送訊息沒有印出禁用詞本身", "zz-rule-secret" not in err_b)
            (tdp / "prose.md").write_text("只有散文，沒有條目\n", encoding="utf-8")
            (tdp / "many.md").write_text("".join(f"- 規範 {i}\n" for i in range(100)), encoding="utf-8")
            for label, name in (("解析出 0 條", "prose.md"), ("超過 99 條", "many.md"), ("檔案不存在", "missing.md")):
                rc_x, _, err_x = run_cli(reviewer, [*base_args, "--repo-rules", str(tdp / name), "--out", str(tdp / "x.md"),
                                                    "--findings-out", str(tdp / "x.json")], env)
                check(f"規範檔{label}：離開碼 1、印 ::warning::、沒有呼叫 API", rc_x == 1 and "::warning::" in err_x and len(calls) == before, (rc_x, err_x[-200:]))
        finally:
            reviewer.chat_completion = real_completion

    print("[20] 規範編號過濾：只認有效編號")
    rule_map = {"R01": "a", "R02": "b", "R03": "c"}
    for label, finding, want in (
        ("[R03] 開頭", {"title": "[R03] foo", "body": ""}, "R03"),
        ("全形括號（R02）", {"title": "（R02）foo", "body": ""}, "R02"),
        ("【R01】", {"title": "【R01】foo", "body": ""}, "R01"),
        ("編號不存在", {"title": "[R99] foo", "body": ""}, None),
        ("沒標", {"title": "foo", "body": "bar"}, None),
        ("只標在 body", {"title": "foo", "body": "違反 [R02]"}, "R02"),
        ("title 標錯編號，不退去 body（同實驗計分）", {"title": "[R99] foo", "body": "[R02]"}, None),
        ("一位數不算", {"title": "[R3] foo", "body": ""}, None),
        ("沒有括號不算", {"title": "R03 foo", "body": ""}, None),
    ):
        got = reviewer.cited_rule(finding, rule_map)
        check(label, got == want, got)

    print("[21] post：沒設規範檔的輸出逐字不變，有設才合併與加摘要")
    # 改 post_review.py 會影響所有 @v1 caller。golden 是改動前用 v1.4.1 的 post_review.py 產生的
    # （2026-09-28），不可以用新版重產——它就是「沒設規範檔的 caller 行為不變」的基準。
    golden = json.loads((ROOT / "tools/fixtures/post_review_golden.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        (tdp / "pr.diff").write_text(golden["diff"], encoding="utf-8")
        (tdp / "review.md").write_text(golden["review"], encoding="utf-8")

        def post_dry_run(findings: list[dict], extra: list[str]) -> tuple[int, str]:
            (tdp / "findings.json").write_text(json.dumps(findings, ensure_ascii=False), encoding="utf-8")
            rc, out, _ = run_cli(poster, ["--repo", "o/r", "--pr", "1", "--sha", "abc", "--review", str(tdp / "review.md"),
                                          "--findings", str(tdp / "findings.json"), "--diff", str(tdp / "pr.diff"),
                                          "--dry-run", *extra], {"GH_TOKEN": "dummy-for-dry-run"})
            return rc, out

        for case in golden["cases"]:
            for status in ([], ["--rules-status", "skipped", "--rules-findings", str(tdp / "none.json")]):
                rc, out = post_dry_run(case["findings"], [*case["args"], *status])
                tag = "rules-status=skipped" if status else "不帶新參數"
                check(f"golden {case['name']}（{tag}）逐字相同", rc == 0 and out == case["stdout"], out[:300])
        plain = {"severity": "minor", "title": "t", "body": "b", "confidence": 0.8}
        check(
            "一般 finding 的 inline 內文跟 v1.4.1 逐字相同",
            poster.inline_body(plain) == "<!-- deepseek-review -->\n**MINOR** — t\n\nb\n\n<sub>confidence 0.80 ｜ DeepSeek automated review</sub>",
            poster.inline_body(plain),
        )

        normal_case = next(c for c in golden["cases"] if c["name"] == "normal")
        rules_found = [
            {"path": "app/handler.py", "line": 13, "side": "RIGHT", "severity": "minor", "confidence": 0.9,
             "title": "[R01] 用了 print", "body": "改用 logger。", "existing_code": "", "evidence": "",
             "rule": "R01", "rule_text": "不要用 print"},
            {"path": "app/handler.py", "line": 19, "side": "RIGHT", "severity": "major", "confidence": 0.85,
             "title": "[R03] 函式沒有 docstring", "body": "補上。", "existing_code": "", "evidence": "",
             "rule": "R03", "rule_text": "公開函式要有 docstring"},
            {"path": "app/util.py", "line": 2, "side": "RIGHT", "severity": "minor", "confidence": 0.5,
             "title": "[R02] 低信心", "body": "", "existing_code": "", "evidence": "", "rule": "R02", "rule_text": "x"},
        ]
        (tdp / "rules.json").write_text(json.dumps(rules_found, ensure_ascii=False), encoding="utf-8")
        rc, out = post_dry_run(normal_case["findings"], ["--rules-status", "success", "--rules-findings", str(tdp / "rules.json")])
        check("有設規範檔：跑完", rc == 0, out[-300:])
        selected_json = json.loads(out[out.rindex("\n[") + 1:]) if "\n[" in out else []
        print_host = next((f for f in selected_json if f["title"] == "用 print 除錯"), {})
        check(
            "±3 行內跨 pass 合併：規範那則併進同一處的一般 finding",
            [m["rule"] for m in print_host.get("merged_rules", [])] == ["R01"],
            print_host,
        )
        check(
            "離最近的一般 finding 超過 3 行：單獨貼",
            any(f.get("rule") == "R03" for f in selected_json) and all(f.get("rule") != "R01" for f in selected_json),
            [f["title"] for f in selected_json],
        )
        check("低於門檻的規範 finding 不貼也不併", all("R02" not in json.dumps(f, ensure_ascii=False) for f in selected_json))
        check("低於門檻的規範 finding 列在「未張貼」並附原因", "[R02] 低信心（信心 0.50 < 0.7）" in out, out[-400:])
        check("摘要多一段「違反 repo 規範」", "### 違反 repo 規範（3 筆）" in out and "| `app/handler.py:19` | R03 |" in out, out[-600:])
        check(
            "合起來照嚴重度、信心排序（blocker → major → minor）",
            [f["severity"] for f in selected_json] == sorted([f["severity"] for f in selected_json], key=lambda s: -poster.SEVERITY_RANK[s]),
            [f["severity"] for f in selected_json],
        )
        merged_body = poster.inline_body(print_host) if print_host else ""
        check("合併的留言兩邊的重點都在、標出規範", "用 print 除錯" in merged_body and "同一處也違反 repo 規範 R01" in merged_body and "改用 logger。" in merged_body, merged_body)
        normal_selected = normal_case["stdout"][normal_case["stdout"].rindex("\n[") + 1:]
        for status in ("failure", "cancelled"):
            rc, out = post_dry_run(normal_case["findings"], ["--rules-status", status, "--rules-findings", str(tdp / "rules.json")])
            check(f"規範那次 {status}：摘要註明沒成功", "規範那次呼叫沒有成功" in out, out[-300:])
            check(f"規範那次 {status}：一般 review 的 inline 照舊", out[out.rindex("\n[") + 1:] == normal_selected, out[-300:])
        rc, out = post_dry_run(normal_case["findings"], ["--rules-status", "success", "--rules-findings", str(tdp / "none.json")])
        check("規範那次成功但 0 筆：摘要說明這次沒有", "這次沒有標了規範編號的 finding" in out, out[-300:])

    # ±3 的邊界要釘住：只測距離 0 和 6 的話，把寬度改成 0 或 5 都照樣全綠
    hosts = [{"path": "a.py", "line": 10, "title": "h10"}, {"path": "a.py", "line": 20, "title": "h20"}]
    extras = [
        {"path": "a.py", "line": 13, "title": "距離 3"},
        {"path": "a.py", "line": 14, "title": "距離 4"},
        {"path": "a.py", "line": 7, "title": "往上距離 3"},
        {"path": "b.py", "line": 10, "title": "別的檔案"},
        {"path": "a.py", "line": 17, "title": "兩邊都在範圍內，選近的（離 20 只有 3）"},
    ]
    alone = poster.merge_into(hosts, extras)
    check("距離 3 併、距離 4 不併、往上也算、別的檔案不併",
          [e["title"] for e in alone] == ["距離 4", "別的檔案"], [e["title"] for e in alone])
    check("併進最近的那則",
          [e["title"] for e in hosts[0].get("merged_rules", [])] == ["距離 3", "往上距離 3"]
          and [e["title"] for e in hosts[1].get("merged_rules", [])] == ["兩邊都在範圍內，選近的（離 20 只有 3）"],
          (hosts[0].get("merged_rules"), hosts[1].get("merged_rules")))

    wf_post = (ROOT / ".github/workflows/reusable-ai-review-post.yml").read_text(encoding="utf-8")
    step_normal = workflow_step(wf_post, "DeepSeek review（唯一跨越信任邊界的是「資料」）")
    step_rules = workflow_step(wf_post, "DeepSeek review（repo 規範）")
    step_post = workflow_step(wf_post, "貼回 PR（摘要 + inline comments）")
    check("找得到三個 step", bool(step_normal and step_rules and step_post))
    rules_input = indented_block(wf_post, "repo-rules-path:")
    check("新 input 預設留空（沒設的 caller 不會多呼叫）",
          "default: ''" in [ln.strip() for ln in rules_input.splitlines()], rules_input[-200:])
    check("規範那步失敗不擋一般 review（continue-on-error）", "continue-on-error: true" in step_rules)
    check("規範那步的最壞耗時有上限（timeout-minutes 與 --timeout／--retries）",
          "timeout-minutes: 6" in step_rules and "--timeout 120 --retries 1" in step_rules)
    check("規範那步的 env 包含一般那步的全部（含 REVIEW_BLOCKED_TERMS）",
          step_env_keys(step_normal) <= step_env_keys(step_rules) and "REVIEW_BLOCKED_TERMS" in step_env_keys(step_rules),
          (step_env_keys(step_normal), step_env_keys(step_rules)))
    post_if = next((ln for ln in step_post.splitlines() if ln.strip().startswith("if:")), "")
    check("貼文那步的 if 不依賴規範那步", "rules_review" not in post_if, post_if)
    check("貼文那步把規範那步的 outcome 傳給 post_review.py",
          "steps.rules_review.outcome" in step_post and '--rules-status "$RULES_STATUS"' in step_post)

    print("[22] inline 預設關閉：--no-inline 只貼摘要，定位、門檻與 blocker 判斷照舊")
    # v1.6.0：reusable workflow 的 inline-comments 預設 false，會帶 --no-inline（這個工具只當粗篩，
    # 行內留言讓每一則讀起來都像待辦）。腳本本身的預設不變——上面 [21] 的 golden 照舊逐字相同。
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        (tdp / "pr.diff").write_text(golden["diff"], encoding="utf-8")
        (tdp / "review.md").write_text(golden["review"], encoding="utf-8")
        (tdp / "rules.json").write_text(json.dumps(rules_found, ensure_ascii=False), encoding="utf-8")
        base_argv = ["--repo", "o/r", "--pr", "1", "--sha", "abc", "--review", str(tdp / "review.md"),
                     "--findings", str(tdp / "findings.json"), "--diff", str(tdp / "pr.diff")]

        for case in golden["cases"]:
            (tdp / "findings.json").write_text(json.dumps(case["findings"], ensure_ascii=False), encoding="utf-8")
            rc, out, _ = run_cli(poster, [*base_argv, "--dry-run", "--no-inline", *case["args"]],
                                 {"GH_TOKEN": "dummy-for-dry-run"})
            check(f"golden {case['name']}：摘要就是 review.md 原文、沒有「未張貼」段、待貼清單是空的",
                  rc == 0 and out == golden["review"] + "\n[]\n", out[-300:])

        (tdp / "findings.json").write_text(json.dumps(normal_case["findings"], ensure_ascii=False), encoding="utf-8")
        rc, out, _ = run_cli(poster, [*base_argv, "--dry-run", "--no-inline", "--rules-status", "success",
                                      "--rules-findings", str(tdp / "rules.json")], {"GH_TOKEN": "dummy-for-dry-run"})
        check("有設規範檔：規範段照樣附在摘要，沒有「未張貼」段，待貼清單是空的",
              rc == 0 and "### 違反 repo 規範（3 筆）" in out and "未張貼為 inline" not in out and out.endswith("\n[]\n"),
              out[-400:])

        # 真的走到貼文那段（gh 換成紀錄器）：dry-run 在貼文之前就 return，驗不到「沒打 API」
        calls: list[list[str]] = []
        original_gh = poster.gh
        try:
            poster.gh = lambda args, check=True: calls.append(list(args)) or ""
            rc, _, _ = run_cli(poster, [*base_argv, "--no-inline", "--request-changes-on-blocker"], {"GH_TOKEN": "dummy"})
            check("--no-inline：只呼叫一次 gh pr review，沒有任何 gh api（不查既有留言、不貼行內）",
                  [c[:2] for c in calls] == [["pr", "review"]], [c[:3] for c in calls])
            check("--no-inline：blocker 照樣觸發 --request-changes，離開碼 1",
                  rc == 1 and bool(calls) and "--request-changes" in calls[0], (rc, calls[:1]))
            calls.clear()
            rc, _, _ = run_cli(poster, [*base_argv, "--request-changes-on-blocker"], {"GH_TOKEN": "dummy"})
            check("對照：不帶 --no-inline 會查既有留言並貼行內（這組測項分得出兩種模式）",
                  any(c[:2] == ["api", "--paginate"] for c in calls) and any(c[:3] == ["api", "--method", "POST"] for c in calls),
                  [c[:3] for c in calls])
        finally:
            poster.gh = original_gh

    inline_input = indented_block(wf_post, "inline-comments:")
    check("新 input 預設 false（預設只貼摘要）",
          "default: false" in [ln.strip() for ln in inline_input.splitlines()], inline_input[-200:])
    check("貼文那步：inline-comments 不是 true 就帶 --no-inline，值走 env",
          "INLINE_COMMENTS: ${{ inputs.inline-comments }}" in step_post
          and '[ "$INLINE_COMMENTS" != "true" ]' in step_post
          and "NO_INLINE=(--no-inline)" in step_post
          and '"${NO_INLINE[@]}"' in step_post,
          step_post[-500:])

    print("[23] collect 的 exclude-paths：真的跑那段 script，不設時逐位元組不變")
    # 直接從 workflow 抽出 run 區塊，在暫存 repo 裡用 bash 跑：這段邏輯只存在 yml 裡，
    # 檢查字串有沒有出現抓不到「排除錯檔」這種問題。
    wf_collect = (ROOT / ".github/workflows/reusable-ai-review-collect.yml").read_text(encoding="utf-8")
    step_collect = workflow_step(wf_collect, "產生 diff 與 metadata（只做資料處理，不執行 PR 的程式碼）")
    script = textwrap.dedent(indented_block(step_collect, "run: |").split("\n", 1)[1])
    with tempfile.TemporaryDirectory() as td:
        repo = pathlib.Path(td) / "repo"
        repo.mkdir()
        git_env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        for who in ("AUTHOR", "COMMITTER"):
            git_env |= {f"GIT_{who}_NAME": "t", f"GIT_{who}_EMAIL": "t@example.com"}

        def git(*args: str) -> bytes:
            return subprocess.run(["git", *args], cwd=repo, env=git_env, check=True, capture_output=True).stdout

        def write(names: list[str], text: str) -> None:
            for name in names:
                (repo / name).parent.mkdir(parents=True, exist_ok=True)
                (repo / name).write_text(text, encoding="utf-8")

        lines20 = "".join(f"line {n}\n" for n in range(20))
        git("init", "-q", "-b", "main")
        write(["LICENSE", "README.md", "docs/SPEC.md", "docs/OLD.md", "docs/sub/說明 一.md", "src/a.rs", "z.rs"], lines20)
        git("add", "-A")
        git("commit", "-qm", "base")
        base_sha = git("rev-parse", "HEAD").decode().strip()
        git("mv", "docs/OLD.md", "docs/NEW.md")
        write(["README.md", "docs/SPEC.md", "docs/NEW.md", "docs/sub/說明 一.md", "src/a.rs", "z.rs"], lines20 + "changed\n")
        git("add", "-A")
        git("commit", "-qm", "head")
        plain = git("diff", "--unified=3", f"{base_sha}...HEAD")

        def collect(exclude: str, limit: int = 400000) -> tuple[int, bytes, str]:
            shutil.rmtree(repo / "out", ignore_errors=True)
            env = {**git_env, "LIMIT": str(limit), "EXCLUDE": exclude, "RUNNER_TEMP": td,
                   "PR_NUMBER": "1", "PR_HEAD_SHA": "h", "PR_BASE_REF": "main", "PR_HEAD_REPO": "o/r",
                   "PR_TITLE": "t", "PR_CHANGED_FILES": "6", "PR_ADDITIONS": "6", "PR_DELETIONS": "0"}
            body = script.replace("${{ github.event.pull_request.base.sha }}", base_sha)
            # GitHub 的預設 shell 就是 bash -e
            done = subprocess.run(["bash", "-e", "-c", body], cwd=repo, env=env, capture_output=True, text=True)
            made = repo / "out/pr.diff"
            return done.returncode, made.read_bytes() if made.exists() else b"", done.stdout + done.stderr

        def files(diff: bytes) -> list[str]:
            return [ln.split(" b/", 1)[-1] for ln in diff.decode().splitlines() if ln.startswith("diff --git ")]

        check("新 input 預設是空字串", "default: ''" in indented_block(wf_collect, "exclude-paths:"))
        rc, got, log = collect("")
        check("不設：跟原本的 git diff 逐位元組相同", rc == 0 and got == plain, log[-300:])
        rc, got, log = collect("**/*.md\n")
        check("**/*.md：只剩程式碼；改名的檔新舊內容都不送",
              rc == 0 and files(got) == ["src/a.rs", "z.rs"] and got.count(b"\n-") == got.count(b"\n--- "), files(got))
        tail = got.decode().splitlines()[-1]
        check("尾巴寫明排除了哪些檔（改名算新舊兩個）",
              tail.startswith("[excluded] 5 changed files") and '"docs/OLD.md"' in tail and '"docs/sub/說明 一.md"' in tail, tail)
        check("標記不影響行號解析",
              poster.parse_valid_lines(got.decode()) == {
                  k: v for k, v in poster.parse_valid_lines(plain.decode()).items() if k.endswith(".rs")})
        for order in ("**/*.md\n!docs/SPEC.md", "# 註解\n!docs/SPEC.md\n\n  **/*.md  "):
            rc, got, log = collect(order)
            check(f"! 開頭的保留，跟順序無關：{order.split()[0]} 在前",
                  rc == 0 and files(got) == ["docs/SPEC.md", "src/a.rs", "z.rs"] and '"docs/SPEC.md"' not in got.decode()
                  and "::warning::" not in log, (files(got), log[-300:]))
        rc, got, log = collect("LICENSE")
        check("這個 PR 沒改到規則涵蓋的檔：內容跟不設一樣，沒有標記也沒有警告",
              rc == 0 and got == plain and "::warning::" not in log, log[-300:])
        for rules, bad in (("/docs/**", "/docs/**"), ("**/*.md\n!doc/SPEC.md", "doc/SPEC.md")):
            rc, got, log = collect(rules)
            check(f"規則在整個 repo 都對不到檔（多半是寫錯）：警告點名 {bad}",
                  rc == 0 and log.count("::warning::") == 1 and f"exclude-paths 的 {bad} 在" in log, log[-400:])
        rc, got, log = collect("**")
        check("全部排除：diff 是空的（post 段會跳過、不呼叫 API）", rc == 0 and got == b"" and "::notice::" in log, log[-300:])
        # 上限算的是「diff ＋ 標記」：剛好放得下就不截，少 1 byte 就要截，而且截掉的不是標記
        full = collect("**/*.md")[1]
        rc, got, log = collect("**/*.md", limit=len(full))
        check("diff 加標記剛好等於上限：不截斷", rc == 0 and got == full, got.decode()[-300:])
        rc, got, log = collect("**/*.md", limit=len(full) - 1)
        check("少 1 byte：在檔案邊界截斷，兩個標記都在",
              rc == 0 and files(got) == ["src/a.rs"] and f"[truncated] diff exceeded {len(full) - 1} bytes".encode() in got
              and got.rstrip().splitlines()[-1].startswith(b"[excluded]"), got.decode()[-500:])

    print()
    if failures:
        print(f"FAILED: {len(failures)} 項 -> {failures}")
        return 1
    print("ALL TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
