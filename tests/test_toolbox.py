#!/usr/bin/env python3
"""ToolBox 单元测试

运行方式（无需 tkinter / Windows 库）：
    cd ToolBox && python3 -m pytest tests/ -v
或
    cd ToolBox && python3 tests/test_toolbox.py

依赖：pytest（可选，直接用 python3 跑也支持）
"""

import os
import sys
import json
import tempfile
import shutil
import configparser
import unittest
from pathlib import Path
from unittest import mock

# ---------------------------------------------------------------------------
# mock tkinter / Windows-only 库，使测试可以在任意 Linux 环境运行
# ---------------------------------------------------------------------------
def _install_mocks():
    tk_mock = mock.MagicMock()
    for cls in ("Frame", "Label", "Button", "Entry", "Radiobutton",
                "Canvas", "Scrollbar", "Toplevel", "PhotoImage"):
        setattr(tk_mock, cls, mock.MagicMock())
    tk_mock.StringVar.return_value = mock.MagicMock()
    tk_mock.BooleanVar.return_value = mock.MagicMock()
    tk_mock.DoubleVar.return_value = mock.MagicMock()
    tk_mock.Tk.return_value = mock.MagicMock()

    ttk_mock = mock.MagicMock()
    for cls in ("Treeview", "Style", "Frame", "Label", "Scale",
                "Combobox", "Panedwindow", "Scrollbar"):
        setattr(ttk_mock, cls, mock.MagicMock())

    mods = {
        "tkinter": tk_mock,
        "tkinter.ttk": ttk_mock,
        "tkinter.messagebox": mock.MagicMock(),
        "tkinter.filedialog": mock.MagicMock(),
        "tkinter.dnd": mock.MagicMock(),
        "windnd": mock.MagicMock(),
        "win32ui": None, "win32gui": None, "win32con": None,
        "win32com": mock.MagicMock(),
        "win32com.shell": mock.MagicMock(),
        "pywin32": mock.MagicMock(),
        "rarfile": None, "py7zr": None,
        "PIL": None, "PIL.Image": None, "PIL.ImageTk": None,
        "PIL.ImageDraw": None, "PIL.ImageFont": None,
    }
    for name, val in mods.items():
        sys.modules[name] = val

_install_mocks()

# 把项目根目录加入 sys.path
_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
class TestSizeUtils(unittest.TestCase):
    def test_bytes(self):
        from app.utils.size_utils import format_size
        self.assertEqual(format_size(512), "512 B")

    def test_kb(self):
        from app.utils.size_utils import format_size
        self.assertEqual(format_size(1024), "1.00 KB")

    def test_mb(self):
        from app.utils.size_utils import format_size
        self.assertEqual(format_size(1048576), "1.00 MB")


class TestTypeUtils(unittest.TestCase):
    def test_exe(self):
        from app.utils.type_utils import get_file_type_category
        self.assertEqual(get_file_type_category(".exe"), "可执行文件")

    def test_zip(self):
        from app.utils.type_utils import get_file_type_category
        self.assertEqual(get_file_type_category(".zip"), "压缩包")

    def test_py(self):
        from app.utils.type_utils import get_file_type_category
        self.assertEqual(get_file_type_category(".py"), "脚本文件")

    def test_reg(self):
        from app.utils.type_utils import get_file_type_category
        self.assertEqual(get_file_type_category(".reg"), "注册表")

    def test_unknown(self):
        from app.utils.type_utils import get_file_type_category
        self.assertEqual(get_file_type_category(".xyz"), "其他")


class TestIcons(unittest.TestCase):
    def test_zip_emoji(self):
        from app.utils.icons import get_icon_for_filetype
        self.assertEqual(get_icon_for_filetype("压缩包", ".zip"), "🗜️")

    def test_exe_emoji(self):
        from app.utils.icons import get_icon_for_filetype
        self.assertEqual(get_icon_for_filetype("可执行文件", ".exe"), "⚙️")

    def test_fallback(self):
        from app.utils.icons import get_icon_for_filetype
        self.assertEqual(get_icon_for_filetype("其他", ".xyz"), "📎")


