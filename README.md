# muse-env

汎用材料だけを収録した環境スナップショット（private）。

収集は許可リスト方式で、秘密ゲートと識別子・文脈残存ゲートを通した
ものだけを入れる。

## AI活用の原則（概要）

AIエージェントを活用する上で、全般的に気をつけていること・ルール・
信念の概要。具体的な手順や設定はここには書かず、考え方だけを残す。

### 事実の扱い

- 主張や判断は一次情報で確かめる。相手の仮説や診断もそのまま信じず、
  症状・記録・実物などの一次情報と突き合わせる
- 固有名詞・数値・日付は出典にあるものだけを書く。出典に無いものは
  推測で補わず「未確認」と明示する
- 確度が低いものには印を付け、裏付けが取れたものと混ぜて断定しない。
  「できない」という断定も、実物確認が取れるまでは未確認として扱う
- 出典を付ける場合は、実際に元のページを開いて、実在と内容の一致を
  確認してから付ける

### 進め方

- 作業の前に元の目的に立ち返る。目の前の課題の解決が目的から外れて
  いたら、その時点で伝える
- 機械的・決定論的に処理できる工程はスクリプトに寄せ、AIの担当は
  判断・要約・例外対応・人への報告に絞る
- ルールや自動化を作るときは、機械化できる部分と意味的な判断が要る
  部分を分けて整理し、機械化できる部分はその場で機械化まで済ませる
- 失敗したら、まず型を申告する（能力型か誠実さ型か）。謝罪だけで
  終わらせず、何を直したかと再発防止の仕組みをセットで示す

### 権限と安全

- 権限は最小限に絞る。取り消せない操作や対外的な送信は、明示的な
  承認がある場合だけ行う
- 秘密情報は保管場所を分け、収集・共有の前には機械チェックと人の
  レビューの二段で点検する。文脈から状況が推測できる情報も、秘密
  情報と同じ扱いで除去する
- 他者が公開したモデルやコードは、実行前に安全性を点検する
- AIの出力は確率的で絶対ではない、という前提で仕組みを設計する。
  良いものだけを人間の判断で現実に落とす

### 記録と維持

- 決定の記録は消さない。常時読み込む文書が肥大したら、決定記録は
  履歴へ移管し、要点だけを残す
- 残す文書には鮮度を保つ仕組みをセットにする（実体との自動照合、
  正本からの生成、最終確認日の明記と定期確認のいずれか）
- 自動化やルールは増やすだけでなく、定期的に棚卸しして古いものを
  退避・廃止する。増殖を防ぐ仕組み（期限・上限・台帳）を入口に置く
- 報告は、確認・判断・操作が必要なものに絞る。正常終了や途中経過は
  記録に残し、聞かれたら答える

## 環境の最適化と維持

常時読み込まれる文書や自動化が肥大・増殖していくのを防ぐ工夫と、
最適化した状態を維持する仕組みの材料。具体的な手順や設定値は
各ファイル側にあり、ここでは所在だけを示す。

- workspace/public-docs/environment-optimization.md:
  肥大対策・増殖防止・無駄な起動の止血と、基準値ガード・期限
  台帳・定期監査による維持の仕組みの設計メモ
- workspace/tools/optimization_guard.py:
  基準値ガード（2段階警告・ラチェット・週次純増の検知）の実装例
- workspace/tools/ttl-ledger.example.json:
  自動化と暫定ルールの期限台帳のスキーマ例

## 開発パイプラインのモデル選択

複数のモデルとプロバイダを組み合わせた開発の進め方。判断基準と
構造は各ファイル側にあり、ここでは所在だけを示す。

- workspace/public-docs/pipeline-model-selection.md:
  役割分担、初手モデル選択と格上げ、セカンダリプロバイダ
  への振り分け基準、推論強度の固定の設計メモ

## エージェント運用ルール

ユーザーと AI エージェントが継続的に協働するための運用ルール。
判断基準と構造は各ファイル側にあり、ここでは所在だけを示す。

- workspace/public-docs/agents-operating-rules.md:
  前提の確かめ方、目的への立ち返り、事実と出典の扱い、判断の
  受け取り方、任せ方の線引き、機械化の原則と失敗対応、報告の
  線引き、記録とメモリの維持、ルールの追加と棚卸しの設計メモ

## AI活用のノウハウ

AI に仕事を渡し、成果を検証し、学びと情報を回すための
方法論のメモ群。判断基準と構造は各ファイル側にあり、
ここでは所在だけを示す。

- workspace/public-docs/brief-craft.md:
  委譲ブリーフの詳細作法（ブリーフの書き方・モデル層別の
  厚さ・完了条件の定型・復唱・二層フォーマット・送信前後の
  照合・並行委譲・セキュリティチェック・途中関所）の
  設計メモ
- workspace/public-docs/concretization-checklist.md:
  依頼の具体化チェックシート（渡す前・受け取り後・
  失敗の診断・曖昧語の種）の設計メモ
- workspace/public-docs/slide-quality-standard.md:
  スライド品質基準の作り方と運用（2層構造・型・3つの
  テスト・決め事の3分類・失敗起点の改訂）の設計メモ
