# /// script
# requires-python = ">=3.11"
# dependencies = ["openpyxl==3.1.5"]
# ///
"""計画の JSON から、台帳のシート（.xlsx）を作る。

使い方:
    uv run --system-certs build_book.py plan.json out.xlsx

使うのは JSON の `meta` と `book`。形は references/plan-json.md を参照。
列・選択肢・式の正本はこのファイル。
"""
import json
import sys
from datetime import date

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.marker import DataPoint, Marker
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as letter
from openpyxl.worksheet.datavalidation import DataValidation

INK, INK2, INK3 = "222222", "4A4F57", "656B75"
RULE, SUNK, MAIN, MAIN_SOFT = "D5D9DF", "F1F3F6", "1F3A5F", "E8EDF4"
SUB_INK, SUB_SOFT, GRAY = "B23510", "FBEDE8", "A9AFB8"
FONT = "BIZ UDPGothic"
SPARE = 40  # 記入用に空けておく行の数
HEAD, FIRST = 4, 5  # 見出しの行と、中身の最初の行

# 列の定義: (見出し, 幅, 種類)。種類は text / date / formula / 選択肢のリスト
TASKS = [("まとまり", 18, "text"), ("作業", 38, "text"), ("担当", 16, "text"), ("開始", 14, "date"),
         ("終了", 14, "date"), ("営業日", 8, "formula"), ("見積もり", 11, ["確定", "概算", "未見積もり"]),
         ("先に終わる作業", 22, "text"), ("状態", 11, ["未着手", "進行中", "止まっている", "完了"])]
RISKS = [("番号", 8, "text"), ("起こりうること", 34, "text"), ("原因", 32, "text"),
         ("起こりやすさ", 12, ["高", "中", "低"]), ("影響", 8, ["大", "中", "小"]), ("大きさ", 8, "formula"),
         ("対応の種類", 11, ["回避", "緩和", "移転", "受容"]), ("手当て", 44, "text"), ("担当", 16, "text"),
         ("いつまで", 14, "date"), ("状態", 11, ["対応前", "対応中", "発生した", "完了"])]
ISSUES = [("番号", 8, "text"), ("内容", 44, "text"), ("関わる要求", 18, "text"), ("担当", 16, "text"),
          ("期限", 14, "date"), ("決まったこと", 44, "text"), ("状態", 11, ["未解決", "保留", "解決済み"])]
REQUIREMENTS = [("番号", 10, "text"), ("種類", 10, ["目標", "使い方", "機能", "非機能"]), ("内容", 56, "text"),
                ("もとになる番号", 16, "text"), ("優先度", 12, ["必須", "あるとよい", "次の公開"]),
                ("確かめ方", 48, "text"), ("状態", 11, ["下書き", "合意待ち", "合意済み", "対象外"])]


CHART_CM = (21.7, 7.4)  # スライドの図の場所（12.13 × 4.15 インチ）と同じ比。貼ると、文字が 12pt ほどになる


def font(size=10, color=INK, bold=False):
    return Font(name=FONT, size=size, color=color, bold=bold)


def fill(color):
    return PatternFill("solid", start_color=color, end_color=color)


def put(ws, row, col, value, *, size=10, color=INK, bold=False, wrap=True, back=None, number=None, align="left"):
    cell = ws.cell(row, col, value)
    cell.font = font(size, color, bold)
    cell.alignment = Alignment(horizontal=align, vertical="top", wrap_text=wrap)
    if back:
        cell.fill = fill(back)
    if number:
        cell.number_format = number
    return cell


def header(ws, row, col, value, back=None, number=None):
    cell = put(ws, row, col, value, color=INK3, bold=True, back=back, number=number)
    cell.border = Border(bottom=Side(style="medium", color=INK))
    return cell


def open_tab(book, name, title, lead):
    ws = book.create_sheet(name)
    ws.sheet_view.showGridLines = False
    put(ws, 1, 1, title, size=14, bold=True, wrap=False)
    put(ws, 2, 1, lead, color=INK2, wrap=False)
    return ws


