"""Архивирует завершённые выгрузки AnyLogic в отдельные книги на Fedora."""
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile

from gi.repository import Gio, GLib

source = (Path(sys.argv[1]) if len(sys.argv) > 1 else
          Path(__file__).with_name("latest.xlsx")).resolve()
archive = source.parent / "runs"
archive.mkdir(exist_ok=True)
last_version = None


def save():
    global last_version
    temp = None
    try:
        with source.open("rb") as src:
            stat = os.fstat(src.fileno())
            version = (stat.st_ino, stat.st_size, stat.st_mtime_ns)
            if version == last_version:
                return
            with NamedTemporaryFile(dir=archive, delete=False) as dst:
                temp = Path(dst.name)
                shutil.copyfileobj(src, dst)
        with ZipFile(temp) as book:
            if "xl/workbook.xml" not in book.namelist() or book.testzip():
                return
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
        output = archive / f"run_{stamp}.xlsx"
        os.link(temp, output)
        last_version = version
        print(output, flush=True)
    except (FileNotFoundError, BadZipFile):
        pass  # Следующее завершение записи снова вызовет save().
    except OSError as error:
        print(error, file=sys.stderr, flush=True)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def changed(monitor, file, other, event):
    completed = (Gio.FileMonitorEvent.CHANGES_DONE_HINT,
                 Gio.FileMonitorEvent.RENAMED, Gio.FileMonitorEvent.MOVED_IN)
    if event in completed and any(
        item and item.get_path() == str(source) for item in (file, other)
    ):
        save()


monitor = Gio.File.new_for_path(str(source.parent)).monitor_directory(
    Gio.FileMonitorFlags.WATCH_MOVES, None)
monitor.connect("changed", changed)
print(f"Ожидаю экспорт в {source}", flush=True)
save()
GLib.MainLoop().run()
