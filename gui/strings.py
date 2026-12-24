"""gui/strings.py: every Japanese string the GUI shows, in one place.

Wording can be tuned here without touching layout or logic. Where advice
differs between a source checkout and the released exe, both texts are here
and the matching one is chosen once, at import.
"""

from . import __version__
from .paths import is_frozen

FROZEN = is_frozen()

APP_NAME = "タイミングチャート"
WINDOW_TITLE = f"{APP_NAME} {__version__}"

# -- list page -----------------------------------------------------------------
LIST_TITLE = "チャート一覧"
LIST_SUBTITLE = "保存したチャートです。チャートをクリックすると、プレビューが開きます。"
NEW_CHART = "＋ 新しいチャートを作る"
EMPTY_TITLE = "まだチャートがありません"
EMPTY_TEXT = "「新しいチャートを作る」を押して、最初のチャートを作りましょう。"
CARD_META = "{signals} 信号　{span} 秒　{date} に更新"
BACK_TO_LIST = "← 一覧へ戻る"

CHECKING = "チェック中…"
NO_IMAGE = "画像なし"
PREVIEW = "プレビュー"
SAVE_CSV = "CSVを保存"
FIX = "直す"
CHANGE = "変更する"
SHOW_CODE = "コードを表示"
OPEN_FOLDER = "フォルダを開く"
DELETE = "削除"
MORE = "⋯"

CODE_TITLE = "チャートのコード"
CLOSE = "閉じる"

CSV_SAVED = "保存しました：{path}"
OPEN_EXCEL = "Excelで開く"
CSV_LOCKED = "{path} を保存できませんでした。Excelなどで開いている場合は、閉じてからもう一度押してください。"
CSV_FAILED = "CSVを保存できませんでした。{error}"
CHART_UNAVAILABLE = "このチャートはチェック中、またはエラーがあるため、CSVを保存できません。"

# -- dialogs -------------------------------------------------------------------
DELETE_TITLE = "チャートの削除"
DELETE_TEXT = "「{title}」を削除しますか？\nCSVファイルがある場合は、一緒に削除されます。"
DELETE_YES = "削除する"
CANCEL = "キャンセル"
OVERWRITE_TITLE = "上書きの確認"
OVERWRITE_TEXT = "同じ名前のチャート「{name}」がすでにあります。\n上書きしますか？"
OVERWRITE_YES = "上書きする"

# -- wizard --------------------------------------------------------------------
WIZARD_TITLE_NEW = "新しいチャートを作る"
WIZARD_TITLE_REPLACE = "チャートをやり直す"
STEP_NAMES = ("説明", "チャットボット", "貼り付け")

DESC_HEADING = "作りたいチャートの説明を書いてください"
DESC_HINT = "信号の名前、時間、信号同士の関係を書きます。時間は「1 ms」「10 µs」のまま書いてかまいません。"
DESC_PLACEHOLDER = (
    "例：クロックは周期 1 ms。DATA はクロックの立ち上がりから 10 µs 後に 1 になり、"
    "30 µs 後に 0 に戻る。"
)
SHOW_EXAMPLES = "書き方の例を見る"
HIDE_EXAMPLES = "書き方の例を隠す"
EXAMPLES = (
    "例 1：クロック clk は周期 1 ms、デューティ 50％。データ data は clk の立ち上がりから "
    "10 µs 後に 1 になり、30 µs 後に 0 に戻す。表示範囲は 0〜5 ms。",
    "例 2：スイッチ sw は通常 5 V で、押している間だけ 0 V（0.20 秒から 0.25 秒まで押す）。"
    "DAC 出力 vout は 0〜5 V の階段状で、0.30 秒で 2.5 V、0.60 秒で 5 V に変わる。",
)
NAME_LABEL = "ファイル名（半角英数字・省略可）"
NAME_HINT = "空欄でもかまいません。その場合は日付と時刻で名前が付きます。"
SAVE_AS = "保存先：{name}"
SAVE_AS_LOCKED = "保存先：{name}（この名前で上書きします）"

REQUEST_HEADING = "チャットボットに何をお願いしますか？"
TARGET_LABEL = "対象のチャート：{title}"
FIX_RADIO = "エラーを直してもらう"
CHANGE_RADIO = "内容を変える"
CHANGE_PLACEHOLDER = "例：クロックの周期を 1 ms にして"
REQUEST_REQUIRED = "変更する内容を書いてください。"

MESSAGE_HEADING = "チャットボットに貼り付けて送信してください"
MESSAGE_STEPS = (
    "1. 「コピー」を押します。",
    "2. 使っているチャットボットに貼り付けて、送信します。",
    "3. 返ってきたコードをコピーします（コードの右上にある「コピー」ボタン）。",
)
COPY = "コピー"
COPIED = "コピーしました ✓"
RULES_MISSING_SOURCE = (
    "chatbot.ja.md が見つからないため、メッセージを作れませんでした。"
    "アプリのフォルダを確認してください。"
)

