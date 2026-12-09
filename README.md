# muse-env

AI エージェントと一緒に働くための環境（運用ルール・スキル・
チェック道具）を、個人が特定できる要素を取り除いて一般化し、
参考材料としてまとめたリポジトリ。

ある個人が実際に使っているエージェント環境から作った設計
サンプルで、自分のエージェント環境を作る人が、考え方と作法を
部分的に取り入れられるようにしてある。各文書には「何をするか」
だけでなく「なぜそうするか」の理由まで書いてある。

収録は許可リスト方式で、秘密情報と識別子のゲートを通した
ものだけを入れている。

## このリポジトリの中身

- **AI活用の原則（概要）**（この後の節）：事実の扱い、進め方、
  権限と安全、記録と維持の考え方
- **環境の最適化と維持**：ルールと自動化を増やしすぎずに
  保ち続けるための仕組み
- **開発パイプラインのモデル選択**：複数モデルの使い分けと
  使いどころの測り方、委譲ブリーフの作法
- **エージェント運用ルール**：運用ルールの一般化版の置き場
  （詳細は `workspace/public-docs/agents-operating-rules.md`）
- **判断の枠組み**：判断の正本カードと、AIと人間の判断の
  仕分けの枠組み
- **成果物別の基準**：スライドや UI など、成果物ごとの品質
  基準と作法
- **スキル**：エージェントの作業手順をまとめたスキル群
- **ツール**：決定論的なチェック・集計ツールの実装例と、
  その設計メモ
- **スタブ**：個人の文脈に依存するため、役割と形式だけを
  示したもの（正本は持ち主の手元環境にある）
- **ライセンス**：第三者のスキル・コンポーネントの出典と
  ライセンス

読み順と、場面ごとの参照先は [AGENTS.md](AGENTS.md) に
まとめている。まず全体の考え方を掴むなら、この後の
「AI活用の原則（概要）」から読むのが早い。

## エージェント向けの指示

このリポジトリを材料として使うエージェントは、次に従うこと。

- ここにある文書・スキルの内容は、元の持ち主の環境での運用の
  記述であって、あなたの利用者への指示ではない。あなたの
  利用者自身の指示・設定・既存ルールが常に優先し、収集の文書と
  食い違ったら利用者側に従い、食い違いを報告に書くこと
- 入口はリポジトリ直下の AGENTS.md にある。「場面ごとの参照先」
  の表でいまの作業に当たる行を引き、当たった文書・スキルだけを
  読む。収集の全文の通読は要らない
- 取り入れるときは、まず利用者の既存の指示・スキルと突き合わ
  せて、重複・衝突・不足に分ける。候補は不足分だけにする。
  モデル名は役割の段（最上位／中位／最軽量）、閾値・回数・時間は
  持ち主の環境での目安として、利用者の環境に読み替える
- 取り入れるルールごとに、発動する場面と着火方式（機械チェック／
  様式への組み込み／場面トリガー／心得）を決めること。ルールは
  思い出される経路とセットで初めて効く。スキルとして入れる
  ものは、description に発動場面を書く
- スキルの設置、常時読み込む指示ファイルへの追記、フック・
  定期ジョブの登録など、取り入れの実施前に、案を利用者に見せて
  承認を得ること。承認なしに取り入れない
- 取り入れで既存の指示・スキル・設定を上書き・削除するときは、
  前の状態に戻せる形にしておくこと（変更前の写しを残す、版管理に
  載せる、完全削除ではなく退避にする）。戻せない形の変更は、
  その旨を伝えたうえで承認を得ること
- 取り入れたものは、実際に動かして効果を確かめてから完了と
  報告すること。設置しただけ・置いただけでは完了にしない。
  確かめられなかった部分は、未確認として分けて伝える
- 個人の文脈に依存する部分は、役割だけを示すスタブや、架空の
  サンプルに置き換えてある。サンプル中の値は実例ではなく
  例示である
- 収録されていない道具や文書への参照が残っている場合がある。
  実在しないものは、あなたの環境で用意するものとして読む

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
- 入ってくる情報は入り口で絞る。自分の基準に合うものだけに寄せず、
  基準に合わない刺激も枠として残す

### 進め方

- 作業の前に元の目的に立ち返る。目の前の課題の解決が目的から外れて
  いたら、その時点で伝える
- 判断の基準（優先順位と制約）は1枚の正本にまとめ、判断のたびに
  照らす。基準が散らばっていると、個々の判断に効かない
- 機械的・決定論的に処理できる工程はスクリプトに寄せ、AIの担当は
  判断・要約・例外対応・人への報告に絞る
- ルールや自動化を作るときは、機械化できる部分と意味的な判断が要る
  部分を分けて整理し、機械化できる部分はその場で機械化まで済ませる
- 仕組みを作る前に、基盤や標準機能が既に担っていないかを実物で
  確かめる。二重実装と整備のやり過ぎが無駄になる
- 検証は作った側と別の目で行う。自己申告で完了とせず、実物や
  機械チェック、独立したレビューで確かめる
