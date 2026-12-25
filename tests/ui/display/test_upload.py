"""Upload 文件上传组件测试。"""

from lyncui.core.events import DropFilesEvent, DropFilesInputEvent, EventType
from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Upload, Window


def _mount(upload, width=600, height=420):
    win = Window(title="t", width=width, height=height, children=[upload])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


def _make_file(tmp_path, name, content=b"x"):
    path = tmp_path / name
    path.write_bytes(content)
    return str(path)


class TestUploadFiles:
    def test_add_files_and_change_callback(self, tmp_path):
        changes = []
        upload = Upload(on_change=lambda files: changes.append(list(files)))
        _, runner = _mount(upload)
        try:
            a = _make_file(tmp_path, "a.txt")
            b = _make_file(tmp_path, "b.txt")
            added = upload.add_files([a, b])
            assert len(added) == 2
            assert [f.name for f in upload.file_list] == ["a.txt", "b.txt"]
            assert changes[-1][0].path == a
        finally:
            runner.teardown()

    def test_type_filter(self, tmp_path):
        rejected = []
        upload = Upload(accept=".png", on_reject=lambda path, reason: rejected.append(reason))
        _, runner = _mount(upload)
        try:
            ok = _make_file(tmp_path, "a.png")
            bad = _make_file(tmp_path, "b.txt")
            added = upload.add_files([ok, bad])
            assert [f.name for f in added] == ["a.png"]
            assert len(rejected) == 1 and "类型" in rejected[0]
        finally:
            runner.teardown()

    def test_size_limit(self, tmp_path):
        rejected = []
        upload = Upload(max_size=4, on_reject=lambda path, reason: rejected.append(reason))
        _, runner = _mount(upload)
        try:
            small = _make_file(tmp_path, "small.bin", b"123")
            big = _make_file(tmp_path, "big.bin", b"123456")
            upload.add_files([small, big])
            assert [f.name for f in upload.file_list] == ["small.bin"]
            assert len(rejected) == 1 and "大小" in rejected[0]
        finally:
            runner.teardown()

    def test_multiple_false(self):
        upload = Upload(multiple=False)
        _, runner = _mount(upload)
        try:
            upload.add_files(["C:/a.txt"])
            upload.add_files(["C:/b.txt"])
            assert [f.name for f in upload.file_list] == ["a.txt"]
        finally:
            runner.teardown()

    def test_deduplicate(self, tmp_path):
        upload = Upload()
        _, runner = _mount(upload)
        try:
            path = _make_file(tmp_path, "a.txt")
            upload.add_files([path])
            upload.add_files([path])
            assert len(upload.file_list) == 1
        finally:
            runner.teardown()

    def test_remove_and_clear(self, tmp_path):
        changes = []
        upload = Upload(on_change=lambda files: changes.append(len(files)))
        _, runner = _mount(upload)
        try:
            a = _make_file(tmp_path, "a.txt")
            b = _make_file(tmp_path, "b.txt")
            upload.add_files([a, b])
            assert upload.remove_file("a.txt") is True
            assert [f.name for f in upload.file_list] == ["b.txt"]
            upload.clear()
            assert upload.file_list == []
            assert changes[-1] == 0
            assert upload.remove_file("missing") is False
        finally:
            runner.teardown()


class TestUploadProgress:
    def test_progress_and_status(self):
        upload = Upload(file_list=[])
        _, runner = _mount(upload)
        try:
            upload.add_files(["C:/a.bin"])
            entry = upload.file_list[0]
            upload.set_progress(entry, 40)
            assert entry.progress == 40
            assert entry.status == "uploading"
            upload.set_progress(entry, 100)
            assert entry.status == "done"
            upload.set_progress(entry, 10, status="error")
            assert entry.status == "error"
        finally:
            runner.teardown()


class TestUploadDialog:
    def test_dialog_filters_semicolon_separated(self):
        upload = Upload(accept=".png, .JPG, txt, image/*")
        assert upload._dialog_filters() == [("允许的文件", "*.png;*.jpg;*.txt")]

    def test_dialog_filters_absent_without_extensions(self):
        assert Upload(accept="image/*")._dialog_filters() is None
        assert Upload()._dialog_filters() is None

    def test_open_dialog_passes_filters(self, monkeypatch):
        upload = Upload(accept=".png,.jpg")
        win, runner = _mount(upload)
        try:
            recorded = {}

            def fake_open_file(title="", filters=None, initial_dir="", multi_select=False, owner=None):
                recorded["filters"] = filters
                return None

            monkeypatch.setattr(win.system_dialogs._dialogs(), "open_file", fake_open_file)
            upload._open_dialog()
            assert recorded["filters"] == [("允许的文件", "*.png;*.jpg")]
        finally:
            runner.teardown()

    def test_mount_enables_window_file_drop(self):
        upload = Upload()
        win, runner = _mount(upload)
        try:
            assert win._platform_window.file_drop_enabled is True
        finally:
            runner.teardown()


