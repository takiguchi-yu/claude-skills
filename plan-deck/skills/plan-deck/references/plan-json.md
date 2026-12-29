# plan.json の形

最上位は `meta`・`slides`・`book` の 3 つ。`build_deck.py` は `meta` と `slides`（グラフの数字だけは `book`）、`build_book.py` は `meta` と `book` を読む。
欄の書き方の案内は `examples/template.json` の〔 〕の中と `notes`、埋めた例は `examples/example.json` にある。

## meta

`title`（表紙の見出し）・`short`（下端と台帳に出る短い名前）・`subtitle`・`version`・`status`（下書き／合意待ち／合意済み／実施中）・`updated`・`author`・`approver`・`note`（表紙の注記）・`sheet_url`（台帳の URL。空なら、リンクを付けない）

## slides

リストの順に紙面になる。省く・差し込む・並べ替えるは、リストの要素で行う。

どの紙面にも書ける欄: `kind`（必須）、`section`（左上に出る紙面の名前。「課題と原因」など）、`title`（結論の 1 文）、`lead`（見出しの下の説明）、`notes`（発表者ノート）、`sheet`（台帳のタブ名。下端に「全件はシートの「…」」と出る）、`sheet_label`（「全件」を言い換える）。

| `kind` | 欄 |
| --- | --- |
| `cover` | 無し（`meta` を使う） |
| `summary` | `points: [{label, text}]`、`decisions: [{what, who, by}]`、`asks: [{by, team, what}]` |
| `columns` | `columns: [{label, figure, text, hl}]`。`figure` は大きく出す短い語か数字 |
| `table` | `columns`、`rows`、`widths`（列の比）、`hl_col`・`hl_row`（藍で塗る列・行。0 始まり）、`note` |
| `scope` | `in: [[対象, できるようになること]]`、`out: [[対象外, 理由と時期]]` |
| `before_after` | `before`・`after: [{who, what, problem, span}]`、`effects: [{label, text}]`。`span` の合計を、上の段と下の段でそろえる |
| `context` | `system: {name, text}`、`people`・`systems: [{name, text, arrow}]`、`note` |
| `timeline` | `start`・`end`（表す範囲）、`rows: [{name, team, start, end, critical}]`、`milestones: [{date, label}]`、`note`。`critical` は、遅れると何が起きるかの短い文 |
| `two_tables` | `left`・`right: {label, columns, rows, widths, hl}`、`share`（左の幅の割合） |
| `graph` | `grid: [列, 行]`、`nodes`、`edges`、`lanes`（行ごとの担当）、`groups: [{at: [列, 行, 幅, 高さ], label}]`、`note` |
| `sequence` | `participants: [{id, text, tone}]`、`messages: [{from, to, text, reply}]`、`note` |
| `fishbone` | `effect`、`bones: [{name, causes, tone}]`（4 本まで）、`note` |
| `chart` | `chart`（`パレート図` か `折れ線グラフ`）、`note`。数字は `book` の `pareto`・`trend` から取り、図形で描く |

- 文字の中の `**語**` は太字、`\n` は改行になる
- 表のセルを `!` で始めると、朱の文字になる

### graph の書き方

紙面を `grid` の格子に分け、`at: [列, 行]`（0 始まり、小数も可）に箱の中心を置く。

- `nodes`: `id`、`text`、`at`、`shape`（`box`・`round`・`decision`・`db`・`class`・`start`・`end`）、`w`・`h`（格子 1 つに対する比）、`tone`（`hl`・`sub`）、`size`。`class` は中身を `items` に書く
- `edges`: `from`、`to`、`sides`（出る辺と入る辺。`t`・`l`・`b`・`r` の 2 文字。既定は `rl`）、`via`（曲がり角の `[列, 行]` のリスト）、`text`、`arrow: false`、`dash`、`tone`
- 矢印は水平か垂直に引く。箱どうしの列も行も違うときは、`via` に角を足す。例: 右に出て、下の箱の上の辺に入るなら `"sides": "rt", "via": [[下の箱の列, 出る箱の行]]`

## book

| 欄 | 1 行の並び |
| --- | --- |
| `tasks` | まとまり、作業、担当、開始、終了、見積もり（確定・概算・未見積もり）、先に終わる作業、状態（未着手・進行中・止まっている・完了） |
| `risks` | 起こりうること、原因、起こりやすさ（高・中・低）、影響（大・中・小）、対応の種類（回避・緩和・移転・受容）、手当て、担当、いつまで、状態（対応前・対応中・発生した・完了）。番号と大きさは自動で入る |
| `issues` | 番号（OI-01）、内容、関わる要求、担当、期限、決まったこと、状態（未解決・保留・解決済み） |
| `requirements` | 番号（BR・UC・FR・NFR）、種類（目標・使い方・機能・非機能）、内容、もとになる番号（「、」区切り。無ければ「—」）、優先度（必須・あるとよい・次の公開）、確かめ方、状態（下書き・合意待ち・合意済み・対象外） |
| `holidays` | 日付、名前。[内閣府の CSV](https://www8.cao.go.jp/chosei/shukujitsu/syukujitsu.csv) から、計画の期間に当たる年の分を写す |

- 日付は `YYYY-MM-DD`。決まっていなければ空文字にする（「未定」のような文字は入らない）
- `gantt_start`（帯の始まりの月曜日）、`gantt_weeks`（帯の週の数）
- `options`: `names`（案の名前。推奨の案に「（推奨）」を付ける。最初は「今のまま」）、`years`、`costs`（導入の費用と、1 年の運用の費用の 2 行。単位は万円）、`effect: {label, values}`（減らしたいものの量。数字で比べないなら欄ごと省く）、`views: [[比べる点, 案ごとの評価…]]`。`costs` と `effect` の値は数字だけで、分からないものは `null` にすると、合計が「—」になる
- `pareto`・`trend`: `title`、`unit`、`source`、`rows: [[名前, 値]]`。`pareto` は多い順に並べ（「そのほか」は最後）、`highlight` に藍で塗る本数を書く。使わない方は欄ごと省く
