"""gui/strings.py: every Japanese string the GUI shows, in one place.

Wording can be tuned here without touching layout or logic.
"""

APP_NAME = "タイミングチャート"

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
RULES_MISSING = (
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
WORKER_TITLE = "チャートをチェックする準備ができていません"
WORKER_TEXT = (
    "チャートのチェックに必要なライブラリが見つからないか、壊れています。\n"
    f"{WHO_TO_ASK}\n\n"
    "直す場合は、アプリのフォルダで次のコマンドを実行します：\n\n"
    f"{FIX_COMMAND}"
)
DETAIL_LABEL = "詳細："

# -- startup problems ----------------------------------------------------------
STARTUP_ERROR_TITLE = "タイミングチャートを起動できませんでした"
STARTUP_ERROR_TEXT = (
    "予期しないエラーが発生しました。\n"
    "内容は下のフォルダの gui_error.log に書き出されました。\n{folder}"
)
SETUP_ERROR_TITLE = "セットアップが完了していません"
SETUP_ERROR_TEXT = (
    "必要なライブラリが見つかりません。\n"
    f"{WHO_TO_ASK}\n\n"
    "直す場合は、アプリのフォルダで次のコマンドを実行します：\n\n"
    f"{FIX_COMMAND}"
)