class TestUploadDrop:
    def test_drop_dispatch(self, tmp_path):
        upload = Upload()
        win, runner = _mount(upload)
        try:
            path = _make_file(tmp_path, "drop.txt")
            event = DropFilesInputEvent(
                EventType.DROP_FILES,
                DropFilesEvent(files=[path], x=20, y=20),
                source=win.hwnd,
            )
            win.handle_event(event)
            runner.pump_frame()
            assert [f.name for f in upload.file_list] == ["drop.txt"]
        finally:
            runner.teardown()

    def test_drop_outside_ignored(self, tmp_path):
        upload = Upload()
        win, runner = _mount(upload)
        try:
            path = _make_file(tmp_path, "drop.txt")
            event = DropFilesInputEvent(
                EventType.DROP_FILES,
                DropFilesEvent(files=[path], x=590, y=400),
                source=win.hwnd,
            )
            win.handle_event(event)
            assert upload.file_list == []
        finally:
            runner.teardown()


class TestUploadAcceptAndHooks:
    def test_accept_mime_wildcard(self, tmp_path):
        rejected = []
        upload = Upload(accept="image/*", on_reject=lambda path, reason: rejected.append(reason))
        _, runner = _mount(upload)
        try:
            image = _make_file(tmp_path, "a.png")
            text = _make_file(tmp_path, "b.txt")
            added = upload.add_files([image, text])
            assert [f.name for f in added] == ["a.png"]
            assert len(rejected) == 1 and "类型" in rejected[0]
        finally:
            runner.teardown()

    def test_accept_multiple_tokens(self, tmp_path):
        upload = Upload(accept=".png, .jpg")
        _, runner = _mount(upload)
        try:
            png = _make_file(tmp_path, "a.png")
            jpg = _make_file(tmp_path, "b.jpg")
            txt = _make_file(tmp_path, "c.txt")
            added = upload.add_files([png, jpg, txt])
            assert [f.name for f in added] == ["a.png", "b.jpg"]
        finally:
            runner.teardown()

    def test_before_upload_rejection(self, tmp_path):
        rejected = []
        seen = []

        def before_upload(file):
            seen.append(file.name)
            return file.name != "block.txt"

        upload = Upload(before_upload=before_upload, on_reject=lambda path, reason: rejected.append(reason))
        _, runner = _mount(upload)
        try:
            ok = _make_file(tmp_path, "pass.txt")
            bad = _make_file(tmp_path, "block.txt")
            added = upload.add_files([ok, bad])
            assert [f.name for f in added] == ["pass.txt"]
            assert seen == ["pass.txt", "block.txt"]
            assert len(rejected) == 1 and "before_upload" in rejected[0]
        finally:
            runner.teardown()

    def test_before_upload_none_accepts(self, tmp_path):
        upload = Upload(before_upload=lambda file: None)
        _, runner = _mount(upload)
        try:
            path = _make_file(tmp_path, "a.txt")
            assert upload.add_files([path])
        finally:
            runner.teardown()

    def test_max_count_limits_files(self, tmp_path):
        rejected = []
        upload = Upload(max_count=2, on_reject=lambda path, reason: rejected.append(reason))
        _, runner = _mount(upload)
        try:
            paths = [_make_file(tmp_path, f"{i}.txt") for i in range(3)]
            upload.add_files(paths)
            assert [f.name for f in upload.file_list] == ["0.txt", "1.txt"]
            assert len(rejected) == 1 and "数量上限" in rejected[0]
        finally:
            runner.teardown()

    def test_file_list_initial_and_replacement(self, tmp_path):
        from lyncui.ui import UploadFile

        initial = [UploadFile(name="a.txt", path=_make_file(tmp_path, "a.txt"))]
        upload = Upload(file_list=initial)
        _, runner = _mount(upload)
        try:
            assert [f.name for f in upload.file_list] == ["a.txt"]
            upload.file_list = []
            assert upload.file_list == []
        finally:
            runner.teardown()

    def test_show_upload_list_false_hides_rows(self, tmp_path):
        upload = Upload(show_upload_list=False)
        _, runner = _mount(upload)
        try:
            path = _make_file(tmp_path, "hidden.txt")
            upload.add_files([path])
            ctx = runner.pump_frame()
            assert "hidden.txt" not in ctx.texts()
            assert upload.get_preferred_size()[1] == upload._drop_height + upload._pad
        finally:
            runner.teardown()


class TestUploadRender:
    def test_renders_drop_zone_and_rows(self, tmp_path):
        upload = Upload()
        _, runner = _mount(upload)
        try:
            path = _make_file(tmp_path, "render.txt")
            upload.add_files([path])
            ctx = runner.pump_frame()
            assert "点击或拖拽文件到此区域" in ctx.texts()
            assert "render.txt" in ctx.texts()
        finally:
            runner.teardown()

    def test_remove_button_click(self, tmp_path):
        upload = Upload()
        _, runner = _mount(upload)
        try:
            path = _make_file(tmp_path, "remove.txt")
            upload.add_files([path])
            runner.pump_frame()
            x, y, w, h = upload._remove_rects[0]
            runner.click(int(x + w / 2), int(y + h / 2))
            assert upload.file_list == []
        finally:
            runner.teardown()
