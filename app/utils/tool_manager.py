import os
import shutil
import subprocess
from tkinter import messagebox, filedialog, Toplevel, Frame, Label, Entry, Button, StringVar
from pathlib import Path


def _norm_key(key: str) -> str:
    return (key or "").replace("/", "\\").strip().lower()


def _get_rel_key(app, abs_path: str) -> str:
    """优先用相对 storage_path 的 key"""
    abs_path = str(abs_path)
    try:
        storage = getattr(app, "storage_path", None)
        if storage:
            rel = os.path.relpath(abs_path, str(storage))
            if not rel.startswith(".."):
                return rel
    except Exception:
        pass
    return abs_path


def _cleanup_records_for_path(app, abs_path: str):
    """同步清理三处记录：ToolAddedRecord + ToolInfo + tools_record.json"""
    abs_path = os.path.normpath(str(abs_path))
    rel_key = _get_rel_key(app, abs_path)
    k1 = _norm_key(rel_key)
    k2 = _norm_key(abs_path)

    # 1) ToolAddedRecord（ini）
    try:
        if hasattr(app, "config") and "ToolAddedRecord" in app.config:
            sec = app.config["ToolAddedRecord"]
            sec.pop(k1, None)
            sec.pop(k2, None)
            # 兼容原始未 lower 的情况
            sec.pop(rel_key, None)
            sec.pop(abs_path, None)
    except Exception:
        pass

    # 2) tools_added_record（内存）
    try:
        tar = getattr(app, "tools_added_record", None)
        if isinstance(tar, dict):
            tar.pop(k1, None)
            tar.pop(k2, None)
            tar.pop(rel_key, None)
            tar.pop(abs_path, None)
    except Exception:
        pass

    # 3) ToolInfo（ini：绝对路径 key）
    try:
        if hasattr(app, "config") and "ToolInfo" in app.config:
            info = app.config["ToolInfo"]
            info.pop(abs_path + "_name", None)
            info.pop(abs_path + "_note", None)
    except Exception:
        pass

    # 4) tools_record.json（使用记录：按 path 匹配删除）
    try:
        tr = getattr(app, "tools_record", None)
        if isinstance(tr, dict) and tr:
            dead = []
            for rk, rv in tr.items():
                p = ""
                try:
                    p = rv.get("path", "")
                except Exception:
                    p = ""
                if p and os.path.normpath(p) == abs_path:
                    dead.append(rk)
            for rk in dead:
                tr.pop(rk, None)

            # 写回 json
            try:
                from ..services.tool_scanner import save_tools_record
                save_tools_record(app)
            except Exception:
                pass
    except Exception:
        pass

    # 保存 ini
    try:
        if hasattr(app, "config_manager"):
            app.config_manager.save_config()
    except Exception:
        pass


def run_tool(app, path):
    """运行工具"""
    if not os.path.exists(path):
        # ✅ 文件不存在：顺手清理记录（用户可能手动删了文件）
        _cleanup_records_for_path(app, path)
        messagebox.showerror("错误", "文件不存在，已清理对应记录。")
        try:
            app.refresh_tools()
        except Exception:
            pass
        return

    try:
        ext = Path(path).suffix.lower()
        if ext in ('.py', '.pyw'):
            subprocess.Popen([os.sys.executable, path], shell=False)
        else:
            os.startfile(path)
    except Exception as e:
        messagebox.showerror("运行失败", str(e))


def open_folder(path):
    folder = os.path.dirname(path)
    try:
        os.startfile(folder)
    except Exception as e:
        messagebox.showerror("打开失败", str(e))


def copy_path(root, path):
    try:
        root.clipboard_clear()
        root.clipboard_append(path)
        root.update()
        messagebox.showinfo("成功", "路径已复制到剪贴板！")
    except Exception as e:
        messagebox.showerror("失败", str(e))


def delete_tool(app, path, name):
    """删除工具（文件 + 记录同步删除）"""
    if not messagebox.askyesno("确认删除", f"确定删除：{name}？\n\n{path}"):
        return

    abs_path = os.path.normpath(str(path))

    # 先尝试删文件
    file_deleted = False
    try:
        if os.path.exists(abs_path):
            os.remove(abs_path)
            file_deleted = True
    except Exception as e:
        messagebox.showerror("删除失败", str(e))
        # 即便文件未删掉，也继续尝试清理记录（避免记录脏）
        file_deleted = False

    # 同步清理记录
    _cleanup_records_for_path(app, abs_path)

    # 删除自定义图标（同名 .ico/.png）
    try:
        tool_dir = Path(abs_path).parent
        tool_stem = Path(abs_path).stem
        for ext in ['.ico', '.png']:
            custom_icon = tool_dir / f"{tool_stem}{ext}"
            if custom_icon.exists():
                try:
                    custom_icon.unlink()
                except Exception:
                    pass
    except Exception:
        pass

    try:
        app.refresh_tools()
    except Exception:
        pass

    if file_deleted:
        messagebox.showinfo("成功", "工具已删除，记录已同步清理。")
    else:
        messagebox.showinfo("提示", "文件删除可能失败，但记录已同步清理。")


