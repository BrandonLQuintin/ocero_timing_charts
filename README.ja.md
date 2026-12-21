# Timing Charts（タイミングチャート）

[English](README.md) | 日本語

**職場にAIコーディングツールがなくても使えるタイミングチャートメーカー — 必要なのはブラウザのチャットボット（Copilot web、ChatGPTなど）だけ。Windowsでは配布の `TimingCharts.exe` が使え、Pythonのインストールは不要です。**

AIが生成したタイミングチャート（デジタル波形＋アナログ曲線）をローカルでプレビューし、CSVに書き出します。`chatbot.md` のプロンプトを使ってチャットボットにチャートを説明し、返ってきたコードをアプリに貼り付けると、チェック・プレビュー・CSV保存ができます。アプリがネットワークに何かを送ることはありません。クリップボードにテキストを置くだけです。

## Windows：ダウンロードして使う

1. [Releases](https://github.com/BrandonLQuintin/ocero_timing_charts/releases) から `TimingCharts-<バージョン>-win-x64.zip` をダウンロードします。
2. zip を**すべて展開**します。`TimingCharts.exe` の横にある `_internal` フォルダはプログラムの一部です。exe だけを取り出したり、zip の中から直接実行したりすると起動しません。
3. `TimingCharts.exe` をダブルクリックします。

- **「Windows によって PC が保護されました」と出た場合** — このプログラムは電子署名をしていないためです。「詳細情報」を押してから「実行」を押してください。（管理者の方は、許可するアプリとして登録してもらうこともできます。）
- **ファイルの保存場所** — チャートとCSVは `%LOCALAPPDATA%\TimingCharts\timing_charts` に、`gui_error.log` はその一つ上の `%LOCALAPPDATA%\TimingCharts` に保存されます。一覧画面の「フォルダを開く」からチャートのフォルダを開けます。プログラムと同じ場所にすべて置きたい場合は、初回起動の前に `TimingCharts.exe` と同じ場所に空の `timing_charts` フォルダを作ってください。そこが使われます。
- **動作確認** — コマンド プロンプトで `start /wait TimingCharts.exe --smoke-test --result check.json` を実行すると、起動・チャートのチェック・CSV保存を試して終了します。`check.json` の `"ok"` が `true` なら、そのPCでは正常に動きます。（`start /wait` を付けないと、コマンド プロンプトはウィンドウのあるプログラムの終了を待ちません。）
- **exe が起動させてもらえない（会社のPCでブロックされる）** — 管理されたPCでは、身元の不明な実行ファイルを禁止していることがあります。管理者に許可を頼むか、下の[「ソースから実行する」](#ソースから実行するlinuxmacos-開発向け)方法（Python、仮想環境、`start_gui.bat`）を使ってください。同じプログラムが、exe なしで動きます。

## 構成

| ファイル/フォルダ | 役割 |
|------------------|------|
| `packaging/`     | Windows配布物の作り方：`TimingCharts.spec`（PyInstaller）、`timingcharts.py`（exeの起点）、`notices.py`、`README.txt`（zipに同梱） |
| `.github/workflows/` | `release.yml`（exeをビルドし、`v*` タグでドラフトのリリースを作成）、`ci.yml`（テスト） |
| `gui.py`, `gui/` | GUI：チャート一覧・チャットボット連携ウィザード・プレビュー |
| `chartworker.py` | GUIがチャートのチェック・描画・CSV保存に使う別プロセス |
| `chatbot.md`     | Copilotに貼り付けるプロンプト（冒頭の説明を参照） |
| `timing_charts/` | チャートごとに `timingchart_<名前>.py` を1つ（.gitignoreで除外） |
| `start_gui.bat`  | ソースから実行するときのWindows向けの起動（exe を実行できないPC向けの代替手段） |
| `charts.py`      | CUI（ソースから実行）：チャートの一覧表示・プレビュー・CSV保存 |
| `chartlib.py`    | チャートビルダー＋描画＋CSVエンジン |

## リリース手順（管理者向け）

exe は開発者のPCではなく、GitHub Actions（`.github/workflows/release.yml`）のWindows環境でビルドします（Windowsの実行ファイルはWindows上でしか作れないためです）。リポジトリが公開されている間は無料です。

1. `gui/__init__.py` の `__version__` にバージョンを書き、ドキュメントを更新します。
2. それに合うタグをpushします：`git tag -a v1.0.0 -m "First release" && git push origin v1.0.0`
3. ワークフローが exe をビルドし、スモークテストを実行し、`TimingCharts-<バージョン>-win-x64.zip` とその `.sha256` を**ドラフト**のリリースに添付します。
4. zip をWindows PCで試してから、Releases の画面でドラフトを公開します。

Actions の画面で「Run workflow」をブランチに対して実行すると、リリースを作らずに同じ zip を実行結果としてアップロードします。変更を試すときに使います。

## 使い方（GUI）

ウィンドウで一連の作業ができます。ターミナルは不要なので、初めての人にはこちらをおすすめします。

1. `TimingCharts.exe` をダブルクリックします（zip をすべて展開したもの。デスクトップにショートカットを作っておくと便利です）。
2. 「＋ 新しいチャートを作る」を押し、作りたいチャートの説明を書いて「次へ」。
3. 「コピー」を押し、使っているチャットボットに貼り付けて送信します。
4. 返ってきたコードをコピーし、アプリに戻って「次へ」→「貼り付け」→「チェックする」。
5. 「チャートができました！」と出たら完成です。「CSVを保存」で `timing_charts/<名前>.csv` に保存されます。

エラーが出たときは、画面の案内にしたがって「修正依頼をコピー」を押し、チャットボットに貼り付けてください。返ってきたコードをもう一度貼り付ければ、同じチャートが直ります。

一覧の画面では、チャートをクリックするとプレビューが開きます（ホイールで拡大、ドラッグで移動）。このほか、CSVの保存・画像の保存・削除、エラーのあるチャートの「直す」、作ったチャートの「変更する」ができます。一覧の「フォルダを開く」でチャートとCSVの保存場所が開きます。途中でウィンドウを閉じた場合も入力は残り、一覧の「編集中のチャートがあります」から再開できます。

## ソースから実行する（Linux・macOS、開発向け）

GUIをソースから使う場合、CUI（`charts.py`）を使う場合、開発する場合にのみ必要です。Python 3.10以上。

```bash
python -m venv .venv
. .venv/bin/activate            # Windows の cmd の場合: .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
```

`python gui.py` でウィンドウが開き、`python charts.py` がCUIです。Windows では `start_gui.bat` をダブルクリックすると、コンソール画面なしでウィンドウが開きます（デスクトップにショートカットを作っておくと便利です）。テストは `pip install -r requirements-dev.txt && python -m pytest` です。

Windowsでのメモ：

- `py` ランチャーを使う場合は `py -3.10 -m venv .venv`（インストール済みのどのバージョンでも動作します。3.10ぴったりである必要はありません）。
- PowerShell で有効にするには `.\.venv\Scripts\Activate.ps1` です。スクリプト実行ポリシーでブロックされる場合は、次を一度だけ実行してから再試行してください：`Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`
- プロンプトの先頭が `(.venv)` になっていれば仮想環境は有効です。なっていない場合は、そこで中止してください — このまま続けるとインストール先がグローバルPythonになってしまいます。
- GUIのライブラリ（PySide6）はサイズが大きいため、`pip install` に時間がかかることがあります。
- `python packaging/timingcharts.py` は、exe と同じ起点から起動します。

セットアップの確認：`python charts.py` でチャート一覧が表示され、番号を選ぶとプレビューウィンドウが開けばOKです。（チャートが1つもなければ一覧は空です — まずGUIか `chatbot.md` に従って最初の1つを作成してください。）

## 使い方（CUI）

1. `chatbot.md` の冒頭に従います：Copilotにチャートを説明し、プロンプトを貼り付け、結果を `timing_charts/timingchart_<名前>.py` として保存します。
2. `python charts.py` を実行します。
3. チャートの番号を入力するとプレビューウィンドウが開きます。
4. `Save to CSV? (y/n)` で `y` を入力すると `timing_charts/<名前>.csv` が保存されます。

## CSVフォーマット

ワイド形式：`time` 列＋信号ごとの列 — 信号が何個あっても各信号に1列ずつです。行はすべての遷移/サンプル時刻の和集合で、各値は信号が次に変化するまで保持される（ホールド）ため、どの列も `time` に対してExcelでそのままプロットできます。信号の最初の遷移より前は最初の値がさかのぼって繰り返され、最後の遷移より後は最後の値が範囲の終わりまで繰り返されます。

```csv
time,clk,sin
0,1,0.0
0.002,1,0.125333
0.004,1,0.24869
...
0.02,0,0.951057
```

## トラブルシューティング

**exe の場合**

- **「Windows によって PC が保護されました」と出る** — 電子署名をしていないためです。「詳細情報」→「実行」を押してください。
- **ダブルクリックしても起動しない／DLL がないというエラーが出る** — zip の展開が不完全か、zip の中から直接実行しています。zip を新しいフォルダにすべて展開し直してください。`_internal` フォルダが exe の横になければなりません。
- **「チャートをチェックする準備ができていません」と出る／起動直後にエラーが出る** — プログラムのファイルが足りないか、取り除かれています。ダイアログの「詳細」に見つからなかったものが出ます。zip を新しいフォルダにもう一度すべて展開し、セキュリティソフトがファイルを隔離していないか確認してください。（起動時の予期しないエラーは `%LOCALAPPDATA%\TimingCharts\gui_error.log` にも書き出されます。）
- **作ったチャートやCSVはどこにある？** — `%LOCALAPPDATA%\TimingCharts\timing_charts` です。一覧画面の「フォルダを開く」から開けます。
- **このPCでちゃんと動くか確かめたい** — `start /wait TimingCharts.exe --smoke-test --result check.json` を実行し、`check.json` を見てください。
- **「このアプリはブロックされました」と出る／会社のPCでは何も起こらない** — 管理されたPCのポリシーで、身元の不明な実行ファイルが禁止されています。管理者に許可を頼むか、ソースから実行する方法（仮想環境をセットアップしてから `start_gui.bat`）を使ってください。

**ソースから実行している場合**

- **一覧でチャートに ✗ エラーが表示される** — ファイルが不正です。エラーメッセージをそのままCopilotのチャットに貼り、ファイル全体の再生成を依頼してください。
- **GUIが起動しない、または起動直後にエラーが出る** — アプリのフォルダにある `gui_error.log` に内容が書かれています。GUIのライブラリ PySide6 が入っていない場合にこのようになります。仮想環境を有効にしてから（「ソースから実行する」参照）、`pip install -r requirements.txt` を実行し直してください。
- **`python` が認識されない** — `py` ランチャーを使うか、「Add to PATH」を有効にしてPythonを再インストールしてください。
- **プレビューウィンドウが表示されない** — venvが有効か（プロンプト先頭の `(.venv)`）と、`pip install -r requirements.txt` の実行を確認してください。非対話バックエンドに関する警告が出る場合は、tkinterなしでPythonがインストールされています。「tcl/tk and IDLE」オプションにチェックを入れて再インストールしてください。
- **パイプ/リダイレクト時に ✓/✗ が `?` になる** — Python ≤3.14 では出力が実コンソールでない場合、ANSIコードページにフォールバックします。`PYTHONUTF8=1` を設定するか、Python 3.15+ を使用してください。