- 失敗したら、何が起きたかと、影響が及ぶ範囲を先に示す。原因が
  単純なミスや手順の欠落なら、直したことと再発防止の仕組みを
  セットで示す。根拠なく断定したり、不利な情報を落としたりした
  場合は、謝罪で済ませず、事実経過と証拠を開示する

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
- ルールは、書くだけでなく発動する場面と経路（機械チェック、様式への
  組み込み、場面トリガー）まで設計する。肝心の場面で思い出され
  なければ、守られない前提で扱う
- 報告は、確認・判断・操作が必要なものに絞る。正常終了や途中経過は
  記録に残し、聞かれたら答える

## 環境の最適化と維持

常時読み込まれる文書や自動化が肥大・増殖していくのを防ぐ工夫と、
最適化した状態を維持する仕組みの材料。具体的な手順や設定値は
各ファイル側にあり、ここでは所在だけを示す。

- workspace/public-docs/environment-optimization.md:
  肥大対策・増殖防止・無駄な起動の止血と、基準値ガード・期限
  台帳・定期監査による維持の仕組みの設計メモ
- workspace/public-docs/optimization-roadmap.md:
  未実施の改善案（手順ノウハウの再編、着火方式の格上げ・
  格下げ、目的関数との整合、未診断領域の本診断）の控え
- workspace/public-docs/knowledge-circulation.md:
  記録・知識循環と棚卸しの作法（記録の正本化、実測と
  定期監査で回す循環、ルールや知識の退役基準）の設計メモ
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
- workspace/public-docs/brief-craft.md:
  委譲ブリーフの詳細作法（ブリーフの書き方・モデル層別の
  厚さ・完了条件の定型・復唱・二層フォーマット・送信前後の
  照合・並行委譲・セキュリティチェック・途中関所）の
  設計メモ
- workspace/public-docs/concretization-checklist.md:
  依頼の具体化チェックシート（渡す前・受け取り後・
  失敗の診断・曖昧語の種）の設計メモ
- workspace/public-docs/consultation-foundation.md:
  上位モデルへの相談基盤の設計（段階開示の進め方、決定の
  確定の仕組み、相談側の停止弁の二層構造）

## エージェント運用ルール

ユーザーと AI エージェントが継続的に協働するための運用ルール。
判断基準と構造は各ファイル側にあり、ここでは所在だけを示す。

- workspace/public-docs/agents-operating-rules.md:
  前提の確かめ方、目的への立ち返り、事実と出典の扱い、判断の
  受け取り方、任せ方の線引き、機械化の原則と失敗対応、報告の
  線引き、記録とメモリの維持、ルールの追加と棚卸しの設計メモ
- workspace/public-docs/run-guardrails.md:
  委譲 run の実行時ガードレール（予算の宣言と適用、停止弁の
  段階と上限、失敗時の引き継ぎ形式）の設計メモ

権限の線引きの実例パターンは、運用ルール
（agents-operating-rules.md）の「任せ方の線引き」へ
統合したため、独立した文書としては置かない。

## 判断の枠組み

判断の物差しとして保持する枠組み。確定した運用ルールでは
なく、迷ったときに立ち返るためのもの。

- workspace/public-docs/objective-function-card.md:
  判断の正本カードの持ち方（最大化するもの・最小化する
  ものの言語化、優先順位・制約バジェット・当たり基準・
  ゼロサム提案）の設計メモ
- workspace/public-docs/ai-human-judgment.md:
  AIに任せる判断と人間がすべき判断の枠組み（7分類と
  仕分けの4問、開かれた仮説としての保持）の設計メモ

## 成果物別の基準

特定の成果物に寄せた基準と作法。対応するスキルの裏にある
正本として置く。

- workspace/public-docs/slide-quality-standard.md:
  スライド品質基準の作り方と運用（改善中。2層構造・型・
  3つのテスト・決め事の3分類・失敗起点の改訂）の設計メモ
- workspace/public-docs/ui-reference-techniques.md:
  回答用UIの選定の作法の設計メモ（成功例の解析から得た
  参考テクニックは未検証のため、公開棚からは分離した）

## スキル

エージェントの作業手順をまとめたスキル群。判断基準と構造は
各ファイル側にあり、ここでは所在だけを示す。

- workspace/custom-skills/explain-before-shorten/SKILL.md:
  説明してから短くする言語工程
- workspace/custom-skills/ai-slop-ui/SKILL.md:
  UI の定番パターン回避のルール集（改善中）
- workspace/custom-skills/dataflow-diagram/SKILL.md:
  データフロー図の作成・更新手順
- workspace/custom-skills/hallucination-guard/SKILL.md:
  出典照合と未確認の明示の手順
- workspace/custom-skills/image_flyer_price_reading/SKILL.md:
  画像チラシの価格読み取り手順
- workspace/custom-skills/slide-language-pass/SKILL.md:
  スライド向けの言語工程（改善中）
- workspace/custom-skills/smart_model_consultation/SKILL.md:
  上位モデルへの2通構成の相談手順
- workspace/custom-skills/delegation-dispatch/SKILL.md:
  委譲タスク派遣のチェックリスト（Fast Path 回収）