def as_value(value, kind, where):
    if kind == "date":
        return date.fromisoformat(value) if value else None
    if isinstance(kind, list) and value and value not in kind:
        raise SystemExit(f"{where}: 「{value}」は選択肢に無い。使えるのは {'・'.join(kind)}")
    return value or None


def ledger(book, name, title, lead, columns, rows, formulas):
    """1 行 1 件の台帳。formulas は {列の見出し: 行番号から式を作る関数}。"""
    ws = open_tab(book, name, title, lead)
    put(ws, 3, 1, "白い欄に書く。灰色の欄は式が入っているので、書き換えない。", color=INK3, wrap=False)
    last = FIRST + len(rows) + SPARE - 1
    for c, (label, width, kind) in enumerate(columns, 1):
        gray = kind == "formula"
        header(ws, HEAD, c, label, SUNK if gray else None)
        ws.column_dimensions[letter(c)].width = width
        for r in range(FIRST, last + 1):
            cell = put(ws, r, c, None, back=SUNK if gray else None, number="yyyy-mm-dd" if kind == "date" else None)
            cell.border = Border(bottom=Side(style="thin", color=RULE))
            if gray:
                cell.value = formulas[label](r)
        if isinstance(kind, list):
            rule = DataValidation(type="list", formula1='"' + ",".join(kind) + '"', allow_blank=True)
            rule.add(f"{letter(c)}{FIRST}:{letter(c)}{last}")
            ws.add_data_validation(rule)
    inputs = [(i, k) for i, (_, _, k) in enumerate(columns, 1) if k != "formula"]
    for r, row in enumerate(rows, FIRST):
        if len(row) != len(inputs):
            raise SystemExit(f"{name} の {r - FIRST + 1} 件目: 値が {len(row)} 個ある。要るのは {len(inputs)} 個: {row}")
        for (c, kind), value in zip(inputs, row):
            ws.cell(r, c).value = as_value(value, kind, f"{name} の {r - FIRST + 1} 件目")
    ws.freeze_panes = ws.cell(FIRST, 3)
    ws.auto_filter.ref = f"A{HEAD}:{letter(len(columns))}{last}"
    return ws, last


def alert(ws, cells, formula, color=SUB_INK, back=SUB_SOFT, bold=False):
    ws.conditional_formatting.add(cells, FormulaRule([formula], font=Font(color=color, bold=bold), fill=fill(back)))


def guide(book, meta, with_graphs):
    ws = open_tab(book, "使い方", f"{meta['short']}: 台帳", meta.get("note", ""))
    put(ws, 4, 1, "スライドには上位の数件と結論を、このシートには全件を書く。同じ項目が食い違ったら、このシートを正とする。", wrap=False)
    put(ws, 5, 1, "担当には、個人の名前ではなく、役割かチームの名前を書く。", wrap=False)
    rows = [("作業と日程", "誰が、いつ、何をするか", "週に 1 度", "主な節目"),
            ("リスク", "起こりうること、手当て、担当", "週に 1 度", "影響の大きいリスク"),
            ("未解決事項", "まだ決まっていないこと、決める人と期限", "決まったとき", "未解決事項と次の一手"),
            ("要求一覧", "目標から機能までの要求と、確かめ方", "要件の打ち合わせのあと", "使い方の一覧"),
            ("案の比較", "検討した案の費用と、採らない理由", "案か費用が変わったとき", "検討した案"),
            ("グラフ", "スライドのグラフの元の数字", "数字を取り直したとき", "パレート図、折れ線グラフ"),
            ("祝日", "営業日の計算から除く日", "年に 1 度", "—")]
    for c, (label, width) in enumerate([("タブ", 18), ("書くこと", 48), ("更新する時機", 26), ("対応するスライド", 28)], 1):
        header(ws, 7, c, label)
        ws.column_dimensions[letter(c)].width = width
    rows = [row for row in rows if with_graphs or row[0] != "グラフ"]
    for r, row in enumerate(rows, 8):
        for c, value in enumerate(row, 1):
            put(ws, r, c, value, bold=c == 1).border = Border(bottom=Side(style="thin", color=RULE))