# ==================== 修改标题 / 备注 / 图标（context_menu 右键菜单） ====================

def _simple_input(app, title, default="", width=350):
    """弹出单行输入框，返回用户输入（取消返回 None）"""
    win = Toplevel(app.root)
    win.title(title)
    win.geometry(f"{width}x120")
    win.transient(app.root)
    win.grab_set()

    Label(win, text=title, font=("Microsoft YaHei", 10)).pack(pady=(10, 5))
    var = StringVar(value=default)
    entry = Entry(win, textvariable=var, width=30, font=("Microsoft YaHei", 10))
    entry.pack(pady=5)
    entry.focus()
    entry.select_range(0, 'end')

    result = [None]
    def _ok():
        result[0] = var.get().strip()
        win.destroy()
    Button(win, text="确定", width=8, command=_ok).pack(pady=10)
    win.bind("<Return>", lambda e: _ok())
    win.wait_window()
    return result[0]


def rename_tool(app, path, current_name=""):
    """右键 → 修改标题：将自定义名称写入 ToolInfo section"""
    new_name = _simple_input(app, f"修改工具名称（当前：{current_name or '默认'}）", default=current_name)
    if new_name is None:
        return
    abs_path = os.path.normpath(str(path))
    try:
        if "ToolInfo" not in app.config:
            app.config["ToolInfo"] = {}
        if new_name:
            app.config["ToolInfo"][abs_path + "_name"] = new_name
        else:
            # 清空则删除自定义名称，回退到文件名
            app.config["ToolInfo"].pop(abs_path + "_name", None)
        app.config_manager.save_config()
        app.refresh_tools()
        messagebox.showinfo("成功", f"工具名称已更新为：{new_name or '(恢复默认)'}")
    except Exception as e:
        messagebox.showerror("修改失败", str(e))


def edit_note(app, path):
    """右键 → 编辑备注：将备注写入 ToolInfo section"""
    # 读取当前备注
    abs_path = os.path.normpath(str(path))
    current_note = ""
    try:
        if hasattr(app, "config") and "ToolInfo" in app.config:
            current_note = app.config["ToolInfo"].get(abs_path + "_note", "")
    except Exception:
        pass

    new_note = _simple_input(app, "编辑工具备注", default=current_note, width=400)
    if new_note is None:
        return
    try:
        if "ToolInfo" not in app.config:
            app.config["ToolInfo"] = {}
        if new_note:
            app.config["ToolInfo"][abs_path + "_note"] = new_note
        else:
            app.config["ToolInfo"].pop(abs_path + "_note", None)
        # 同步更新 ToolAddedRecord 里的 note 字段
        try:
            rel_key = _get_rel_key(app, abs_path)
            norm_key = _norm_key(rel_key)
            tar = getattr(app, "tools_added_record", None)
            if isinstance(tar, dict) and norm_key in tar:
                tar[norm_key]["note"] = new_note
                # 写回 ini
                if "ToolAddedRecord" in app.config:
                    rec = tar[norm_key]
                    val = f"{rec.get('name','')}|{rec.get('category','')}|{rec.get('add_time','')}|{rec.get('type','')}|{new_note}|{rec.get('version','')}"
                    app.config["ToolAddedRecord"][norm_key] = val
        except Exception:
            pass
        app.config_manager.save_config()
        app.refresh_tools()
        messagebox.showinfo("成功", "备注已更新")
    except Exception as e:
        messagebox.showerror("修改失败", str(e))


def change_tool_icon(app, path, tool_name=""):
    """右键 → 修改图标：选择 .ico/.png 文件，放到工具同目录同名"""
    abs_path = os.path.normpath(str(path))
    tool_dir = Path(abs_path).parent
    tool_stem = Path(abs_path).stem

    # 选择图标文件
    icon_path = filedialog.askopenfilename(
        parent=app.root,
        title="选择图标文件",
        filetypes=[("图标文件", "*.ico *.png"), ("所有文件", "*.*")],
    )
    if not icon_path:
        return

    ext = Path(icon_path).suffix.lower()
    if ext not in ('.ico', '.png'):
        messagebox.showwarning("不支持", "请选择 .ico 或 .png 文件")
        return

    target = tool_dir / f"{tool_stem}{ext}"
    try:
        shutil.copy2(icon_path, target)
        # 删除其他格式的自定义图标，避免混淆
        other = tool_dir / f"{tool_stem}.ico" if ext == '.png' else tool_dir / f"{tool_stem}.png"
        if other.exists():
            other.unlink()
        app.refresh_tools()
        messagebox.showinfo("成功", f"自定义图标已保存：{target.name}")
    except Exception as e:
        messagebox.showerror("保存图标失败", str(e))

