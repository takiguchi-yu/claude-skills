# 合意を取るページの章立て（提案書・企画書・要件定義書・計画）

誰かに決めてもらう・承認をもらう・作業を頼むページを、この章立てで組む。忙しい読み手が、開いて 30 秒で「何を決めるか」と「自分のチームは何をするか」を言えるようにする。
ここに書くのは章立てと中身だけ。部品の HTML・色・文字・図・禁止は `SKILL.md` に従う。計画を頼まれただけならこの章立てで組み、`html-plan` で出すよう頼まれたとき（`/html-plan` を含む）だけ `html-plan` で出す（`theme/README.md`）。

## 章立て

上から順に置く。条件に当たらない節は、節ごと置かずに詰める（「なし」と書いた節を残さない）。

| 節 | 置く条件 | 書くもの | 部品・図 |
| --- | --- | --- | --- |
| 冒頭の枠 | 必ず | 何に困っていて、何をどうしたいか。決める人・期限・決めてほしいこと。`.dateline` の先頭に、文書の状態 | `Decide`、`Status` |
| チーム別の依頼 | 書き手のほかに、作業を頼むチームがあるとき | 1 行に 1 件で、チーム・期限・依頼・遅れたときの影響・状態。期限の早い順 | 一覧の表、`Filter` |
| 課題 | 必ず | 今の数字と、その目標・原因。今のまま続けたときの損失 | `Kpi` |
| 変わるもの | 必ず | 今とこれからの違い。対象に入れないもの | 手順なら 2 段のアクティビティ図、構成や画面なら今とこれからの図 |
| 案の比較 | 必ず | 案の違いと、採らない案の決め手 | 比較表 |
| 工程 | 日付か順番でつながる作業があるとき | 期間と重なり、決める日、ほかを止める作業。効果を確かめる日と担当 | 日か月で書けるなら工程の棒の図、順番しか無ければ依存の図。決まっていない日は図に描かず、図の下の文に「要確認」の印で書く |
| リスクと手当て | 外れると困る前提か、まだ決まらないことがあるとき | 起こりうること・大きさ（高・中・低）・手当て・見るチーム | 論証テーブル、`Status` |
| 付録 | 質疑で使う中身があるとき | 前提、用語、細かい要件と技術仕様、数字の出どころと計算、内訳、よくある質問 | `SKILL.md` の「詳細の置き場と付録」 |

- 「必ず」の節は、渡されていない値があっても省かず、分かるところまで書く（「要確認」の印の付け方は `SKILL.md` の「文章」）。見本を頼まれて架空の中身で組むときは、`.dateline` に「中身は架空」と書く
- 書き手・決める人・担当は、個人名でなくチーム名か役割で書く
- 依頼の表には、書き手ではないチームへの依頼だけを書く。決めてもらうことは冒頭の枠に書き、依頼の表には入れない。書き手の作業は工程の図に置く。工程の図にあるほかのチームの作業は、依頼の表にも載せる
- 依頼の表の期限は、依頼より左の列に置く（狭い画面で横に流さなくても、期限まで見える）
- 比較表の列には「今のまま」を入れ、推奨の列だけを目立たせる。行には、`Kpi` の数字・手間と費用・「採らない理由」を入れる。「採らない理由」の行は、記号と色を付けずに文だけを書き、推奨の列は「—」にする。比べる案が渡されていなければ、「今のまま」と提案の 2 列で組む

## 骨組み

見出しに書いてある問いは、その答えを言い切る短文に差し替える。