# ---------------------------------------------------------------------------
# ConfigManager
# ---------------------------------------------------------------------------
class TestConfigManager(unittest.TestCase):
    def test_create_default_config(self):
        from app.config.config_manager import ConfigManager
        with tempfile.TemporaryDirectory() as tmp:
            ini_path = Path(tmp) / "ToolBox.ini"
            cm = ConfigManager.__new__(ConfigManager)
            cm.config_file = ini_path
            cm.config = configparser.ConfigParser()
            cm.create_default_config()
            self.assertTrue(cm.config.has_section("General"))
            self.assertEqual(cm.config["General"]["display_mode"], "grid")
            self.assertEqual(cm.config["Categories"]["count"], "0")
            self.assertTrue(cm.config.has_section("ToolAddedRecord"))
            self.assertTrue(cm.config.has_section("ToolInfo"))
            cm.save_config()
            self.assertTrue(ini_path.exists())

    def test_ensure_config_complete(self):
        from app.config.config_manager import ConfigManager
        with tempfile.TemporaryDirectory() as tmp:
            ini_path = Path(tmp) / "ToolBox.ini"
            cm = ConfigManager.__new__(ConfigManager)
            cm.config_file = ini_path
            cm.config = configparser.ConfigParser()
            cm.create_default_config()
            # 删除一个 key，再 ensure 应该补回来
            del cm.config["General"]["display_mode"]
            cm.ensure_config_complete()
            self.assertEqual(cm.config["General"]["display_mode"], "grid")


# ---------------------------------------------------------------------------
# archive_service 安全解压
# ---------------------------------------------------------------------------
class TestArchiveService(unittest.TestCase):
    def test_within_directory_ok(self):
        from app.services.archive_service import _is_within_directory
        self.assertTrue(_is_within_directory(Path("/tmp/a"), Path("/tmp/a/b")))

    def test_within_directory_reject_dotdot(self):
        from app.services.archive_service import _is_within_directory
        self.assertFalse(_is_within_directory(Path("/tmp/a"), Path("/tmp/a/../../etc")))


# ---------------------------------------------------------------------------
# tool_scanner
# ---------------------------------------------------------------------------
class TestToolScanner(unittest.TestCase):
    def test_record_tool_usage_increments(self):
        from app.services.tool_scanner import record_tool_usage
        app = mock.MagicMock()
        app.tools_record = {}
        for _ in range(3):
            record_tool_usage(app, "/tmp/x/tool.exe", "tool", "cat1")
        key = "cat1/tool"
        self.assertIn(key, app.tools_record)
        self.assertEqual(app.tools_record[key]["usage_count"], 3)
        self.assertEqual(app.tools_record[key]["name"], "tool")

    def test_scan_directory_non_recursive(self):
        from app.services.tool_scanner import scan_directory
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "test.exe").write_bytes(b"x" * 100)
            (d / "readme.txt").write_text("hello")
            (d / "skip.xyz").write_text("skip")
            (d / "sub").mkdir()
            (d / "sub" / "nested.exe").write_bytes(b"y")

            cp = configparser.ConfigParser()
            cp.add_section("ToolInfo")

            app = mock.MagicMock()
            app.config = cp
            app.tools_added_record = {}
            app.storage_path = str(d)
            app.config_manager = mock.MagicMock()

            tools = scan_directory(app, d, "test_cat")
            names = sorted(t["name"] for t in tools)
            self.assertIn("test", names, f"test.exe missing: {names}")
            self.assertIn("readme", names, f"readme.txt missing: {names}")
            self.assertNotIn("nested", names, "nested.exe should NOT appear (non-recursive)")


# ---------------------------------------------------------------------------
# tool_manager
# ---------------------------------------------------------------------------
class TestToolManager(unittest.TestCase):
    def _make_app(self):
        # 用 tempfile 构造跨平台路径
        self._tmp = tempfile.TemporaryDirectory()
        storage = str(Path(self._tmp.name) / "storage")
        config = {"ToolInfo": {}, "ToolAddedRecord": {}}
        app = mock.MagicMock()
        app.root = mock.MagicMock()
        app.config = config
        app.storage_path = storage
        app.config_manager = mock.MagicMock()
        app.refresh_tools = mock.MagicMock()
        app.tools_added_record = {}
        return app

    def tearDown(self):
        if hasattr(self, "_tmp"):
            self._tmp.cleanup()

    def test_rename_tool_writes_toolinfo(self):
        from app.utils import tool_manager
        import os
        app = self._make_app()
        # 用 os.path 构造跨平台绝对路径
        path = os.path.join(app.storage_path, "cat1", "tool.exe")
        with mock.patch.object(tool_manager, "_simple_input", return_value="新名称"):
            tool_manager.rename_tool(app, path, "tool")
        # ToolInfo key 是 normpath 后的绝对路径
        expected_key = os.path.normpath(path) + "_name"
        self.assertEqual(app.config["ToolInfo"].get(expected_key), "新名称", f"ToolInfo keys: {list(app.config['ToolInfo'].keys())}")
        app.config_manager.save_config.assert_called()
        app.refresh_tools.assert_called()

    def test_edit_note_writes_toolinfo(self):
        from app.utils import tool_manager
        import os
        app = self._make_app()
        path = os.path.join(app.storage_path, "cat1", "tool.exe")
        with mock.patch.object(tool_manager, "_simple_input", return_value="测试备注"):
            tool_manager.edit_note(app, path)
        expected_key = os.path.normpath(path) + "_note"
        self.assertEqual(app.config["ToolInfo"].get(expected_key), "测试备注", f"ToolInfo keys: {list(app.config['ToolInfo'].keys())}")

    def test_change_tool_icon_copies_file(self):
        from app.utils import tool_manager
        with tempfile.TemporaryDirectory() as tmp:
            tool_dir = Path(tmp)
            tool_exe = tool_dir / "tool.exe"
            tool_exe.write_bytes(b"x")
            ico_file = tool_dir / "myicon.ico"
            ico_file.write_bytes(b"fake ico")

            app = mock.MagicMock()
            app.root = mock.MagicMock()
            app.config = {"ToolInfo": {}}
            app.storage_path = str(tool_dir)
            app.config_manager = mock.MagicMock()
            app.refresh_tools = mock.MagicMock()

            with mock.patch.object(tool_manager, "filedialog") as mock_fd:
                mock_fd.askopenfilename.return_value = str(ico_file)
                tool_manager.change_tool_icon(app, str(tool_exe), "tool")

            self.assertTrue((tool_dir / "tool.ico").exists(), "tool.ico not created")