def tasks(book, data):
    ws, last = ledger(book, "作業と日程", "誰が、いつ、何をするか",
                      "日付を直すと、右の帯も動く。帯の始まりの週は、J4 の日付で変える。朱は、終わりの日を過ぎても終わっていない作業。",
                      TASKS, data["tasks"],
                      {"営業日": lambda r: f'=IF(OR(D{r}="",E{r}=""),"",NETWORKDAYS(D{r},E{r},\'祝日\'!$A${FIRST}:$A$100))'})
    first, weeks = len(TASKS) + 1, data.get("gantt_weeks", 16)
    for i in range(weeks):
        c = first + i
        value = date.fromisoformat(data["gantt_start"]) if i == 0 else f"={letter(c - 1)}{HEAD}+7"
        header(ws, HEAD, c, value, None if i == 0 else SUNK, "m/d")
        ws.column_dimensions[letter(c)].width = 6
    a, b = letter(first), letter(first + weeks - 1)
    span = f"{a}{FIRST}:{b}{last}"
    inside = f"$D{FIRST}<>\"\",$E{FIRST}<>\"\",$D{FIRST}<={a}${HEAD}+6,$E{FIRST}>={a}${HEAD}"
    alert(ws, span, f'AND({inside},$I{FIRST}="完了")', RULE, RULE)
    alert(ws, span, f"AND({inside})", MAIN, MAIN)
    alert(ws, f"E{FIRST}:E{last}", f'AND(E{FIRST}<>"",E{FIRST}<TODAY(),$I{FIRST}<>"完了")')
    alert(ws, f"G{FIRST}:G{last}", f'G{FIRST}="未見積もり"')


def risks(book, data):
    rows = [[f"R-{i:02d}", *row] for i, row in enumerate(data["risks"], 1)]

    def size(r):
        product = f'MATCH(D{r},{{"低","中","高"}},0)*MATCH(E{r},{{"小","中","大"}},0)'
        return f'=IF(OR(D{r}="",E{r}=""),"",IF({product}>=6,"高",IF({product}>=3,"中","低")))'

    ws, last = ledger(book, "リスク", "起こりうることと、手当て",
                      "大きさ＝起こりやすさ（1〜3）×影響（1〜3）。6 以上が高、3〜4 が中、2 以下が低。高いものから、スライドに載せる。",
                      RISKS, rows, {"大きさ": size})
    alert(ws, f"F{FIRST}:F{last}", f'F{FIRST}="高"', bold=True)
    alert(ws, f"J{FIRST}:J{last}", f'AND(J{FIRST}<>"",J{FIRST}<TODAY(),$K{FIRST}<>"完了")')


def issues(book, data):
    ws, last = ledger(book, "未解決事項", "まだ決まっていないこと",
                      "決まったら「決まったこと」に結論を書き、状態を「解決済み」にする。行は消さない。朱は、期限を過ぎた未解決。",
                      ISSUES, data["issues"], {})
    alert(ws, f"E{FIRST}:E{last}", f'AND(E{FIRST}<>"",E{FIRST}<TODAY(),$G{FIRST}="未解決")')
    ws.conditional_formatting.add(f"A{FIRST}:G{last}", FormulaRule([f'$G{FIRST}="解決済み"'], font=Font(color=INK3)))


def requirements(book, data):
    known = {row[0] for row in data["requirements"]}
    for row in data["requirements"]:
        for ref in row[3].split("、"):
            if ref not in known and ref != "—" and not ref.startswith("〔"):
                raise SystemExit(f"要求一覧の {row[0]}: もとになる番号「{ref}」が、一覧に無い")
    ledger(book, "要求一覧", "目標から機能までの要求と、確かめ方",
           "BR＝目標、UC＝使い方、FR＝機能、NFR＝非機能（速さ・安全など）。「もとになる番号」で、どの目標のための機能かをたどる。",
           REQUIREMENTS, data["requirements"], {})