PASTE_HEADING = "チャットボットが返したコードを貼り付けてください"
PASTE_PLACEHOLDER = "ここに貼り付けます。「貼り付け」ボタンでも貼り付けられます。"
PASTE = "貼り付け"
CLEAR = "クリア"
CLIPBOARD_EMPTY = (
    "クリップボードに何もありません。"
    "チャットボットでコードをコピーしてから、もう一度押してください。"
)
NO_CODE = "チャートのコードが見つかりませんでした。チャットボットが返したコードを貼り付けてください。"
NEXT = "次へ"
BACK = "戻る"
BACK_TO_PASTE = "貼り付け画面に戻る"
CHECK = "チェックする"

SUCCESS_TITLE = "チャートができました！"
SHOW_PREVIEW = "プレビューを見る"
TO_LIST = "一覧へ戻る"

ERROR_TITLE = "チャートにエラーがありました"
COPY_FIX = "修正依頼をコピー"
FIX_COPIED_HINT = (
    "コピーしました。チャットボットに貼り付けて送信し、"
    "返ってきたコードをもう一度貼り付けてください。"
)
HINT_SYNTAX = (
    "コードが途中で切れているかもしれません。"
    "もう一度、コード全体をコピーして貼り付けてください。"
)
HINT_NO_CHART = (
    "貼り付けられた内容にチャートのコードが見つかりません。"
    "チャットボットが返したコードを貼り付けてください。"
)
HINT_INVALID = "コードに間違いがあります。下のボタンで修正依頼をコピーし、チャットボットに送ってください。"
HINT_TIMEOUT = (
    "このコードは 20 秒以内に処理が終わりませんでした（無限ループの可能性があります）。"
    "下のボタンで修正依頼をコピーし、チャットボットに送ってください。"
)
HINT_RENDER = "チャートを表示するときに問題が起きました。下のボタンで修正依頼をコピーし、チャットボットに送ってください。"
HINT_CRASH = (
    "チェック中に予期しない問題が起きました。"
    "下のボタンで修正依頼をコピーし、チャットボットに送ってください。"
    "直らない場合は、もう一度コード全体を貼り付け直してください。"
)
HINT_WORKER = (
    "チャートをチェックするプログラムを起動できませんでした。"
    "セットアップをした人に、この画面を見せてください。"
)
TIMEOUT_ERROR_TEXT = "このコードは 20 秒以内に処理が終わりませんでした（無限ループの可能性があります）。"
SAVE_FAILED = (
    "チャートのファイルを保存できませんでした。\n{error}\n\n"
    "ファイルがほかのプログラムで開いている場合は、閉じてからもう一度押してください。"
)

# -- preview page --------------------------------------------------------------
ZOOM_IN = "拡大"
ZOOM_OUT = "縮小"
FIT = "全体表示"
SAVE_IMAGE = "画像を保存"
IMAGE_DIALOG_TITLE = "画像の保存先"
IMAGE_SAVED = "保存しました：{path}"
IMAGE_FAILED = "画像を保存できませんでした。{error}"
PREVIEW_UNAVAILABLE_TEXT = "このチャートにはエラーがあります。「直す」からやり直せます。"
OPEN_FAILED = "{path} を開けませんでした。「フォルダを開く」から、手動で開いてください。"
FOLDER_OPEN_FAILED = "{path} を開けませんでした。エクスプローラーでこの場所を開いてください。"

# -- sorting the list ----------------------------------------------------------
SORT_BY_TIME = "更新日時"
SORT_BY_NAME = "名前"
SORT_NEWEST_FIRST = "更新日時：新しい順"
SORT_OLDEST_FIRST = "更新日時：古い順"
SORT_NAME_ASC = "名前：昇順（A→Z、あ→ん）"
SORT_NAME_DESC = "名前：降順（Z→A、ん→あ）"
SORT_FLIP = "並び順を反転"
SORT_TAB_HINT = "{field}で並べ替えます。選択中の項目をもう一度押すと、並び順が反転します。"

