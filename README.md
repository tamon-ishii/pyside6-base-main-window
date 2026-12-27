# pyside6-base-main-window

PySide6 の `QMainWindow` を継承した、実務向けの再利用可能なベースウィンドウクラス (`BaseMainWindow`) です。

## 主な機能

- **多言語化（`.qm` ローカライズ）**
  - ソース文字列は標準英語、初回起動時はシステム言語（`QLocale.system()`）を自動選択し、該当翻訳がなければ英語へフォールバック
  - Qt 標準翻訳（`qtbase_*.qm`）、本パッケージ同梱の日本語翻訳（`base_window_ja.qm`）、アプリ固有 `.qm` の 3 層読み込み
  - 実行時の言語切替メニュー（`System Default` / `English` / `日本語` ...）と `retranslate_ui()` フック、**同一プロセス内の複数ウィンドウ間での言語状態・チェック状態の自動同期**
  - `*.qm` 自動検出（`auto_discover_languages=True`）および PyInstaller (`sys._MEIPASS`) パス解決対応
- **設定保存先（レジストリ / INI / ポータブル自動検出）**
  - `SettingsStorage.NATIVE`（Windows レジストリ / macOS plist / Linux conf）
  - `SettingsStorage.INI`（任意パスまたは `AppConfigLocation`）
  - `SettingsStorage.AUTO_PORTABLE`（実行ファイル横に `<application>.ini` があれば自動的に INI モード）
  - Base64 / JSON / 型付きゲッターにより INI 特有の型崩れを防止
  - **複数インスタンス起動対応**: INI ファイルへの更新時に `QLockFile` でプロセス間排他ロックを取得し、最新設定を `sync()` 再読込してマージ
- **ウィンドウ位置・ステート・Dock・Splitter 永続化 & レイアウトプリセット管理**
  - 終了時のウィンドウ位置・サイズ・Dock・ToolBar・登録済み `QSplitter` 状態の自動保存と復元
  - マルチモニター切断時の画面外防止ガード（最大化・フルスクリーン時は誤移動を防止）、マルチ DPI 環境向け初回 `showEvent` 遅延復元オプション（`defer_geometry_restore=True`）
  - `objectName` 未設定の `QDockWidget` / `QToolBar` に対する警告ログ、レイアウトバージョニング（`LAYOUT_VERSION`・非互換プリセットの無効化表示および一括削除 `purge_incompatible_layouts()`）
  - **名前付きレイアウトプリセットの保存・上書き更新・リネーム・選択・削除・デフォルト復元**
  - 削除・上書き不可の**標準（組み込み）プリセット**登録（`register_builtin_layout`）
  - プリセット適用後のユーザー変更検知（`(Modified)` 表示 / `layout_modified_changed` シグナル）
  - レイアウトプリセットの **JSON エクスポート / インポート**
  - 全 `QDockWidget` / `QToolBar` の表示切替メニュー自動生成（`attach_docks_menu` / `attach_toolbars_menu`）
- **最近読んだファイル（Recent Files）**
  - `attach_recent_files_menu()` でメニューに 1 行組み込み
  - 文言のカスタマイズ（タイトルのみ / 全項目）と `.qm` 翻訳連動
  - 重複排除・先頭移動・最大件数制限・`&1.`〜`&9.` アクセラレータ・同名ファイルの親フォルダ併記・ツールチップにフルパス表示
  - UNC / ネットワークドライブでのフリーズを防ぐ**クリック時存在チェック**と自動削除
- **テーマ切替**
  - Qt 6.5+ `QStyleHints.setColorScheme` による `System Default` / `Light` / `Dark` 切替と永続化
  - カスタム適用フック（`set_theme_applier()` / `theme_applier=`）で `Fusion` スタイル・QSS・`pyside6-dark-theme` 等の外部テーマとも連携可能
- **型チェック対応（PEP 561）**
  - `py.typed` マーカー同梱済み

## インストール

```bash
pip install -e .
```

開発・テスト用:

```bash
pip install -e ".[dev]"
```

## クイックスタート

