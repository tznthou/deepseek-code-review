# Changelog

本專案所有值得注意的變更都記錄在這個檔案。

格式依循 [Keep a Changelog](https://keepachangelog.com/zh-TW/1.1.0/)，
版本號依循 [語意化版本](https://semver.org/lang/zh-TW/)。

> **關於 `v1` 這個浮動 tag**：`@v1` 會跟著 v1.x.x 移動（同 `actions/checkout@v4` 的慣例），
> 引用它的 repo 不必改任何東西就會拿到修正版。代價是破壞性變更也會自動推播——
> 所以 v1 這條線上的相容性承諾見 README §5，本檔的 `BREAKING` 標記請特別留意。

## [Unreleased]

### Docs

- `exclude-paths` 的說明等 `v1` 移到 `v1.7.0` 之後才補：USAGE「客製」加一節（寫法、跟 `.gitignore` 的差別、
  排除不等於保密、跟 `paths-ignore` 的分工），參數表加一列，「這套不會幫你做的事」那條改掉「目前沒有這個設定」；
  README「省錢的七個開關」後面補一句。

## [1.7.0] - 2026-12-22

> **minor，只加不改**：collect 段多一個選用的 input `exclude-paths`，指定的檔案不送審。
> 引用 `@v1` 的 repo 沒設就跟以前完全一樣。

### Added

- `reusable-ai-review-collect.yml` 新增 input `exclude-paths`：不送審的檔案，一行一個 glob（`**/*.md`），
  `!` 開頭的一律保留、跟順序無關，`#` 開頭是註解。預設留空，沒設的 caller 送出的 diff 逐位元組不變。
  文件多的 PR 大半的 token 花在文件上，還會撞到 `max-diff-bytes`，被截掉的是排在後面的程式碼：
  兩個真實 PR 排除 `**/*.md` 之後，diff 從 398 KB（已截斷）降到 82 KB、從 388 KB 降到 67 KB。
  - 改名的檔新舊兩個路徑都排除：只排除新路徑的話，git 會把舊檔當成刪除，整份舊內容照樣送出去。
  - diff 尾巴加一行 `[excluded]`，寫明少了哪些檔：模型只看得到 diff，不講的話，它會把「文件沒跟著改」當成漏改。
  - 規則在整個 repo 都對不到檔時印警告（例如寫成 `/docs/**`）：git 不會報錯，那些檔會照樣送出去。
  - 全部的檔都被排除時 diff 是空的，post 段照原本的行為跳過、不呼叫 API。
  - USAGE 與 README 的說明等 `v1` 移到含這個 input 的版本之後才補：提早寫的話，照做的 caller 會 startup_failure。

### Docs

- `inline-comments` 的說明等 `v1` 移到 `v1.6.0` 之後才補：USAGE「客製」加一節（怎麼打開、打開之後的行為、
  為什麼預設關），參數表加一列，`min-confidence`／`max-inline` 註明只在 `inline-comments: true` 時有作用，
  規範合併那段補上前提；README §3 的產出欄、省錢開關第 5–6 項、§5「模型亂發留言」那列，§7 疑難排解補一列
  「升到 v1.6.0 之後不再有行內留言」。提早寫的話，`@v1` 還停在 `v1.5.0` 的期間照做的 caller 會 startup_failure。
- 本 repo 的 `04` 改回 `@v1`，並打開 `inline-comments`：行內留言那條路徑只有真 caller 走得到（probe 用假 key，
  停在呼叫 API 那步），本 repo 長期走它。
- 本 repo 規範檔拿掉 R01（第三方 action 釘 SHA）。#51 已經收窄範圍、寫明本 repo 自己的 reusable workflow
  不在此限，#56、#57 的 AI review 仍然把 `04` 引用它的那行（`@v1.6.0`／`@v1`）標成 R01（信心 0.90／0.95），
  兩筆都不成立。同一件事 selftest [18] 本來就在每個 PR 確定性地檢查（第三方 action 釘 40 字元 SHA、行尾註解
  是完整版本號），留著這條只多出誤報。規範編號照檔案順序產生：其餘 10 條文字沒改，編號各往前一號
  （原 R02–R11 → R01–R10）；送出長度 1,251 → 1,044 字元。
- 實測紀錄新增一頁 `experiments/2026-09-30-function-context.md`，索引加一列：把改動所在的整個函式一起送
  （`git diff -W`），在 Qodo PR-Review-Bench 的 100 個修改型 PR 上對照原本上下各 3 行。跑前寫死的判準判
  「分不出來」；拆開來看，功能缺陷抓到的一樣多，位置命中與違反 repo 規則的偏低（前者在有盲標的那輪
  多半不是漏報，後者證據不夠），送出的 prompt token 多 89%。沒有量得到的收益，kit 不加這個選項。
- 實測紀錄第二批：新增五頁（`2026-09-21-flash-3x`、`2026-09-21-three-way-review`、
  `2026-09-25-self-consistency-sim`、`2026-10-01-claim-reach`、`2026-10-01-prompt-hygiene`），索引三列改連頁面、
  10-01 補兩列。原始資料公開在另一個 repo [deepseek-code-review-data](https://github.com/tznthou/deepseek-code-review-data)：
  索引開頭改指過去，既有四頁的「沒公開的部分」改成「原始資料」。五頁的數字照原始輸出與標記檔重算，
  當時的私有筆記有幾處跟原始資料對不上，頁面照重算的寫、各頁註明：例如 flash 那組當時記的「三成輸出解析不了」，
  重放之後有一部分是我們自己解析程式的 code fence bug（`v1.3.0` 修掉的那個，當時以為隔天才第一次踩到），
  「每次都中兩個誤報探針」則是行號比對的產物。
- README 三處說法對回原始紀錄，開頭「實測紀錄」補一句數字以頁面與 §8 為準。步驟 5「改 rubric 的效果大過換模型」
  只寫了加禁區那一半，漏了原版 rubric 下 `deepseek-flash` 也漏報：改成兩個模型都漏報、`v4-pro` 加了專案禁區
  才抓到，註明只有一題且每格只跑一次，列進 §8「未驗證」，§4.7 引用的那句跟著改；原本的「雜訊少了一半」照實寫成
  4 筆變 2 筆、其中 1 筆就是目標缺陷。§4.4 的表只抄了原始評估的行號那一欄，也就是 §4 開頭說會誤導的指標：
  欄名改成「行號落在 diff 內」，補上原始評估的其他依據（拿掉行號後方向不變；註解密度高的 TypeScript／React
  不算在「強」裡），§4 開頭的更新清單加一條。開頭表格 YAML 那列指向 §8，但 §8 沒有這筆，而且只算了 PR #2：
  兩個 PR 都連過去、用同一個標準逐筆寫（PR #2 的 4 筆是 1 筆 bug、1 筆處理方式不一致、1 筆部分成立、
  1 筆不成立；原本漏掉的 PR #3 是 1 筆處理方式不一致、2 筆不成立），建議欄拿掉「目前最好的標的」。
- 「客製 rubric 比換模型有效」還在 USAGE「客製」那節與 reusable post workflow 的 `rubric-path` 說明；
  SETUP-CHECKLIST 的 rubric 那項沒有比較句，但只寫了 v4-pro 那一臂、沒有但書。USAGE 與 SETUP-CHECKLIST 改成
  只寫量到的那一題（USAGE 的標題拿掉比較）；兩處的「不客製只會拿到通用意見」也說多了，改成 repo 自己的前提
  它看不到（`typed-rules` 預設開著，workflow 與 Python 的一般前提本來就會送）。workflow 的說明改成講 rubric
  補的是什麼。`deepseek_review.py` 選預設模型的註解拿掉「行號 4/4 命中」，那是 §4 開頭說會誤導的指標。
  只動說明文字與註解，行為不變。

## [1.6.0] - 2026-09-28

> **minor，但預設行為有變**：AI review 預設只貼一則摘要，不再貼行內留言（新 input `inline-comments`，
> 預設 `false`）。介面只加不減、不會 startup_failure；引用 `@v1` 的 repo 會自動拿到新版，下次跑就只看到摘要。
> 要回到以前的行為，在 `reusable-ai-review-post.yml` 的 caller 加上 `inline-comments: true`（說明見 USAGE）。

### Changed

- ⚠️ **AI review 預設只貼一則摘要，不再貼行內留言**（`reusable-ai-review-post.yml`）。引用 `@v1` 的 repo
  下次跑就會看到這個變化，不必改任何東西，也不會失敗。所有 finding 仍然都在摘要的 Findings 表裡，位置照舊
  由程式用片段比對定好。要回到以前的行為，caller 加 `inline-comments: true`（要等 `v1` 移到含這個 input
  的版本之後才能加，提早加會 startup_failure）。
  原因：這個工具只當粗篩、每一筆都要驗證，行內留言卻會讓每一則讀起來都像待辦；而信心門檻分不太開對錯——
  1.4.0 那次量到，在 0.7 門檻下不成立的 finding 仍有 71% 會被貼成行內留言（成立的是 95%，合成標的）。
  本 repo 真實 PR 上的成立情況見 README §4.8。
  `min-severity`／`min-confidence`／`max-inline` 只在 `inline-comments: true` 時有作用。內建 rubric 仍然寫著
  「0.7 以上貼成行內留言」：rubric 沒改（改 rubric 等於換一份沒量過的 prompt），在預設模式下這句不再照字面發生。

### Added

- `reusable-ai-review-post.yml` 新增 input `inline-comments`（boolean，預設 `false`）；`post_review.py` 新增
  `--no-inline`：不附「未張貼為 inline」段、不查既有留言、不貼行內，定位、門檻與 `--request-changes-on-blocker`
  的判斷照舊。**直接呼叫 `post_review.py` 時預設照舊貼行內**（沒帶 `--no-inline` 的輸出跟之前逐字相同，
  selftest [21] 的 golden 照舊通過）。
- `tools/selftest.py` 從 21 組 162 項增加到 **22 組 171 項**。新增的一組確認 `--no-inline` 時摘要就是
  `review.md` 原文、待貼清單是空的、有規範檔時規範段照附；並把 `gh` 換成紀錄器，實際走到貼文那段，確認
  只呼叫一次 `gh pr review`、沒有任何 `gh api`，blocker 照樣觸發 `--request-changes`（對照組不帶旗標時會
  查既有留言並貼行內）。新測項在改動前的 `post_review.py` 上 8 項失敗、對照組照樣通過。
- 本 repo 的 CI 多一支 `kit-selftest.yml`：每個 PR 與 main 上的每個 commit 都跑 `tools/selftest.py`，
  接著用 ruff 做基本 lint（只選 `E4`／`E7`／`E9`／`F`＝語法錯、未定義名稱、沒用到的 import；`--isolated`
  不讀設定檔，版本釘 `0.16.9`）。這支設為 main 的必要檢查；發版 commit 在 main 上這個 check 不是 success，
  就不移 `v1`。原因：selftest 原本只靠人記得跑，而別的 repo 透過浮動的 `@v1` 接收更新，漏跑放過去的錯
  會直接送到下游。只在本 repo 跑（複製路線把它帶走也不會在對方 repo 觸發）；kit 本身的行為沒有變。

### Docs

- `repo-rules-path` 的說明等 `v1` 移到 `v1.5.0` 之後才補：USAGE「客製」加一節（格式、送出什麼、
  失敗隔離、合併、冪等的已知語意、`AGENTS.md` 為什麼不建議直接指過去），參數表加一列；README §2 步驟 5
  與 §5「第三個方向」補上這個選項；rules-loop 實驗頁的「因此改了什麼」從「kit 目前沒改」改成
  `v1.5.0` 起的做法。提早寫的話，`@v1` 還停在 `v1.4.1` 的期間照做的 caller 會 startup_failure。
- README §7 疑難排解「caller 新傳一個 secret」那列擴成「secret 或 input」，並更正最後一句：原本寫
  「或把 caller 的 `kit-ref` 釘到含該 secret 的版本」，但 `kit-ref` 只決定執行時 checkout 哪一版腳本，
  認不認得這個 secret 或 input 看的是 `uses:` 那一版，要釘的是 `uses:`（`kit-ref` 一起）。
- 本 repo 的 `04` 開了 `repo-rules-path`（`.github/review-rules.md`，本 repo 自己的規範 11 條），
  長期 dogfood 這個功能；README §1 檔案總覽補上這個檔。
- 更正 `v1.5.0` 程式註解裡「規範那次吃得到 context caching」的說法：到 diff 為止的前綴確實跟一般那次
  逐字相同，但 PR 套到補充規則（`typed-rules`）時，一般那次在 diff 後面多接了補充規則，兩次呼叫從那裡
  分岔，規範那次只命中 system prompt 那段（2026-09-28 本 repo 真跑 4 次，都只命中 1,536 個 prompt
  token）；沒套到的 PR 則幾乎整段命中（1 次，3,074 個裡 2,432）。原因另外用控制長度與前綴結構的
  實驗（2×2，每格 2 次，結果全部一致）確認過：跟 prompt 長度無關，也不是兩次呼叫隔得太近（分岔時
  隔 15 秒也一樣）。其中一次的
  API 費用：一般那次約 $0.012、規範那次約 $0.010（尖峰價）。改的是 workflow 與 `deepseek_review.py`
  的註解，行為沒變。
- README §7 那列「`kit-ref` 一起」與「光改 `kit-ref` 救不了」寫清楚各自的角色：釘 `uses:` 才是解法，
  `kit-ref` 是照慣例一起設（這個 PR 的 AI review 把兩句讀成互相矛盾）。
- 本 repo 規範檔的 R01（外部 action 釘 SHA）收窄成「第三方 action（`uses:` 指到別的 repo）」，並寫明
  本 repo 自己的 reusable workflow 用 tag 引用是刻意的、不在此限。#49 的 AI review 把原本的寫法套到
  `uses: …/reusable-ai-review-post.yml@v1.5.0`（那個 PR 的 diff 正好帶著新加的規範檔）；發版驗證期間
  `04` 暫釘 `@v1.x.y`、再改回 `@v1` 的 PR 都會帶到這行（v1.5.0 的 #49／#50）。範圍現在跟 selftest [18]
  一致（它本來就只檢查 action），其他 10 條不變。

## [1.5.0] - 2026-09-28

> **minor**：新增一個 opt-in 的 input（`repo-rules-path`），介面只加不減。沒設的 caller 不用改任何東西，
> 行為也不變（`tools/fixtures/` 的 golden 由 v1.4.1 產生，逐字比對）。引用 `@v1` 的 repo 會自動拿到新版；
> 要用新功能，在 `reusable-ai-review-post.yml` 的 caller 加上 `repo-rules-path`（說明見 USAGE「客製」一節）。

### Added

- **repo 規範檔另外用一次呼叫（opt-in）**：`reusable-ai-review-post.yml` 新增 `repo-rules-path`。
  設了之後每個 PR 多一次 DeepSeek 呼叫：一般 review 完全不動，另外一次把規範接在 diff 後面，
  只留標了規範編號（`[R03]`）的 finding，跟一般 review 合併貼出。沒設的 caller 行為不變。
  - 依據：2026-09-26 在 Qodo PR-Review-Bench 上量過（[實測紀錄](experiments/2026-09-26-rules-loop.md)）。
    整份規範放進同一次呼叫，功能缺陷的 recall 會掉；分開呼叫、程式只留標了編號的，規則類多抓、
    功能缺陷不變。那組違規是刻意注入的，真實 repo 的違規少很多，那個準度帶不走。
  - 規範區塊的呈現逐字沿用那次實驗量過的版本：Qodo 8 個 repo 的規範寫成下面的格式後，送出去的
    區塊跟實驗逐字相同。
  - 格式：第 0 欄的 `- `（或 `* `）各算一條，在 `## ` 節裡的帶節標題當分組；沒有條目的 `## ` 節
    整節算一條；其他散文不送。0 條或超過 99 條就跳過並印 warning。
  - ⚠️ 規範檔的條目會送給 DeepSeek，同樣在禁用詞掃描的範圍內。檔案取自 default branch，
    不是 PR 的 head。
  - 規範那次失敗不擋一般 review，摘要會註明。它的最壞耗時壓在約 6 分鐘內：用預設參數，
    最壞要 20 分鐘，會吃光 job 的額度，連一般 review 都貼不出來。
  - 規範那次的 finding 落在一般 finding 的同檔 ±3 行內，兩則併成一則留言；只有過得了行內門檻的
    才會貼或併，其餘列在摘要。
  - 已知語意：冪等照舊只看 `(path, line)`。第二次 push 時，規範 finding 若落在上一輪留過言的那一行，
    只會出現在摘要。

### Changed

- `tools/selftest.py` 從 18 組 100 項增加到 **21 組 162 項**。新增的三組涵蓋規範檔的切條目與逐字渲染、
  規範編號過濾，以及 post 的兩件事：沒設規範檔時輸出逐字不變（`tools/fixtures/` 的 golden 是用改動前的
  v1.4.1 產生的），有設時的合併與摘要。

### Docs

- `post_review.py` 貼摘要那段的註解還寫著「冪等：編輯自己上一則」。#40 只修了開頭的 docstring，
  這裡跟著改：摘要每次執行都新建一則 review，冪等只做在 inline comment。
- USAGE「這套不會幫你做的事」補一條：collect 的 `paths-ignore` 只決定跑不跑。PR 裡只要有一個檔案
  不在忽略清單內，整個 PR 照樣觸發，送出去的也是整份 diff（被忽略的檔案也在裡面）；目前沒有
  「送出前排除某些路徑」的設定。這條是實際導入一個外部 repo 時記下的：那次為了「純文件 PR 不要跑」
  加了 `paths-ignore`，混合 PR 的文件部分照樣會送出去，USAGE 卻沒有講。
- 1.4.0 那句「看不到改善就改回來」結案：**保留 v1.4.0**。這句照字面做不到——要在真實 PR 上分出
  合成標的量到的差距，新舊兩版各要約 190 筆不成立的 finding，而舊版在正式環境不會再跑。
  改在 Qodo PR-Review-Bench 的 100 個修改型 PR 上，把 v1.4.0 跟前一版 rubric 各跑兩輪、
  混在同一批盲標。改回的條件跑前寫死，兩條都沒成立：行內留言那層（信心 ≥ 0.7）前一版只多抓
  8 則功能缺陷（門檻 10 則）；位置命中第一輪前一版高、第二輪打平，不是兩輪都贏。
  信心 ≥ 0.6 那層兩版一樣多，v1.4.0 的差別是把一部分真問題改列在摘要表。
  真實 PR 上的誤報沒有量到。
  - 新增一頁 `experiments/2026-09-28-v140-exit.md`，索引加一列。
  - README §4.7 那句「真實 PR 上的效果還在量」改成指向這頁。
- 新增 `experiments/`：實測紀錄的公開索引。實驗的原始資料一直放在不進 repo 的私有目錄，
  README §9 說這個 repo 值得看的是實測紀錄，但 09-25 起方法最硬的兩組只有我們自己看得到。
  索引列了 13 組實驗：已經寫在 README／CHANGELOG 的只寫結論、連過去，數字不重抄；另外寫了
  兩頁新的——修改型 PR 的 recall 基準線（Qodo PR-Review-Bench），以及把 repo 規範放進 prompt 的得失。
- README 開頭「這個 kit 對自己做過的兩件事」改成「實測紀錄」，補上上面那兩組，數字都帶分母與條件；
  §1 檔案總覽加上 `experiments/`。
- README §2 步驟 5 補一條：整份規範檔放進同一次呼叫，功能缺陷的 recall 會掉（盲標量過），
  只挑幾條的代價沒量過。
- USAGE「第 2 步」與 README §7 的「強制 action 釘 SHA 的 repo 目前不能用」改寫成 `v1.4.1` 起可以用。
  2026-09-26 在測試 repo 開著這個政策實測：collect、code-review、post 都跑到最後；同一個設定下，
  還停在 `v1.4.0` 的 caller 照樣被擋。沒實測到的也寫明了：測試 repo 沒有依賴清單，dependency review
  那個 job 是跳過的，而跳過的 job 不會被這個政策檢查。AI agent 安裝程序的前提檢查同步放寬
  （`sha_pinning_required` 是 `true` 也可以）。
- README 開頭「它在什麼標的上有用」的 ⛔ 那列標錯了標的。「Markdown／文件（27 檔）」底下的
  「16 筆只有 1 筆成立、註解密度 51.7%」出自一個 TypeScript／React PR（27 檔裡 14 個 TS/TSX、
  9 個文件），§4.7 寫的也是「TypeScript + React 專案的 PR」，51.7% 是排除文件後算的。
  這列改掛回「TypeScript／React，註解密度高」；markdown 那列換成真正的純文件 PR（§8 的 PR #1、
  §4.8 的 #24）。§9 那句「markdown 標的上 16 筆只有 1 筆成立」同步改。
- 同一段開頭那句「命中率由標的型態決定，不是由模型決定」改成「模型用 `deepseek-v4-pro` 的前提下，
  命中率主要看標的：型態，以及作者有沒有把決策理由寫在 code 旁邊」。改標之後表上有兩列
  TS/React、結論相反，原句跟表格對不上；而且那 16 筆裡有 10 筆是 flash 報的（0 筆成立），
  同一列本身就混了兩個模型。
- 標題下那句「便宜的先跑，貴的才跑」改寫：`01` 與 `03` 都在 PR 開啟／更新時直接觸發、同時跑，
  `04` 只看 `03` 的結果，AI review 不會等 linter，也不看它過沒過。實際的分工是 linter/SAST
  當合併關卡（§2 步驟 6），AI review 只給意見（§6）。

## [1.4.1] - 2026-09-26

> **patch**：kit 內部的 action 改釘 commit SHA，外加兩個 reusable 小修。reusable workflow 的介面沒動，
> caller 不用改任何東西，引用 `@v1` 的 repo 會自動拿到新版。
> 唯一要留意的是 Actions 政策設成 `selected` 的 repo：允許清單照 USAGE 寫 `@*` 的不受影響（`@*` 也配得到
> SHA 引用，2026-09-24 實測過）；如果寫死了 tag（例如 `reviewdog/action-setup@v1`），這一版起 kit 內部
> 改用 SHA 引用，會對不上而被擋，要改成 `@*`。

### Changed

- **workflow 裡的外部 action 全部改釘 commit SHA**（37 處：reusable workflow 內部 19 處、本 repo 自己的
  `01`／`02`／`05`／`eval-filter` 18 處）。開了「強制 action 釘 SHA」（Settings → Actions → General，
  API 欄位 `sha_pinning_required`）的 repo，之後就能用引用路線：2026-09-24 實測，這個政策擋的是
  kit 裡面的 tag 引用，caller 自己怎麼釘 kit 都沒用。複製路線的範本（`01`、`02`）也一起釘了。
  - 釘的是原本那個 tag 當下指向的 commit，action 本身的 code 一行都沒變。action 執行時才下載的東西
    （`reviewdog_version: latest` 的 binary、trivy 的漏洞資料庫、CodeQL bundle）本來就不受 SHA 控制，
    這點跟以前一樣。
  - 註解寫完整版本號並放在行尾（`# v7.0.1`）。Dependabot 換 SHA 時，是在註解裡找舊的完整版本字串換掉：
    只寫 `# v7`、或版本號後面還接著別的字，註解都不會跟著更新。
  - 新增 `.github/dependabot.yml`：github-actions 每週檢查一次，所有更新併成一個 PR。
  - 代價：以前 `@v7` 會自動拿到 action 的修正版，現在要走 Dependabot PR → merge → kit 發版，
    引用 `@v1` 的 repo 才拿得到。
- `tools/selftest.py` 從 17 組 96 項增加到 **18 組 100 項**。新增的那一組確認 workflow 裡的外部 action
  全部釘了 SHA、註解是完整版本號，而且 `run:` 裡沒有直接內插 input。釘 SHA 這件事被改壞時，本 repo
  的 CI 照樣全綠（本 repo 沒開那個政策，`03`／`04` 又跑已發布的 `@v1`），只有這裡擋得到。

### Fixed

- `reusable-ai-review-post.yml` 的 concurrency group 連 head repo 一起放。原本只用 branch 名，
  來自不同 repo（fork）的同名 branch（`main`、`patch-1` 這類）會落在同一個 group，後到的 run 會取消
  先到的，先到的那個 PR 就拿不到 review。這是看 code 發現的，沒有實際遇到。
- caller 傳進來的 6 個 input 改走 `env:`，不再直接內插進 `run:`：`reusable-ai-review-post.yml` 的
  `min-severity`、`min-confidence`、`max-inline`，以及 `reusable-static-review.yml` 的
  `lint-errorformat`、`lint-name`、`fail-level`。`'${{ … }}'` 是先展開才交給 shell，值裡有單引號就會
  提前結束引號。這些值由 caller 自己的 workflow 檔決定，不是外部 PR 作者控制的，所以這是一致性修正、
  不是注入漏洞；同一支檔案的其他 input 本來就走 env。

### Docs

- 釘版本的說明補上 `kit-ref`。`reusable-ai-review-post.yml` 與 `reusable-codeql.yml` 會用 `kit-ref`
  （預設 `v1`）另外 checkout kit 的腳本、內建 rubric 與 CodeQL 設定，所以只把 `uses:` 改成
  `@vX.Y.Z` 或 SHA，同一個 run 會兩層跑不同版本——README §8 早就記過這個實例，但給使用者看的
  釘版本說明一直只講改 `uses:`。
  - 補上的地方：`USAGE.md` 釘版本那一段（附範例）與兩張參數表（原本都沒列 `kit-ref`）、
    README §5「上游可以隨時換掉你跑的 code」、1.4.0 的升級說明（本檔與 Release）。
  - `v1.4.0` 的 tag 訊息同樣只寫了改 `uses:`，但不重打：tag 是不可變的（README §5 的承諾），
    以本檔為準。
- `SETUP-CHECKLIST.md` 的「（可選）建立 environment `ai-review`」改成整項跳過。它叫人把 `04` 的
  `# environment: ai-review` 取消註解，但那一行在 1.0.2 把 `04` 改成呼叫 reusable workflow 時就刪了，
  而呼叫 reusable 的 job 不能設 `environment:`（actionlint 會報 `"environment" is not available`）。
  `04` 開頭的註解一直寫著這件事，checklist 沒跟上。
- `SETUP-CHECKLIST.md` 標位置的方式從行號改成那一行的內容。原本 6 處行號有 4 處指錯：`04:19`
  兩處（實際在第 29 行）、`01-static-review.yml:48`（實際在第 50 行），以及上一條的 `04:31`
  （那一行已經不存在）。這份文件的行號在 1.0.0 之前就修過一次，改標內容之後，workflow 加減幾行
  也不會跑掉。
- `tools/eval/build_eval_set.py` 的註解更正：只取 AACR-Bench 的 Diff Level，理由從「只有這 47.4%
  在能力範圍內」改成「減少干擾變因」。`context` 欄位標的是寫那則 comment 需要多少上下文，不是只看
  diff 的能力上限：論文 Table 4 裡，DeepSeek-V3.2 不給上下文時，File／Repo Level 的問題仍各找得到
  三成多。
- `.github/scripts/post_review.py` 開頭 docstring 的「冪等」那條，把摘要的貼法寫錯了：寫的是
  `gh pr comment --edit-last --create-if-none`（每次編輯同一則留言），實際呼叫的是
  `gh pr review --comment`，每次執行都新建一則 review。冪等只做在 inline comment：同一個
  `(path, line)` 已經有帶 `<!-- deepseek-review -->` 標記的留言就不重貼。

## [1.4.0] - 2026-09-24

> **minor**：內建 rubric 的行為變更（見下面的 Changed），介面沒動，caller 不用改任何東西。
> 引用 `@v1` 的 repo 會自動拿到新版。想先觀察再升級，要**兩處一起**釘在 `v1.3.1`：
> `uses:` 改成 `@v1.3.1`，而且 `reusable-ai-review-post.yml`（以及 `reusable-codeql.yml`）
> 要傳 `kit-ref: v1.3.1`。只改 `uses:` 的話，rubric 會照樣從 `kit-ref` 的預設值 `v1`
> checkout，拿到的還是新版。（這段發版時只寫了改 `uses:`，2026-09-24 更正，見 `[1.4.1]`。）

### Changed

- **`prompts/review-rubric.md`：confidence 從「過濾門檻」改成「排序訊號」**（行為變更）。
  - 拿掉「低於 0.6 的 finding 請直接省略」和「不要用『可能』『或許』模糊帶過」。改成告訴模型
    這個數字拿來做什麼：0.7 以上貼成行內留言，低於 0.7 只列在摘要表；不確定的也照樣列出來，
    給低分就好。最高原則第 2 條的標題也從「不確定就不要報」改成「不要把推測寫成實測結論」，
    條文內容不變。
  - 依據：2026-09-24 做了一輪固定預算的迭代實驗，每輪決定保留或丟棄，而且只改 rubric。
    - 評估標的是三個合成標的：兩個埋了缺陷的標的，加上一個專門誘發「報已經做了的事」的探針。
    - 用 `deepseek-v4-pro`，每種寫法合計跑 30 次（三個標的各 10 次）。每一筆 finding
      都在看不到信心值的情況下標對錯。
    - 用信心值區分成立與不成立的 AUC，從 0.825 升到 0.876。
    - 在 0.7 門檻下，不成立的 finding 被貼成行內留言的比例從 83% 降到 71%；成立的從 97% 變成 95%。
  - ⚠️ 勝幅剛好壓在事先寫死的門檻（+0.05）上。把「部分成立」算成不成立時是 +0.052，
    算成成立時是 +0.040。評估標的全是合成的，還沒在真實 PR 上量過。接下來每個 PR 的 finding
    都會逐筆記錄信心值和對錯，看不到改善就改回來。
  - 同一輪還試了另一種改法，結果比原版更差，所以沒採用：替 confidence 定錨，依「實際確認過什麼」
    分成三級，AUC 掉到 0.773（只跑了 15 次）。中間那一級變成安全區，成立的和不成立的都擠進去。
    這又是一次「要求模型照規則自評」比原版還差的例子，跟 README §4.7 的結論方向一致。
  - 摘要表會變長：原本不到 0.6 就被省略的 finding，現在會以低分列進摘要表。
    同一批標的上，finding 總數多了 13%。
  - 如果你改了 `min-confidence`，內建 rubric 裡寫的 0.7 不會跟著變。
- `tools/selftest.py` 從 16 組 93 項增加到 **17 組 96 項**。新增的那一組確認 rubric 告訴模型的門檻，
  跟 reusable workflow 和 `post_review.py` 的 `min-confidence` 預設值一致。同一個數字寫在三個地方，
  改一處漏一處的話，rubric 會對模型講錯而沒有人發現。

### Docs

- README §8：CodeQL 其餘 27 筆（`py/path-injection` 25、`py/full-ssrf` 2）分流完畢，
  **0 筆成立、全部以 won't fix dismiss**。source 全是 argv 或環境變數，每個執行情境裡
  設值的都是本來就有同等權限的一方；不受信任的資料（artifact、模型輸出）只被讀，
  不拿來組路徑或 URL。原本那句「27 筆的汙染源是 workflow 寫死的 argv」說過頭了——
  驗過的只有 `04` 側 13 筆，`tools/` 的 14 筆根本不是由寫死的 workflow 呼叫的，已改寫。
- README §4.8 的 09-22 dogfood 紀錄更正：原寫「四次、4 筆 finding」，實為**三個 PR、
  五次 run、7 筆 finding**——#21 的第二、三次 run 被當成了同一次，兩次各 3 筆、內容
  完全不同。漏記的 3 筆補驗後同樣不成立，「0 筆成立」不變。1.3.1 那條把這段的位置
  寫成 README §8，實際在 §4.8。
- 那段原本插在 §4.8「對照組」的敘事中間，害後面那句「第 1 筆特別值得一提」看起來
  在講 09-22 那批；移到 §4.8 尾端。段內「見上面『行號由程式算』那節」改指 §8 的那條。
- 補上 `v1.3.0` 到 `v1.3.1`（#23–#28）的 dogfood：七次 run、2 筆 finding、1 筆成立。
  成立的是編輯時被吃掉的一個空格（`ROOT =pathlib`），原本預期是誤報。
- `SETUP-CHECKLIST.md` §9 的 selftest 那一行：括號列的是測項涵蓋範圍，但 #20 之後的
  三次更新（#22、#21、#27）都只改了組數與項數，#21 的禁用詞掃描、#27 的『』 片段挖取
  沒補進去；#20 寫的括號本身也沒明確涵蓋另外四組。補齊六組後，16 組在括號裡都有對應。
- workflow 數量有兩處還停在初版的 5 個：`SETUP-CHECKLIST.md` §9 的已驗證清單，以及
  `github-pr-cicd-code-review-research.md` 頭部的配套實作說明（同一句的腳本數也還是
  當時的 2 支）。改成現況：10 個 workflow、`.github/scripts/` 下 3 支腳本；§9 那條的
  驗證方式也從「可被解析」改成本機實際在跑的 `actionlint`。
- `USAGE.md` 開頭加上「給 AI agent 的安裝程序」：使用者可以把這份文件交給自己 repo 裡的
  coding agent，讓它照著裝。內容包括前提檢查、要裝哪幾支、每一步怎麼驗證、哪幾步要停下來
  交給人（API key 不經過 agent，也不貼進對話），以及裝好之後的樣子。踩坑的部分直接引用原本的
  「四個最容易踩的坑」，不另寫一份。開頭要求 agent 用 `curl` 讀原文，因為 WebFetch 這類
  工具回傳的是摘要，YAML 會被改寫。
- `USAGE.md` 補上三件原本沒寫的事：
  - 只有開 PR 才會觸發。
  - `code-review.yml` 裡的 dependency review 與 CodeQL，在 private repo 上只有「組織帳號、
    而且開了 GitHub Code Security」才能用，個人帳號的 private repo 不能用（附上 GitHub 文件連結）。
  - bot 開的 PR 一樣會觸發，大 PR 也只審前 400 KB。
- `USAGE.md` 的 `code-review.yml` 範例註解寫的是「三個最容易踩的坑」的第 4 點，但那一節從
  USAGE 第一版（`d3dcaec`）開始就是四個。
- `USAGE.md` 的「第 2 步」補上 Actions 政策（Settings → Actions → General）：2026-09-24 在測試 repo
  切換四組設定實測。這是在外部 repo 實際導入時，驗收的 AI 提出、之前一直沒測的坑。
  - 「只允許自己帳號的 action」：kit 裡面用到的 `actions/checkout` 等會被擋，每一支都 `startup_failure`，
    連 collect 也是，post 根本不會被觸發。
  - `selected` 模式要允許的清單已列出。其中 `aquasecurity/setup-trivy` 是 `trivy-action` 內部引用的，
    照 workflow 裡的 `uses:` 抄一定會漏；「把 kit 本身加進清單」那條我們測不到，文件裡寫明了。
  - **強制 action 釘 SHA 的 repo 目前不能用引用路線**：kit 內部的 action 是用 tag 引用的，caller 把 `@v1`
    換成 SHA 也沒用。
  - AI agent 的安裝程序多了一項前提檢查（`gh api 'repos/{owner}/{repo}/actions/permissions'`）。
- `USAGE.md`「四個最容易踩的坑」第 4 點原本說這種失敗「特別難查」，但網頁上那個 run 頁面的
  Annotations 一直都寫著原因（回頭抓了三個歷史 run 都有）。已改成指向 Annotations，並補上怎麼跟
  Actions 政策區分：CLI 上的訊息一模一樣。README §7 疑難排解同步加了兩列。
- `USAGE.md` 釘版本的範例更新到 `@v1.4.0`。

## [1.3.1] - 2026-09-23

### Security

- `locate.py` 從 evidence／body 挖『』引號內容的 regex（`『(.+?)』`，`re.S`）遇到沒有收尾的
  『 會退化成**平方時間**：每個 『 都各自往後掃到字串尾。輸入是模型輸出，PR 的 diff
  可以透過 prompt injection 左右它，而它跑在 `04`（帶 secret 的那一側）。
  實測 64K 字元 5.4 秒、128K 字元 21.7 秒。
  - **實際風險低**：模型輸出上限是 8192 token（reusable 沒有開放調整）。以本機實測外推
    （runner 抓慢 3 倍、兩支 script 各跑一次），要撞到 job 的 20 分鐘 timeout 得塞進
    約 39 萬字元。不會外洩任何東西，最壞是拖慢那一個 PR 的 review。
  - 改成 `str.find` 手寫迴圈，結果與原 regex 逐筆相同（隨機 30 萬筆加 13 個邊界比對），
    時間變線性（128K 字元：21.7 秒 → 0.04 毫秒）。
  - 這筆是 CodeQL `py/polynomial-redos` 報的。同一批另外三筆（`deepseek_review.py:145`、
    `locate.py:57`、`post_review.py:68`）實測線性，已標為 false positive——保護來自
    `re.M` 與 `splitlines()`，同一個 regex 拿掉這層就是平方。

### Changed

- `tools/selftest.py` 從 15 組 86 項增加到 **16 組 93 項**：新增一組釘住上面那筆修正。
  前五項驗結果沒變（巢狀、緊接的 』、跨行、沒有收尾），**修改前後都必須通過**；
  後兩項是 64K 字元的時間探針，修改前各跑 5.4 秒而 FAIL。第二種形狀（唯一的 』 在
  最前面）擋的是「先查字串裡有沒有 』 再跑 regex」這種不完整的修法。

### Docs

- README §8 補上「零告警」的現況：#19 打開 local threat model 之後，本 repo 自己從
  0 筆變 31 筆，PR 上的 CodeQL check 照樣是綠的，一天半沒有人發現。記下 4 筆 ReDoS
  的分流結果，以及其餘 27 筆尚未逐筆處理。
- README §7 新增一列：**caller 新傳一個 secret、merge 進 default branch 之後 `04`
  變成 `startup_failure`**。原因是 caller 引用 `@v1`，而那個 secret 是還沒發版的
  reusable 才認識的。這個失敗在 PR 上驗不到——`04` 由 `workflow_run` 觸發、跑的是
  **default branch** 的 caller，merge 前那還是舊的，所以它只在「merge 後、發版前」
  這段窗口炸。本 repo 自己在 `v1.3.0` 發版前踩過，窗口大約兩分鐘。
  正確順序是**先發版、再讓 caller 傳新 secret**。
- README §8 補上 2026-09-22 的四次 dogfood：**4 筆 finding、0 筆成立**，
  三筆的失效模式各不相同（假設的輸入情境不存在、報「已經做了的事」、
  技術斷言與當天的實測直接矛盾）。已註明這批數字不推翻也不強化既有結論——
  標的以文件與測試為主、`n=4` 太小，放進來是因為失效模式比成立率有資訊量。
- `USAGE.md` 釘版本的範例更新到 `@v1.3.1`。

## [1.3.0] - 2026-09-22

### Added

- **送出前的禁用詞掃描**（`REVIEW_BLOCKED_TERMS`，選填 secret）。這套工具每次跑都會把
  diff、PR 標題、rubric 送到 DeepSeek 的 API，而 DeepSeek 的隱私政策明寫會用使用者輸入
  訓練模型。設了這個 secret 之後，送出前會做一次大小寫不敏感的子字串比對，
  **命中就拒送、不呼叫 API**（新增離開碼 `3`）。
  - 判準不是「repo 是 public 還是 private」，是「**這個字串終將公開，還是永遠不該公開**」。
    前者送出去只是提前，後者的損失不隨時間衰減。
  - 清單走 secret 不走設定檔——把要保護的字串 commit 進 repo 是自相矛盾的。
    命中時的錯誤訊息**只給條號不給內容**，因為 CI log 是公開的。
  - 空行與 `#` 註解會略過；**少於 3 個字元的詞會被忽略並印 warning**。
    這兩條不是便利功能：空字串是 `in` 任何字串都成立的，沒濾掉會讓整條 pipeline
    變成永遠拒送，而那個故障看起來像「掃描很嚴格」。過短的詞還有第二個問題——
    **Actions 會把 secret 的值在 log 裡遮成 `***`，包括它出現在別的字當中的時候**；
    2026-09-22 實測放一條兩字元的 `ab`，整份 log 的 `reusable` 都變成 `reus***le`。
  - ⚠️ 邊界：確定性字串比對，攔不住換句話說的同一件事，也攔不住沒列進清單的東西。
    未設這個 secret 時完全不掃，行為與加這個功能之前一致。
  - `reusable-ai-review-post.yml` 新增同名的選填 secret；本 repo 自己的 `04` caller
    也接上去（沒設值＝空字串＝不掃）——教別人用的路徑自己不跑，正是靜默分岔的來源。

### Fixed

- **`extract_json` 不再把 finding 內容裡的 code fence 當成整份回應的外包裝。**
  2026-09-22 真實事故：模型在 finding 的 `body` 裡寫 markdown code fence 給修正建議
  （下面這段用四個反引號包住，因為它自己就含有三個反引號的 fence）：

  ````
  "body": "建議修正為：\n```yaml\nFOO: ${{ secrets.FOO }}\n```"
  ````

  而舊的順序是「**先剝 fence 再 `json.loads`**」，剝的方式又是 `re.search` 一個
  非貪婪 pattern——它會抓到整份回應裡**任何一段** fence，包括上面那一段。於是
  一份**完整且合法**的 JSON 被換成那段 YAML，`find("{")`／`rfind("}")` 再從裡面
  切出 `{{ secrets.FOO }}`，最後報 `Expecting property name ... line 1 column 2`。
  症狀指向「模型吐了畸形 JSON」，真因是我們自己把它剝壞了。
  - 改成先試整份（本來就有 `response_format: json_object`，這條該最先中），
    失敗才剝 fence，而且 fence 必須包住**整個** text（`^...$` 錨定）才剝。
  - ⚠️ **AI review 給修正建議時本來就會寫 code fence**，所以這不是罕見輸入。
    `v1.0.0` 起就存在，那天是第一次真的踩到——整個 review 解析失敗、exit 2、
    PR 上一則留言都沒有。
  - 這條也擋住了上一版修正的生效：`incomplete_json_error` 在它後面，內容被剝壞
    之後根本走不到。修掉 fence 之後，同一份真實回應才正確報出「JSON 在字串中途結束」。
- **`extract_json` 不再讓「內容不完整」偽裝成「格式錯誤」。** 第二層 fallback 用
  `text.rfind("}")` 找結尾，內容被切斷時它抓到的是**中途某一筆的收尾 `}`**，
  切出來的片段必然語法錯誤，於是 `JSONDecodeError` 指向片段裡的奇怪位置
  （實例：`Expecting ',' delimiter: line 1 column 92`）——讀起來像模型吐了畸形
  JSON，真因卻是少了尾巴。現在先掃一遍括號與字串狀態，講明「JSON 在中途結束
  （還有 N 層括號沒有收尾）」或「JSON 在字串中途結束」。有 `{` 卻連一個 `}`
  都沒有的情況，原本報「回應中找不到 JSON 物件」，也一併改成報不完整。
  ⚠️ 與 `v1.2.2` 修的截斷偵測是**不同路徑**：那條看 `finish_reason == "length"`，
  是 API 自己說了它截斷；這條處理的是 finish_reason 正常、content 卻真的不完整。
  括號平衡但語法錯（`{"a": }`）與收尾多過開頭（`{"a": 1}}`）仍然報格式錯誤，
  不會被講成不完整——兩者都有測項釘著。
- **解析失敗時印的原始輸出改成頭尾都印、並標明總長度**（原本只印 `content[:2000]`）。
  內容不完整時斷點在尾巴，印開頭正好把唯一有診斷價值的地方切掉，而且看不出總長度
  ——「被切斷」和「模型從頭就亂吐」在 log 上長得一模一樣。

### Changed

- `tools/selftest.py` 從 12 組 49 項增加到 **15 組 86 項**：
  - 新增兩組，涵蓋不完整偵測與診斷輸出（含「括號平衡但語法錯」「收尾多過開頭」
    兩個誤報探針，以及字串內含括號、跳脫引號這些不可誤判的護欄）。
  - `[13]` 組再補 7 項，涵蓋 code fence 那條修正：兩項驗「`body` 含 fence 的合法
    JSON 解析得出來且內容沒被剝壞」，四項是 never-break 護欄（純 JSON、整份被
    fence 包住、前後綴雜訊、雜訊加 fence）——這四項**在修改前後都必須通過**，
    否則只證明了新行為出現，沒證明舊能力還在。
  - 新增一組涵蓋禁用詞掃描（含「清單只有空行」「詞太短」兩個防止靜默擋一切的探針，
    以及一條專門釘住「回傳值不可以帶出禁用詞本身」的斷言）。
  - README badge 與 `SETUP-CHECKLIST.md` §9 一併更新——後兩處先前分別停在 `49`
    與 `9 項`，是發版時漏掃的。
- `review-local.sh` 檔頭不再教 `export DEEPSEEK_API_KEY=sk-xxxx`：那會把金鑰明文留在
  shell history 裡，而 history 不會過期也沒有人在看守。改為提示 `read -rs` 或 macOS
  Keychain 的取法，並說明這支腳本只從環境變數讀、不吃命令列參數（後者會出現在 `ps`）。

- `codeql-config.yml` 加上 `threat-models: local`。**預設的 threat model 只把「遠端」
  輸入當汙染源**，命令列參數、環境變數、檔案系統屬於 local source——所以
  `sys.argv` 流進 `subprocess.run(..., shell=True)` 這種本機工具的 command injection，
  預設設定下**不會被報出來**。實測（刻意寫壞的 104 行 Python）：預設 4 筆告警，
  加上這個設定變 7 筆，多出來的三筆全是需要追資料流的
  （`py/command-line-injection`、`py/partial-ssrf`、`py/path-injection`）。
  複製這份設定的 repo 若掃的是 CLI 工具或 CI 腳本，這個設定通常才是你要的。

### Docs

- `USAGE.md` 釘版本的範例更新到 `@v1.3.0`。⚠️ 這個位置漏掃過一次——`v1.2.2` 發版時
  它還停在 `@v1.2.1`，是事後盤點才撈到的。版本號散落處見 README §5。
- README §8 補上「本 repo 零告警」那句的前提，以及查 PR alert 要用
  `refs/pull/<n>/merge` 而不是 `refs/heads/<branch>`。

## [1.2.2] - 2026-09-21

### Fixed

- `review-local.sh` 沒有傳 `--rules-dir`，本機跑**永遠不會套用** `prompts/rules/*.md`。
  CI 走 reusable workflow 時 `typed-rules` 預設開啟，所以同一份 diff 在本機與 CI
  會得到不一樣的結果，而兩邊都不會提示。
- 模型輸出被 `max_tokens` 砍斷時，錯誤訊息是「回應中找不到 JSON 物件」——
  JSON 格式其實完全正確，只是少了尾巴。症狀指向格式、真因是長度，而 token 費用照算。
  現在會直接說明是截斷，並區分兩種成因（額度不足 vs thinking 吃光額度）。
- 截斷提示的分流條件從「`content` 空不空」改成「thinking 開著沒」。
  thinking 開著時就算已經有部分輸出，首要嫌疑仍然是 reasoning 吃掉額度
  （2026-09-19 實測：`--max-tokens` 給到 32768 仍被截斷，reasoning 自己用掉 31408），
  舊的分流會在這種情況下叫使用者去調一個沒用的參數。
  **這筆是 kit 自己的 review 在 PR #17 報出來的**（3 筆裡唯一完全成立的一筆）。
- `truncation_error` 接受 `content` 為 `None`——OpenAI 相容回應的 `content` 可能是 null，
  偵測本身不應該先崩掉。
- `deepseek_review.py` 檔頭 docstring 寫著 `DEEPSEEK_MODEL` 預設 `deepseek-flash`，
  實際預設是 `deepseek-v4-pro`。

### Added

- `review-local.sh` 支援 `MAX_TOKENS` 環境變數。截斷訊息會要求使用者調高額度，
  本機入口就必須真的調得動。
- README §9「為什麼會有這個 repo」。
- `tools/selftest.py` 新增兩組測試（37 → 49 項）：截斷偵測的四種情境，
  以及本機入口與 CI 的參數對齊檢查。

## [1.2.1] - 2026-09-21

### Fixed

- 把 `reusable-ai-review-post.yml` 的 `filter-findings` input 加回成 no-op。
  v1.2.0 移除它是**掛在 minor 版號上的破壞性變更**，而 `v1` 是浮動 tag ——
  打 tag 的那一刻就自動推播給所有引用 `@v1` 的 caller，傳了那個參數的人會直接
  `startup_failure`。零受害純屬運氣（0 star / 0 fork，暴露窗口 68 分鐘）。

### Deprecated

- `filter-findings` 標記為 deprecated，傳入時印 `::warning::`。v2 才會真的移除。

### Added

- README §5 補上「上游可以隨時換掉你跑的 code」這一格威脅，含 `v1` 浮動 tag 的
  三條相容性承諾，以及自己破過一次的紀錄。

## [1.2.0] - 2026-09-21

### Removed

- **BREAKING:** 移除 `reusable-ai-review-post.yml` 的 `filter-findings` input。
  ⚠️ 這是個錯誤——破壞性變更不該掛在 minor 版號上，v1.2.1 已修正為 no-op。
- 移除 review filter 那一層。用 700 則人工標註資料實測：**誤刪 15 筆正確的、
  只刪對 4 筆**，precision 反而變差。評估工具保留在 `tools/eval/`，
  任何人都能拿自己的 prompt 重跑。
- 移除一個構成衍生作品的檔案。

### Added

- MIT LICENSE。先前沒有 LICENSE 等於保留所有權利，而文件卻在教人複製檔案。
- `tools/eval/` 評估框架（AACR-Bench、`workflow_dispatch` 觸發、API key 不離開 GitHub）。

### Changed

- README 分段對齊現狀。

## [1.1.1] - 2026-09-21

### Fixed

- 兩個**靜默失效**：不報錯、step 全 success、log 看起來正常。
  - review filter 因為兩邊比對邏輯分岔（一邊用原始子字串、一邊壓縮空白），
    永遠不會刪掉任何 finding。
  - 定位層把模型**報對的**行號改成錯的——`existing_code` 裡的反引號被當成散文
    挖取片段，導致比對到錯誤位置。

## [1.1.0] - 2026-09-21

### Added

- 定位機制 `locate.py`：行號改由程式用程式碼片段文字比對算出，不採信模型自報的值。
  實測 16 筆 finding 只有 **1 筆**真的指向它自己引用的那段 code，其餘偏移 +1 到 +24 行。
- 依 diff 涵蓋的檔案型態附加補充規則（`prompts/rules/github-workflows.md`、`python.md`）。
  規則走 user message 不走 system prompt，不影響 context caching 命中。
- review filter（v1.2.0 實測後移除）。

## [1.0.2] - 2026-09-21

### Fixed

- `gh pr review` 少了 `--repo`：走 reusable workflow 時 kit 被 checkout 到 `.kit`
  子目錄，工作目錄根沒有 git repo，導致摘要貼不出去——而 job 仍然回報 success，
  症狀是「全綠但零留言」。
- USAGE.md 的錯誤建議：DeepSeek 平台沒有消費上限設定，計費是預付制。

### Changed

- kit 自己的 `03`／`04` 改用 reusable workflow（dogfood）。上線第一天就抓到
  只有 reusable 版才會出現的 bug（即上述 `--repo`）。

### Added

- USAGE.md 補上 fork PR 核可政策的設定指令。

## [1.0.1] - 2026-09-21

### Security

- 修掉 shell injection：不帶引號的 heredoc（`<<EOF`）內插使用者可控的值時，
  `toJSON()` 只做 JSON 跳脫、擋不住命令替換——PR 標題寫 `$(whoami)` 就會執行。
  改為「值走 `env:`、heredoc 帶引號」。這筆是 `actionlint` 抓到的，AI review 沒報。

### Fixed

- 修掉 AI review 報的兩個 finding。

## [1.0.0] - 2026-09-21

### Added

- 四支可重用 workflow（`reusable-static-review`、`reusable-codeql`、
  `reusable-ai-review-collect`、`reusable-ai-review-post`），其他 repo 可以用引用的
  方式導入，不必複製腳本也不必複製 rubric。
- `USAGE.md`：三步驟導入說明與可直接複製的 caller 範本。

[Unreleased]: https://github.com/tznthou/deepseek-code-review/compare/v1.7.0...HEAD
[1.7.0]: https://github.com/tznthou/deepseek-code-review/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/tznthou/deepseek-code-review/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/tznthou/deepseek-code-review/compare/v1.4.1...v1.5.0
[1.4.1]: https://github.com/tznthou/deepseek-code-review/compare/v1.4.0...v1.4.1
[1.4.0]: https://github.com/tznthou/deepseek-code-review/compare/v1.3.1...v1.4.0
[1.3.1]: https://github.com/tznthou/deepseek-code-review/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/tznthou/deepseek-code-review/compare/v1.2.2...v1.3.0
[1.2.2]: https://github.com/tznthou/deepseek-code-review/compare/v1.2.1...v1.2.2
[1.2.1]: https://github.com/tznthou/deepseek-code-review/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/tznthou/deepseek-code-review/compare/v1.1.1...v1.2.0
[1.1.1]: https://github.com/tznthou/deepseek-code-review/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/tznthou/deepseek-code-review/compare/v1.0.2...v1.1.0
[1.0.2]: https://github.com/tznthou/deepseek-code-review/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/tznthou/deepseek-code-review/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/tznthou/deepseek-code-review/releases/tag/v1.0.0
