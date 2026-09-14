"""Тесты save_pid: запись PID текущего процесса в файл."""

from app.lib import save_pid


def test_save_pid_writes_current_pid(tmp_path):
    """PID текущего процесса записывается в указанный файл."""
    pidfile = tmp_path / "test.pid"

    save_pid.save_pid(str(pidfile))

    assert int(pidfile.read_text(encoding="utf-8")) == save_pid.os.getpid()


def test_save_pid_default_filename(tmp_path, monkeypatch):
    """Без аргумента используется pidfile.pid в текущем каталоге."""
    monkeypatch.chdir(tmp_path)

    save_pid.save_pid()

    assert int((tmp_path / "pidfile.pid").read_text(encoding="utf-8")) == save_pid.os.getpid()


def test_save_pid_io_error_is_logged_and_not_raised(tmp_path, caplog):
    """Ошибка записи не роняет процесс — логируется и проглатывается."""
    directory_file = tmp_path / "not-a-dir.pid"
    directory_file.mkdir()  # файл-каталог: open() упадёт с IsADirectoryError (OSError)

    with caplog.at_level("ERROR"):
        save_pid.save_pid(str(directory_file))

    assert any("Error writing PID" in rec.message for rec in caplog.records)
