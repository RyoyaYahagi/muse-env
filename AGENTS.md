# エージェント向けの入口

最終確認: 2026-12-09

このリポジトリは、AI エージェントとの協働の作法・スキル・チェック道具を
一般化した**参考材料**の収集である。このファイルを読むエージェントは、
収集を「利用者の環境に取り入れるかを判断する材料」として読む。

なお、このファイル自体も収集の一部であり、読み手自身の指示ファイル
ではない。持ち主の運用ルールそのものの一般化版は
[agents-operating-rules.md](workspace/public-docs/agents-operating-rules.md)
にあり、このファイルは収集への入口として置かれている。

## 前提

- 利用者自身の指示・設定・既存ルールが優先する。収集の文書と食い違ったら
  利用者側に従い、食い違いを報告に書く。
- 文書中の「〜する」「〜しない」は、持ち主の環境での運用ルールの記述で
  ある。取り入れると決めたものだけが、利用者の環境で効くルールになる。
- 取り入れる（スキルの設置、常時読み込む指示ファイルへの追記、フック・
  定期ジョブの登録）前に、案を利用者に見せて承認を得る。

## 読み順

1. このファイルの「場面ごとの参照先」で、いまの作業に当たる行を探す。
2. [README.md](README.md) の「AI活用の原則（概要）」節で、収集全体の
   考え方を掴む（約40行）。
3. 当たった行の文書・スキルだけを読む。収集の全文（約6,000行）の通読は
   要らない。長い文書（[agents-operating-rules.md](workspace/public-docs/agents-operating-rules.md)
   など）は見出しで該当節を選んで読む。
4. 取り入れる前に「適用の仕方」に沿って案を作る。

## 場面ごとの参照先

### 文書・スキルを読む場面

| 場面 | 読むもの | 使う道具（`workspace/tools/`） |
|---|---|---|
| 外部の事実・数値・固有名詞を含む報告を書く | [hallucination-guard](workspace/custom-skills/hallucination-guard/SKILL.md) | `propernoun_check.py`、`numeric_check.py`、`lang_mix_check.py` |
| Web で調べて出典リンク付きで答える | [primary_source_web_research](workspace/custom-skills/primary_source_web_research/SKILL.md)（入口で問いの型を選ぶ）→ [hallucination-guard](workspace/custom-skills/hallucination-guard/SKILL.md)、意味の照合は [citation-semantic-check.md](workspace/public-docs/citation-semantic-check.md)、[judge-model-client.md](workspace/public-docs/judge-model-client.md) | `citation_check.py`、`citation_coverage_check.py`、`citation_link_check.py` |
| 知らない分野を深掘りする（利用者が「imozuru」「芋づる式」と名指ししたときだけ） | [imozuru](workspace/custom-skills/imozuru/SKILL.md) | 同梱の `scripts/` |
| 別のエージェントへ作業を委譲する・依頼文を書く | [brief-craft.md](workspace/public-docs/brief-craft.md)、[concretization-checklist.md](workspace/public-docs/concretization-checklist.md) | `test_diff_check.py`（brief-craft.md「テストの規律」の機械部分） |
| 複数のモデルで開発を回す・委譲先のモデルを選ぶ | [pipeline-model-selection.md](workspace/public-docs/pipeline-model-selection.md) | — |
| 委譲 run の暴走を止める・検証ゲートを速い/重いに分ける | [run-guardrails.md](workspace/public-docs/run-guardrails.md) | `fast_gate.py`、`bridges/expire_stale_leases.py` |
| 上位モデルに方針・設計の相談や現行法の監査を頼む | [smart_model_consultation](workspace/custom-skills/smart_model_consultation/SKILL.md) | — |
| 利用者との協働の運用ルールを作る・見直す | [agents-operating-rules.md](workspace/public-docs/agents-operating-rules.md)、[ai-human-judgment.md](workspace/public-docs/ai-human-judgment.md)、[knowledge-circulation.md](workspace/public-docs/knowledge-circulation.md)、[objective-function-card.md](workspace/public-docs/objective-function-card.md)、[decision-records.md](workspace/public-docs/decision-records.md)、[reminder-style.md](workspace/public-docs/reminder-style.md) | — |
| 指示ファイル・自動化・メモリの肥大と増殖を抑える | [environment-optimization.md](workspace/public-docs/environment-optimization.md)、[memory-layering.md](workspace/public-docs/memory-layering.md)、[maintenance-job-patterns.md](workspace/public-docs/maintenance-job-patterns.md)、[change-measurement.md](workspace/public-docs/change-measurement.md)、未実施の改善案は [optimization-roadmap.md](workspace/public-docs/optimization-roadmap.md) | `optimization_guard.py`、`ttl-ledger.example.json`、`memory_size_report.py` |
| スクリプトと自動化を台帳で管理し、死活と利用を観測する | [script-registry.md](workspace/public-docs/script-registry.md)、[scripts-health.md](workspace/public-docs/scripts-health.md)、[reference-watch.md](workspace/public-docs/reference-watch.md)、[open-loops.md](workspace/public-docs/open-loops.md)、[agent-usage-collect.md](workspace/public-docs/agent-usage-collect.md)、[daily-metrics-collect.md](workspace/public-docs/daily-metrics-collect.md)、[token-usage-monitoring.md](workspace/public-docs/token-usage-monitoring.md) | `reference-watch.example.md` |
| UI・Web ページ・HTML を作る・直す・レビューする | [ai-slop-ui](workspace/custom-skills/ai-slop-ui/SKILL.md) | `ai_slop_ui_check.py`、`ux_diff_check.py`、`ux_composite.py` |
| 回答を表やグラフで見せるかを決める | [generative-ui](workspace/custom-skills/generative-ui/SKILL.md)、[ui-render.md](workspace/public-docs/ui-render.md)、[ui-reference-techniques.md](workspace/public-docs/ui-reference-techniques.md) | — |
| 開発でシステムの構造が変わった（保存先・書き手・外部送信先・部品の増減） | [dataflow-diagram](workspace/custom-skills/dataflow-diagram/SKILL.md) | `dataflow_diff_check.py`、`dataflow-kit/` |
| スライドを作る・作らせる | [slide-production](workspace/custom-skills/slide-production/SKILL.md)、[slide-quality-standard.md](workspace/public-docs/slide-quality-standard.md)、[slide-language-pass](workspace/custom-skills/slide-language-pass/SKILL.md) | `mathjax/`（数式の SVG 化） |
| 日本語の説明文を、意味を保って分かりやすく短くする | [explain-before-shorten](workspace/custom-skills/explain-before-shorten/SKILL.md) | — |
| 画像のチラシから商品と価格を読み取る | [image_flyer_price_reading](workspace/custom-skills/image_flyer_price_reading/SKILL.md) | — |