```python
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDockWidget, QSplitter, QTextEdit

from pyside6_base_main_window import BaseMainWindow, SettingsStorage


class MyEditorWindow(BaseMainWindow):
    def __init__(self) -> None:
        super().__init__(
            organization="MyCompany",
            application="MyEditor",
            storage=SettingsStorage.INI,  # NATIVE / INI / AUTO_PORTABLE
            qm_sources=[("my_editor", Path(__file__).parent / "translations")],
            available_languages=[("en", "English"), ("ja", "日本語")],
        )
        self.resize(1000, 700)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setObjectName("main_splitter")
        splitter.addWidget(QTextEdit())
        splitter.addWidget(QTextEdit())
        self.setCentralWidget(splitter)
        self.register_splitter(splitter)

        self.dock_explorer = QDockWidget(self)
        self.dock_explorer.setObjectName("dock_explorer")
        self.dock_explorer.setWidget(QTextEdit())
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.dock_explorer)

        self.file_menu = self.menuBar().addMenu("")
        self.attach_recent_files_menu(self.file_menu)
        self.recent_file_requested.connect(self.open_file)

        self.view_menu = self.menuBar().addMenu("")
        self.attach_docks_menu(self.view_menu)
        self.attach_layout_menu(self.view_menu)

        self.settings_menu = self.menuBar().addMenu("")
        self.attach_language_menu(self.settings_menu)
        self.attach_theme_menu(self.settings_menu)

        # 初回翻訳・デフォルトレイアウト記録・前回状態復元を実行
        self.finalize_setup()

    def retranslate_ui(self) -> None:
        self.setWindowTitle(self.tr("My Editor"))
        self.dock_explorer.setWindowTitle(self.tr("Explorer"))
        self.file_menu.setTitle(self.tr("&File"))
        self.view_menu.setTitle(self.tr("&View"))
        self.settings_menu.setTitle(self.tr("&Settings"))
        # 文言カスタマイズ（英語ソースを書けば .qm で自動翻訳）
        self.recent_files.set_menu_title(self.tr("Recent Projects"))

    def open_file(self, path: str) -> None:
        self.add_recent_file(path)
```

完全な動作デモは [examples/demo_editor.py](examples/demo_editor.py) を参照してください。

```bash
python examples/demo_editor.py
```

## ローカライズファイル（`.ts` / `.qm`）の更新手順

コード内の文字列は英語リテラルで `self.tr("...")`（基底クラス／マネージャーでは `QCoreApplication.translate("Context", "...")`）として記述します。

```bash
# パッケージ本体の .ts を更新・コンパイル
pyside6-lupdate \
  src/pyside6_base_main_window/translation_manager.py \
  src/pyside6_base_main_window/recent_files.py \
  src/pyside6_base_main_window/layout_manager.py \
  src/pyside6_base_main_window/theme_manager.py \
  -ts src/pyside6_base_main_window/translations/base_window_ja.ts

pyside6-lrelease \
  src/pyside6_base_main_window/translations/base_window_ja.ts \
  -qm src/pyside6_base_main_window/translations/base_window_ja.qm
```

### PyInstaller でパッケージングする際の注意

- `translations/*.qm` を `--add-data` で同梱してください。`TranslationManager` は `sys._MEIPASS` 基準で相対パスを解決します。
- Qt 標準ダイアログ（`QMessageBox` / `QFileDialog`）の日本語化には `PySide6/Qt/translations/qtbase_ja.qm` が必要です。PyInstaller が自動収集しない場合は、同じ `translations` ディレクトリに `qtbase_ja.qm` を同梱してください（`TranslationManager` がフォールバック検出します）。

## テスト実行

```bash
QT_QPA_PLATFORM=offscreen pytest -v
```

## モジュール構成

| モジュール | 責務 |
| :--- | :--- |
| `base_main_window.py` | 各マネージャーを統合する `BaseMainWindow` ファサード |
| `settings_store.py` | Native / INI / Auto-Portable 抽象化と複数インスタンス向け `sync()` マージ |
| `translation_manager.py` | 3 層 `.qm` 読み込み・`QLocale` 管理・言語選択メニュー |
| `recent_files.py` | 最近開いたファイルの管理・メニュー構築・クリック時存在確認 |
| `layout_manager.py` | ジオメトリ / Dock / Splitter 保存・プリセット CRUD・JSON 入出力・Dock メニュー |
| `theme_manager.py` | System / Light / Dark テーマ切替と永続化 |

## License

MIT