```html
<nav class="toc" aria-label="目次"><a href="#top">決めてほしいこと</a><a href="#ask">チーム別の依頼</a><a href="#why">課題</a><a href="#change">変わるもの</a><a href="#compare">案の比較</a><a href="#plan">工程</a><a href="#risk">リスク</a><a href="#notes">前提と内訳</a></nav>
<main class="page">
  <header class="masthead" id="top">
    <h1>何をどうする提案か</h1>
    <p class="dateline"><span class="st wait">合意待ち</span> 書いたチーム、更新した日、版、読んでほしいチームを 1 文で</p>
  </header>
  <div class="decide">…</div>
  <section class="row" id="ask">
    <h2 class="k">依頼は何件で、最初の期限はいつか</h2>
    <div class="v">
      <div class="filter" role="group" aria-label="チームで絞り込む"></div>
      <div class="scroll" tabindex="0" role="region" aria-label="各チームへの依頼"><table>
        <thead><tr><th scope="col">チーム</th><th scope="col" class="num">期限</th><th scope="col">依頼</th><th scope="col">遅れたときの影響</th><th scope="col">状態</th></tr></thead>
        <tbody><tr><th scope="row">…</th><td class="num">…</td><td>…</td><td>…</td><td><span class="st wait">確認中</span></td></tr>…</tbody>
      </table></div>
    </div>
  </section>
  <section class="row" id="why">
    <h2 class="k">何が、どの困りごとを生んでいるか</h2>
    <div class="v"><dl class="kpi">…</dl><p>今のまま続けたときの損失。</p></div>
  </section>
  <section class="row" id="change">
    <h2 class="k">いくつのうち、いくつが変わるか</h2>
    <div class="v"><p>対象と、対象に入れないもの。</p><figure class="scroll" …>…</figure><ol class="legend">…</ol></div>
  </section>
  <section class="row" id="compare">
    <h2 class="k">推奨の案だけが満たすことは何か</h2>
    <div class="v"><div class="scroll" …><table>…</table></div></div>
  </section>
  <section class="row" id="plan">
    <h2 class="k">遅れるとほかを止める作業はどれか</h2>
    <div class="v"><figure class="scroll" …>…</figure><p>いつ、どのチームが、どの数字で効果を確かめるか。</p></div>
  </section>
  <section class="row" id="risk">
    <h2 class="k">手当てはどこまで決まっているか</h2>
    <div class="v"><div class="scroll" …><table>…</table></div></div>
  </section>
  <details class="appendix" id="notes"><summary>質疑で使う前提と内訳</summary>…</details>
</main>
```

## wayfinder の地図から組むとき

| 地図の中身 | 置く節 |
| --- | --- |
| Destination | 冒頭の枠 |
| チケットの問いのうち、今すぐ決められるもの | 冒頭の枠の「決めてほしいこと」 |
| 前提と、計測した数字 | 課題 |
| Out of scope | 変わるものの「対象に入れないもの」 |
| Decisions so far | 案の比較 |
| チケットの依存（ほかの答えを待つ問いを含む） | 工程 |
| Not yet specified（霧）、未確認のこと | リスクと手当て。手当ての列に、いつ誰が決めるかを書く |

## 検査

`SKILL.md` の「仕上げの検査」に加えて、次を確かめる。

- 幅 1440px・高さ 900px の最初の画面に、文書の状態・目的・決めてほしいこと（決める人と期限を含む）が入り、依頼の表があれば最初の行まで見えるか
- 冒頭の枠と依頼の表だけを読んで、頼まれたチームが「いつまでに何をするか」を言えるか
- 比較表に、「今のまま」の列、推奨の印、`Kpi` の数字の行、「採らない理由」の行があるか
- 工程の図にあるほかのチームの作業が、依頼の表にもあるか
- 決めるのに要る値のうち、渡されていないものが「要確認」の印になっているか。作った数字・期限・担当が 0 件か
- 中身の無い節、「なし」とだけ書いた節、個人名が 0 件か

## 出典

- 結論と、決めてほしいことを先に置く: Barbara Minto https://www.barbaraminto.com/ 。決める人と期限: Atlassian の意思決定の型 https://www.atlassian.com/software/confluence/templates/decision
- 依頼を 2 番目に置く: コンサルティング会社の型は行動の要請を最後に置くが（ https://slideworks.io/resources/how-to-write-executive-summary ）、開いて 30 秒で自分の作業が分かることを優先した
- 原因・目標・効果を確かめる日: A3 報告書 https://www.montana.edu/dsobek/a3/report.html
- 「今のまま」の案・費用・リスク: 英国政府の事業計画の指針 https://www.gov.uk/government/publications/developing-proportionate-business-cases/proportionality-guidance-for-business-cases
- 対象に入れないもの、採らない案の理由: Google の設計文書 https://www.industrialempathy.com/posts/design-docs-at-google/
- リスクとよくある質問: Amazon の PR/FAQ https://workingbackwards.com/resources/working-backwards-pr-faq/