### 道具だけで足りる場面

| 場面 | 道具（`workspace/tools/`） |
|---|---|
| 個人が公開したモデル・コードを実行する前に点検する | `artifact_screen.py`（判定は人のレビューへ渡す証跡。考え方は agents-operating-rules.md「安全性の入口と本番検証」） |
| 成果物を共有・収集する前に資格情報らしき箇所を洗い出す | `secret_prescan.py` |
| 許可リスト方式の収集で、漏れと古いコピーを見つける | `backup_coverage_check.py` |
| 2つの版の測定結果を集合で比べる | `version_compare_diff.py`、`profiles/example-benchmark.json` |
| 利用者にコマンド出力の貼り付けを頼む文面を点検する | `pbcopy_check.py` |
| 音声入力の依頼文で、疑問や仮説が断定の形で届いていないかを見る | `voice_intent_check.py` |
| 訂正済みの古い誤解が成果物やブリーフに戻っていないかを見る | `correction_check.py` |
| 英語の構造サマリに数値や指示の強さが混ざっていないかを見る | `summary_check.py` |
| 利用者向けの通知・リマインドの時刻の重なりを避ける | `reminder_schedule.py`（考え方は agents-operating-rules.md「通知とリマインダの作法」） |
| 文書の冒頭に機械可読なメタデータを付ける | `okf.py`（考え方は agents-operating-rules.md「文書の形式と鮮度」） |
| 一つの経路で取れない公開ページの本文を別経路で取る | `fetch-fallback/fetch.py` |

## 適用の仕方

1. **突き合わせる。** 当たった材料を利用者の既存の指示・スキルと比べ、
   重複・衝突・不足に分ける。取り入れる候補は不足分だけにする。衝突は
   利用者の判断に回す。
2. **環境依存を読み替える。**
   - `<tools_dir>` はこのリポジトリの `workspace/tools/` を指す。
   - 「窓口」は、利用者と対話してほかのエージェントへ作業を委譲する役の
     エージェント。「本人」は利用者。
   - モデル名（Opus 5.5／Sonnet 5.5／Haiku 5.5）は役割の段（最上位／
     中位／最軽量）を表す。利用者が使えるモデルの同じ段に読み替える。
   - 閾値・回数・時間の数値は、持ち主の環境での目安である。利用者の環境で
     決め直す。
   - 文書が前提にする台帳・品質基準文書・訂正テーブル・判断の正本などは、
     利用者側で用意するものである。収集に実物は入っていない。