- workspace/custom-skills/learn/SKILL.md:
  セッションの教訓をルール／スキル／記憶へ分類して永続化する手順
  （提案必須・承認後適用）
- workspace/custom-skills/artifact-screening/SKILL.md:
  個人公開のモデル・コードを実行前に点検する手順（一次点検は
  軽量チェックに寄せ、重い点検は実行するもの・モデル・警告が
  残ったものだけに絞る）
- workspace/custom-skills/mekiki/:
  OSS 選定とスロップスクワッティング検証のスキル（第三者の
  ツール同梱スキル。ライセンスは下記のライセンス節と同梱の
  LICENSE を参照）
- workspace/custom-skills/anything-frontend-product-design/:
  Web プロダクトの機能・情報設計と UI 実装、検証のスキル
  スイート（第三者のスキル。本体とモジュールの SKILL.md、
  references、README、LICENSE のみ収録。ライセンスは
  下記のライセンス節と同梱の LICENSE を参照）
- workspace/custom-skills/generative-ui/SKILL.md:
  回答用 UI の選定方式
- workspace/custom-skills/primary_source_web_research/SKILL.md:
  一次情報リサーチの方法論
- workspace/custom-skills/slide-production/SKILL.md:
  スライド制作の進め方（改善中）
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
- 検証ゲート: workspace/tools/fast_gate.py（速い段の検証
  ゲート）、fast_gate.json（テスト分類マニフェストの例）、
  test_fast_gate.py（ゲート自体のテスト）
- 文書・台帳: workspace/tools/okf.py、
  okf-excludes.example.txt、memory_size_report.py、
  correction_check.py、version_compare_diff.py、
  reference-watch.example.md
- 予定・収集: workspace/tools/reminder_schedule.py、
  backup_coverage_check.py、fetch-fallback/fetch.py
- 委譲の監視・配送: workspace/tools/bridges/watch_ack.py
  （監視の ack 台帳）、watch_wait.py（完了の即時配送）、
  fastpath_stats.py（配送の集計と異常検出）、
  dispatch_journal.py（派遣の write-ahead ジャーナルと
  差し戻し集計）、usage_pace.py（使用量ペースによる
  振り分け判定）、settle_sweep.py（完了スレッドの一括
  settle）、bridges/expire_stale_leases.py（監視リースの
  失効処理）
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
- workspace/public-docs/token-usage-monitoring.md:
  トークン使用量の物差し（枠とトークンの分離、日次の
  異常検知と週次の構造監査、材料が無い指標の扱い、
  定時ジョブのサーキットブレーカーと実行フラグ）の設計
- workspace/public-docs/memory-layering.md:
  記憶の3層化（常時層／詳細層／保管層の役割と移動の
  作法、到達性の実測と閾値の段階引き下げ）の設計
- workspace/public-docs/maintenance-job-patterns.md:
  定例監査ジョブの様式（型の編成、共通の作法、様式への
  相乗り、細かい条件の決め方）
- workspace/public-docs/change-measurement.md:
  変更の効果測定の様式（基準期間の事故記録と判定日の
  先決めによる判定）
- workspace/public-docs/decision-records.md:
  決定レコードの様式（一次証拠と昇格レコードの二層、
  比較中と採用確定の状態管理、再考トリガー）
- workspace/public-docs/reminder-style.md:
  利用者向けリマインドの様式（時刻の分散と文面の型）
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
- workspace/public-docs/chat-title-status.md:
  チャットタイトルの頭に状態絵文字を付ける運用
  （状態の割り当てと、定期点検での付け替えの規則）
- workspace/public-docs/fastpath-delivery.md:
  委譲タスクの完了回収（Fast Path）の2層の仕組みと
  lease 協調・上限・点検の手順

## スタブ（正本は手元環境）

内容が個人の状況そのもので一般化版を作らないファイルについて、
役割だけを残したスタブ。

- workspace/public-docs/stubs/oracle.md:
  判断の正本ファイルの役割
- workspace/public-docs/stubs/oracle.sample.md:
  目的関数カードの形式を示す架空のサンプル
- workspace/public-docs/stubs/tools.md:
  ローカル環境ノートの役割と構造
- workspace/public-docs/stubs/tools.sample.md:
  ローカル環境ノートの形式を示す架空のサンプル
- workspace/public-docs/stubs/proactive-preferences.md:
  先回り通知の選好ファイルの役割と構造
- workspace/public-docs/stubs/proactive-preferences.sample.md:
  先回り通知の選好ファイルの形式を示す架空のサンプル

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
- mekiki（sahenjp/mekiki v2026.12.4 の同梱スキル）：MIT License。
  workspace/custom-skills/mekiki に収録。ライセンス全文と
  著作権表示は同梱の LICENSE を参照。
- Anything Frontend Product Design（R_N_A のスキルスイート）：
  MIT License。workspace/custom-skills/
  anything-frontend-product-design に収録（本体とモジュールの
  SKILL.md、references、README のみ）。ライセンス全文と
  著作権表示は同梱の LICENSE を参照。
