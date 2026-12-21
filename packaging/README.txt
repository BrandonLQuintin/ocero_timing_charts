タイミングチャート（Windows 版）

■ 起動する
  TimingCharts.exe をダブルクリックします。
  「Windows によって PC が保護されました」と出たら、「詳細情報」を押してから
  「実行」を押します。（このプログラムは電子署名していないため、この警告が出ます。）

■ チャートを作る
  「＋ 新しいチャートを作る」から始めます。画面の案内にしたがって、使っている
  チャットボット（Copilot、ChatGPT など）にメッセージを貼り付け、返ってきたコードを
  アプリに貼り付けます。できたら「CSVを保存」で CSV が保存されます。

■ ファイルの保存場所
  チャートと CSV は、次のフォルダに保存されます。
      %LOCALAPPDATA%\TimingCharts\timing_charts
  アプリの一覧画面の「フォルダを開く」から開けます。
  gui_error.log は、その一つ上の %LOCALAPPDATA%\TimingCharts にあります。
  TimingCharts.exe と同じ場所に timing_charts というフォルダがある場合は、
  そちらが使われます。

■ 起動しないとき
  ・zip は必ず「すべて展開」してから使ってください。
    zip の中の exe を直接実行すると起動しません。
  ・TimingCharts.exe の横に _internal というフォルダがあるか確認してください。
  ・配布された zip を、新しいフォルダにもう一度すべて展開し直してください。
  ・セキュリティソフトがファイルを隔離していないか確認してください。
  ・わからない場合は、セットアップをした人に画面を見せてください。

■ 動作確認（セットアップをした人向け）
  コマンド プロンプトで次を実行すると、起動・チャートのチェック・CSV の保存を試して
  終わります（start /wait が終了を待ちます）。
      start /wait TimingCharts.exe --smoke-test --result check.json
  check.json の "ok" が true なら正常です。