# -- charts kept in an Excel file ----------------------------------------------
IMPORT_EXCEL = "Excelから読み込む"
EXCEL_DIALOG_TITLE = "読み込むExcelファイル"
EXCEL_FILE_FILTER = "Excel ブック (*.xlsx *.xlsm)"
EXCEL_READING = "読み込んでいます…"
EXCEL_NOT_XLSX = (
    "Excelのブックとして開けませんでした。"
    "古い .xls 形式、パスワードがかかったファイル、壊れたファイルは読み込めません。"
    "Excelで .xlsx として保存し直してください。"
)
EXCEL_NOT_WORKBOOK = "そのファイルはExcelのブックではありませんでした。拡張子が .xlsx のExcelファイルを選んでください。"
EXCEL_CANNOT_OPEN = "ファイルを開けませんでした。{error}"
EXCEL_CANNOT_READ = "Excelのファイルとして開けませんでした。{error}"
EXCEL_NO_LIBRARY = (
    "Excelを読み込むための機能が見つかりません。"
    "アプリのファイルが完全に展開されているか確認してください。"
)
EXCEL_NOTHING = "セルQ10に内容があるシートはありませんでした。"
EXCEL_IMPORTED = "{count}件を読み込みました（新規 {new}件、上書き {replaced}件）：{names}"
EXCEL_REPLACED_MARK = "（上書き）"
EXCEL_AND_MORE = "ほか{count}件"
EXCEL_REPLACED_LIST = "上書きしたシート：{names}"
EXCEL_SKIPPED = "名前をファイル名にできないシートが {count} 枚あり、読み込みませんでした。"
EXCEL_SKIPPED_SAME_NAME = "シート「{sheet}」は「{other}」と同じファイル名になるため、読み込みませんでした。"
EXCEL_SKIPPED_SAME_MORE = "同じように読み込まなかったシートがほか {count} 枚あります。"
EXCEL_FAILED_SHEETS = "{count}件は読み込めませんでした（{names}）：{error}"
EXCEL_LOCKED_HINT = "ファイルがほかのプログラムで開いている場合は、閉じてからもう一度読み込んでください。"

# -- draft (unfinished wizard kept between launches) ---------------------------
DRAFT_TITLE = "編集中のチャートがあります"
DRAFT_TEXT_NEW = "入力途中の内容が残っています。"
DRAFT_TEXT_FIX = "直しているチャートがあります。"
DRAFT_TEXT_CHANGE = "変更しているチャートがあります。"
RESUME = "続きから始める"
DISCARD = "やめる"

# -- startup ------------------------------------------------------------------
STARTING = "起動しています…\n初回の起動は時間がかかることがあります。"
WHO_TO_ASK = "セットアップをした人に、この画面を見せてください。"
# with the venv's own Python: a plain "pip install" would go to the wrong place
FIX_COMMAND = ".venv\\Scripts\\python.exe -m pip install -r requirements.txt"
# The released exe has nothing to install: its libraries are part of it. When
# they are missing, the zip was not unpacked completely or a security program
# took a file. Into a NEW folder on purpose: never tell someone to delete the
# folder the program is in, it may be holding their charts.
REEXTRACT_TEXT = (
    "配布された zip ファイルを、新しいフォルダにもう一度すべて展開してください。"
    "セキュリティソフトがファイルを隔離していないかも確認してください。"
)
# The wizard's message is built from chatbot.ja.md, which ships inside the exe
# (RULES_MISSING_SOURCE is the wording for a source checkout, above).
RULES_MISSING_EXE = (
    "チャットボットに貼り付けるルール（chatbot.ja.md）が見つからないため、メッセージを作れませんでした。\n"
    f"{WHO_TO_ASK}\n\n"
    f"直す場合は、{REEXTRACT_TEXT}"
)
RULES_MISSING = RULES_MISSING_EXE if FROZEN else RULES_MISSING_SOURCE
WORKER_TITLE = "チャートをチェックする準備ができていません"
WORKER_TEXT_SOURCE = (
    "チャートのチェックに必要なライブラリが見つからないか、壊れています。\n"
    f"{WHO_TO_ASK}\n\n"
    "直す場合は、アプリのフォルダで次のコマンドを実行します：\n\n"
    f"{FIX_COMMAND}"
)
WORKER_TEXT_EXE = (
    "チャートをチェックするためのファイルが見つからないか、壊れています。\n"
    f"{WHO_TO_ASK}\n\n"
    f"直す場合は、{REEXTRACT_TEXT}"
)
WORKER_TEXT = WORKER_TEXT_EXE if FROZEN else WORKER_TEXT_SOURCE
DETAIL_LABEL = "詳細："

# -- startup problems ----------------------------------------------------------
STARTUP_ERROR_TITLE = "タイミングチャートを起動できませんでした"
STARTUP_ERROR_TEXT = (
    "予期しないエラーが発生しました。\n"
    "内容は下のフォルダの gui_error.log に書き出されました。\n{folder}"
)
SETUP_ERROR_TITLE_SOURCE = "セットアップが完了していません"
SETUP_ERROR_TEXT_SOURCE = (
    "必要なライブラリが見つかりません。\n"
    f"{WHO_TO_ASK}\n\n"
    "直す場合は、アプリのフォルダで次のコマンドを実行します：\n\n"
    f"{FIX_COMMAND}"
)
# In the exe there is no setup the trainee could finish: the files simply are not all there.
SETUP_ERROR_TITLE_EXE = STARTUP_ERROR_TITLE
SETUP_ERROR_TEXT_EXE = (
    "アプリのファイルが見つからないか、壊れています。\n"
    f"{WHO_TO_ASK}\n\n"
    f"直す場合は、{REEXTRACT_TEXT}"
)
SETUP_ERROR_TITLE = STARTUP_ERROR_TITLE if FROZEN else SETUP_ERROR_TITLE_SOURCE
SETUP_ERROR_TEXT = SETUP_ERROR_TEXT_EXE if FROZEN else SETUP_ERROR_TEXT_SOURCE