# ---------------------------------------------------------------------------
# display_manager
# ---------------------------------------------------------------------------
class TestDisplayManager(unittest.TestCase):
    def test_normalize_key_lower_and_separator(self):
        from app.ui.display_manager import _normalize_key
        # / → \\ 且 lower
        self.assertEqual(_normalize_key("A/B"), "a\\b")
        self.assertEqual(_normalize_key("a/b"), "a\\b")
        # 已经是反斜杠
        self.assertEqual(_normalize_key("A\\B"), "a\\b")

    def test_lookup_added_record_relative(self):
        from app.ui.display_manager import _build_record_index, _lookup_added_record
        app = mock.MagicMock()
        app.storage_path = "/tmp/storage"
        app.tools_added_record = {
            "cat1\\tool.exe": {
                "name": "tool", "version": "1.0", "add_time": "2024-01-01",
                "type": "可执行文件", "note": "n", "category": "cat1",
            }
        }
        idx = _build_record_index(app)
        rec = _lookup_added_record(app, "/tmp/storage/cat1/tool.exe", idx)
        self.assertIsNotNone(rec, "record not found")
        self.assertEqual(rec["version"], "1.0")


# ---------------------------------------------------------------------------
# category_service
# ---------------------------------------------------------------------------
class TestCategoryService(unittest.TestCase):
    def test_resolve_under_storage_ok(self):
        import os, tempfile
        from app.services.category_service import _resolve_under_storage
        with tempfile.TemporaryDirectory() as tmp:
            storage = str(Path(tmp) / "storage")
            os.makedirs(storage)
            inner = os.path.join(storage, "cat1")
            self.assertEqual(_resolve_under_storage(storage, inner), os.path.abspath(inner))

    def test_resolve_under_storage_reject_outside(self):
        import os, tempfile
        from app.services.category_service import _resolve_under_storage
        with tempfile.TemporaryDirectory() as tmp:
            storage = str(Path(tmp) / "storage")
            os.makedirs(storage)
            outside = str(Path(tmp) / "outside.txt")
            # 越界路径应回退到 storage 本身
            result = _resolve_under_storage(storage, outside)
            self.assertEqual(result, os.path.abspath(storage))


# ---------------------------------------------------------------------------
# 模块 import 冒烟测试（确认所有模块可导入）
# ---------------------------------------------------------------------------
class TestModuleImports(unittest.TestCase):
    def test_all_modules_importable(self):
        modules = [
            "app.config.config_manager",
            "app.models.tool",
            "app.utils.type_utils",
            "app.utils.size_utils",
            "app.utils.icons",
            "app.utils.file_utils",
            "app.utils.tool_manager",
            "app.utils.icon_utils",
            "app.services.tool_scanner",
            "app.services.category_service",
            "app.services.archive_service",
            "app.services.file_monitor",
            "app.services.display_service",
            "app.services.tool_record_service",
            "app.ui.main_window",
            "app.ui.category_panel",
            "app.ui.category_manager",
            "app.ui.tool_panel",
            "app.ui.display_manager",
            "app.ui.display_mode_manager",
            "app.ui.context_menu",
            "app.ui.dialogs",
            "app.ui.archive_manager",
            "app.ui.welcome_page",
            "app.app",
        ]
        for mod_name in modules:
            with self.subTest(module=mod_name):
                __import__(mod_name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