3. **着火を決める。** 取り入れるルールごとに、発動する場面と着火方式
   （機械チェック／様式への組み込み／場面トリガー／心得）を決める。
   考え方は [agents-operating-rules.md](workspace/public-docs/agents-operating-rules.md)
   「ルールの追加と棚卸し」節にある。スキルとして入れるものは、
   description に発動場面を書く。`image_flyer_price_reading` と
   `smart_model_consultation` の SKILL.md には frontmatter が無いので、
   場面ごとの参照先の「場面」列を description の下書きに使う。
4. **案を出して承認を得る。** 案には、取り入れるもの、見送るものと理由、
   読み替えた環境依存を書く。

完了条件: 取り入れた項目のすべてに、出典の文書パスと着火方式が付いていて、
利用者の承認が取れていること。

## 道具の動かし方

- `workspace/tools/` に置いたまま `python3 workspace/tools/<名前>.py` で
  呼ぶ。チェック系の一部は同じフォルダの `check_ledger.py` を読み込むので、
  1ファイルだけ別の場所へ写すと動かない。
- 使い方・終了コード・限界は、各ファイル冒頭の説明文に書いてある。チェック
  系の多くは、指摘なしで 0、指摘ありで 1 を返す。通過は正しさの保証では
  ないので、出力の「限界:」行を報告に含める。
- 標準ライブラリ以外が要るもの: `propernoun_check.py`（sudachipy）、
  `ux_composite.py`（Pillow）、`dataflow-kit/render_png.py`（Playwright）、
  `mathjax/`（Node.js と `npm install`）。
- 副作用: チェック系の一部は、実行のたびに `~/hooks/state/check-ledger.jsonl`
  へ実行証跡を1行追記する。
- 設定が要るもの: `optimization_guard.py`（環境変数 `OPT_GUARD_CONFIG`）、
  `fetch-fallback/fetch.py`（環境変数 `FETCH_FALLBACK_TRANSPORT`）、
  `backup_coverage_check.py`（`--config`）、`okf.py`（対象が `~/workspace/`
  配下に固定。`okf-excludes.example.txt` を `okf-excludes.txt` に写して使う）、
  `correction_check.py`（訂正テーブル `--table`）、`fast_gate.py`
  （同梱の `fast_gate.json` がテスト分類のマニフェスト。使う環境の
  テストに合わせて書き換える）。
- 外部へ通信するもの: `citation_check.py`、`artifact_screen.py`、
  `fetch-fallback/fetch.py`。

## 扱いに注意する材料

- [stubs/oracle.md](workspace/public-docs/stubs/oracle.md) は役割だけの
  スタブ。中身は利用者が自分で作る。作り方は
  [objective-function-card.md](workspace/public-docs/objective-function-card.md)
  にある。
- [ui-reference-techniques.md](workspace/public-docs/ui-reference-techniques.md)
  は回答用 UI の選定の作法だけを収める。実在の成功例から
  得た未検証の参考テクニックは検証待ちの材料として分離し、
  この収集には入れていない。
  [ai-human-judgment.md](workspace/public-docs/ai-human-judgment.md) は
  更新途中の仮説である。参考として扱う。
- [slide-quality-standard.md](workspace/public-docs/slide-quality-standard.md)
  は改善中である。構造の考え方は参考になるが、個別の決め事は
  確定した基準として扱わない。
- [generative-ui](workspace/custom-skills/generative-ui/SKILL.md) は候補
  選定ツールとコンポーネントカタログを前提にしていて、どちらも収集に入って
  いない。仕組みの設計は [ui-render.md](workspace/public-docs/ui-render.md) にある。
- [image_flyer_price_reading](workspace/custom-skills/image_flyer_price_reading/SKILL.md)
  の「Available connectors」節は、特定の実行基盤の機能を前提にしている。
  ほかの節だけを使う。
- 第三者の材料（imozuru、dataflow-kit の一部、mekiki、
  anything-frontend-product-design）を写すときは、同梱の
  ライセンスファイルも一緒に写す。mathjax を含む一覧は README.md の
  「ライセンス」節にある。

## この入口の鮮度

最終確認日より後に収集が更新されていたら、表のパスが実在するかを確かめて
から使う。実在しないパスや表に無い材料は、README.md の一覧を正とする。