def options(book, data):
    opt = data["options"]
    ws = open_tab(book, "案の比較", "検討した案の費用と、採らない理由",
                  "白い欄に書く。灰色の欄は式が入っているので、書き換えない。藍の列が、推奨する案。")
    count = len(opt["names"])
    chosen = next((i for i, n in enumerate(opt["names"]) if "推奨" in n), None)
    put(ws, 3, 1, "費用を見る年数", bold=True)
    put(ws, 3, 2, opt["years"], align="left")
    header(ws, 5, 1, "比べる点")
    ws.column_dimensions["A"].width = 30
    for i, name in enumerate(opt["names"], 2):
        header(ws, 5, i, name, MAIN_SOFT if i - 2 == chosen else None)
        ws.column_dimensions[letter(i)].width = 28
    row = 6

    def line(label, values, formula=False, number=None):
        nonlocal row
        if len(values) != count:
            raise SystemExit(f"案の比較「{label}」: 値が {len(values)} 個ある。案の数は {count}")
        cells = [put(ws, row, 1, label, bold=True)]
        for i, value in enumerate(values):
            back = SUNK if formula else (MAIN_SOFT if i == chosen else None)
            cells.append(put(ws, row, i + 2, value, back=back, number=number))
        for cell in cells:
            cell.border = Border(bottom=Side(style="thin", color=RULE))
        row += 1
        return row - 1

    cols = [letter(i + 2) for i in range(count)]
    first_cost, yearly_cost = (line(label, values, number="#,##0") for label, *values in opt["costs"])
    line('=B3&" 年の費用（万円）"', [f'=IF(COUNT({c}{first_cost}:{c}{yearly_cost})<2,"—",{c}{first_cost}+{c}{yearly_cost}*$B$3)' for c in cols],
         True, "#,##0")
    if "effect" in opt:
        now = f"$B${line(opt['effect']['label'], opt['effect']['values'], number='#,##0')}"
        cells = [f"{c}{row - 1}" for c in cols]
        line("今から減る量", [f'=IF(COUNT({now},{v})<2,"—",{now}-{v})' for v in cells], True, "#,##0")
        line("今から減る割合", [f'=IF(COUNT({now},{v})<2,"—",IF({now}=0,0,({now}-{v})/{now}))' for v in cells], True, "0%")
    for label, *values in opt["views"]:
        line(label, values)
    ws.freeze_panes = "B6"


def plain_axis(axis):
    axis.delete = False
    axis.graphicalProperties = GraphicalProperties(ln=LineProperties(solidFill="BFBFBF"))


def graphs(book, data):
    """`pareto` と `trend` は、使う方だけを書けばよい。どちらも無ければタブを作らない。"""
    pareto, trend = data.get("pareto"), data.get("trend")
    if not pareto and not trend:
        return
    ws = open_tab(book, "グラフ", "スライドのグラフの元の数字",
                  "スライドの図は図形で描いてある。数字を変えたら、図の棒と数字も直すか、このグラフをコピーしてスライドに貼り替える。")
    for c, width in zip("ABCDEFGH", (22, 10, 10, 20, 4, 4, 10, 10)):
        ws.column_dimensions[c].width = width
    below = FIRST + max(len(item["rows"]) for item in (pareto, trend) if item) + 2
    if pareto:
        ws.add_chart(pareto_chart(ws, pareto), f"A{below}")
        below += 16
    if trend:
        ws.add_chart(trend_chart(ws, trend), f"A{below}")