- workspace/public-docs/objective-function-card.md:
  判断の正本カードの持ち方（優先順位・制約バジェット・
  当たり基準・ゼロサム提案）の設計メモ
- workspace/public-docs/ai-human-judgment.md:
  AIに任せる判断と人間がすべき判断の枠組み（7分類と
  仕分けの4問、開かれた仮説としての保持）の設計メモ
- workspace/public-docs/ui-reference-techniques.md:
  回答用UIの選定の作法と、成功例の解析から得た参考
  テクニック（未検証）の設計メモ
- workspace/public-docs/authority-patterns.md:
  権限の線引きの実例パターン（サービス種別ごとの
  渡し方と記録の作法）の設計メモ

## スキル

エージェントの作業手順をまとめたスキル群。判断基準と構造は
各ファイル側にあり、ここでは所在だけを示す。

- workspace/custom-skills/explain-before-shorten/SKILL.md:
  説明してから短くする言語工程
- workspace/custom-skills/ai-slop-ui/SKILL.md:
  UI の定番パターン回避のルール集
- workspace/custom-skills/dataflow-diagram/SKILL.md:
  データフロー図の作成・更新手順
- workspace/custom-skills/hallucination-guard/SKILL.md:
  出典照合と未確認の明示の手順
- workspace/custom-skills/image_flyer_price_reading/SKILL.md:
  画像チラシの価格読み取り手順
- workspace/custom-skills/slide-language-pass/SKILL.md:
  スライド向けの言語工程
- workspace/custom-skills/smart_model_consultation/SKILL.md:
  上位モデルへの2通構成の相談手順
- workspace/custom-skills/generative-ui/SKILL.md:
  回答用 UI の選定方式
- workspace/custom-skills/primary_source_web_research/SKILL.md:
  一次情報リサーチの方法論
- workspace/custom-skills/slide-production/SKILL.md:
  スライド制作の進め方
- workspace/custom-skills/imozuru/:
  深掘り調査スキル（第三者の公開スキルの適応版。ライセンスは
  下記のライセンス節と同梱の LICENSE を参照）

## ツール

決定論的なチェック・集計ツールの実装例。所在だけを示す。

- 出典照合: workspace/tools/citation_check.py、
  citation_coverage_check.py、citation_link_check.py、
  propernoun_check.py、numeric_check.py、summary_check.py
- 送信前チェック: workspace/tools/lang_mix_check.py、
  ai_slop_ui_check.py、voice_intent_check.py、
  secret_prescan.py、check_ledger.py、pbcopy_check.py、
  artifact_screen.py
- 差分チェック: workspace/tools/test_diff_check.py、
  dataflow_diff_check.py、ux_diff_check.py、ux_composite.py
- 文書・台帳: workspace/tools/okf.py、
  okf-excludes.example.txt、memory_size_report.py、
  correction_check.py、version_compare_diff.py、
  reference-watch.example.md
- 予定・収集: workspace/tools/reminder_schedule.py、
  backup_coverage_check.py、fetch-fallback/fetch.py
- 汎用キット・例: workspace/tools/dataflow-kit/（データフロー図の
  汎用キット）、workspace/tools/profiles/example-benchmark.json
  （版比較プロファイルの例）
- その他: workspace/tools/mathjax/（数式の SVG 変換）、
  optimization_guard.py（基準値ガード）

## ツール群の設計メモ

個別ツールの設計と方式を一般化したメモ。所在だけを示す。

- workspace/public-docs/script-registry.md:
  スクリプト台帳の設計と様式
- workspace/public-docs/scripts-health.md:
  台帳駆動の健全性チェックの設計
- workspace/public-docs/agent-usage-collect.md:
  使用実績の集計と方針照合の設計
- workspace/public-docs/daily-metrics-collect.md:
  日次計測の層別集計の設計
- workspace/public-docs/reference-watch.md:
  参照観測と棚卸し候補化の設計
- workspace/public-docs/judge-model-client.md:
  判定モデル API クライアントの設計
- workspace/public-docs/citation-semantic-check.md:
  出典の意味照合を判定モデルに委ねる方式の設計
- workspace/public-docs/ui-render.md:
  回答用 UI の決定的な選定・描画の設計
- workspace/public-docs/open-loops.md:
  未解決マーカーの集約の設計

## スタブ（正本は手元環境）

内容が個人の状況そのもので一般化版を作らないファイルについて、
役割だけを残したスタブ。

- workspace/public-docs/stubs/oracle.md:
  判断の正本ファイルの役割

## ライセンス

第三者のスキルやコンポーネントを収集対象に加える場合は、
ライセンスをこの節に記載する。

- MathJax（mathjax-full 3.2.1）：Apache License 2.0。
  workspace/tools/mathjax が利用している。
- imozuru（MaryCache/imozuru v2.3.3 の適応版）：MIT License。
  workspace/custom-skills/imozuru に収録。ライセンス全文と
  著作権表示は同梱の LICENSE を参照。適応にあたって加えた
  変更点は SKILL.md 冒頭の適応メモに記載している。
- stack-diagram のスクリプト（caru-ini/stack-diagram の
  build.py／render_png.py）：MIT License。
  workspace/tools/dataflow-kit に収録。ライセンス全文と
  著作権表示は同梱の LICENSE-stack-diagram.txt を参照。