def pareto_chart(ws, item):
    put(ws, 3, 1, f"{item['title']}（出典: {item['source']}）", bold=True, wrap=False)
    for c, label in enumerate(("項目", item["unit"], "割合", "多い順に足した割合"), 1):
        header(ws, HEAD, c, label, SUNK if c > 2 else None)
    end = FIRST + len(item["rows"]) - 1
    values = [v for _, v in item["rows"][:-1]]
    if values != sorted(values, reverse=True):
        print("警告: パレート図の項目が、多い順に並んでいない（最後の「そのほか」を除く）", file=sys.stderr)
    for r, (name, value) in enumerate(item["rows"], FIRST):
        put(ws, r, 1, name)
        put(ws, r, 2, value)
        put(ws, r, 3, f"=B{r}/SUM($B${FIRST}:$B${end})", back=SUNK, number="0%")
        put(ws, r, 4, f"=SUM($B${FIRST}:B{r})/SUM($B${FIRST}:$B${end})", back=SUNK, number="0%")

    bars = BarChart()
    bars.add_data(Reference(ws, min_col=2, min_row=HEAD, max_row=end), titles_from_data=True)
    bars.set_categories(Reference(ws, min_col=1, min_row=FIRST, max_row=end))
    series = bars.series[0]
    series.graphicalProperties = GraphicalProperties(solidFill=GRAY)
    for i in range(item.get("highlight", 0)):
        series.dPt.append(DataPoint(idx=i, spPr=GraphicalProperties(solidFill=MAIN)))
    series.dLbls = DataLabelList(showVal=True, showSerName=False, showCatName=False, showLegendKey=False)
    bars.gapWidth, bars.legend = 50, None
    bars.y_axis.majorGridlines = None
    bars.y_axis.scaling.min = 0
    plain_axis(bars.x_axis)
    plain_axis(bars.y_axis)
    share = LineChart()
    share.add_data(Reference(ws, min_col=4, min_row=HEAD, max_row=end), titles_from_data=True)
    plain_line(share.series[0], "C53D13", 25400)
    share.y_axis.axId = 200
    share.y_axis.crosses = "max"
    share.y_axis.scaling.min, share.y_axis.scaling.max = 0, 1
    share.y_axis.number_format = "0%"
    share.y_axis.majorGridlines = None
    plain_axis(share.y_axis)
    bars += share
    bars.width, bars.height = CHART_CM
    return bars


def trend_chart(ws, item):
    put(ws, 3, 7, f"{item['title']}（出典: {item['source']}）", bold=True, wrap=False)
    header(ws, HEAD, 7, "月")
    header(ws, HEAD, 8, item["unit"])
    end = FIRST + len(item["rows"]) - 1
    for r, (name, value) in enumerate(item["rows"], FIRST):
        put(ws, r, 7, name)
        put(ws, r, 8, value)

    line = LineChart()
    line.add_data(Reference(ws, min_col=8, min_row=HEAD, max_row=end), titles_from_data=True)
    line.set_categories(Reference(ws, min_col=7, min_row=FIRST, max_row=end))
    plain_line(line.series[0], MAIN, 31750)
    line.legend = None
    line.y_axis.scaling.min = 0
    line.y_axis.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill="E3E6EA"))
    plain_axis(line.x_axis)
    plain_axis(line.y_axis)
    line.width, line.height = CHART_CM
    return line


def plain_line(series, color, width):
    series.graphicalProperties = GraphicalProperties(ln=LineProperties(solidFill=color, w=width))
    series.marker = Marker("circle", size=6)
    series.smooth = False


def holidays(book, data):
    ws = open_tab(book, "祝日", "営業日の計算から除く日", "出典は内閣府「国民の祝日について」。会社の休みも、ここに足す。")
    header(ws, HEAD, 1, "日付")
    header(ws, HEAD, 2, "名前")
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 14, 20
    for r, (day, name) in enumerate(data["holidays"], FIRST):
        put(ws, r, 1, date.fromisoformat(day), number="yyyy-mm-dd")
        put(ws, r, 2, name)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as f:
        plan = json.load(f)
    data, book = plan["book"], Workbook()
    book.remove(book.active)
    guide(book, plan["meta"], bool(data.get("pareto") or data.get("trend")))
    for part in (tasks, risks, issues, requirements, options, graphs, holidays):
        part(book, data)
    book.properties.creator = ""
    book.save(sys.argv[2])
    print(f"{sys.argv[2]}: タブ {len(book.sheetnames)} 枚（{'・'.join(book.sheetnames)}）")


if __name__ == "__main__":
    main()
