"""네이버 쿠키 교체 도구(scripts/set_naver_cookie.py) — 형식 검사·.env 교체·비밀 값 비출력 (2026-12-02)."""
import importlib.util
import os
import stat
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(HERE, "scripts", "set_naver_cookie.py")
spec = importlib.util.spec_from_file_location("set_naver_cookie", SCRIPT)
snc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(snc)

SES = "AAAA1111bbbb2222cccc3333dddd4444eeee5555ffff6666gggg7777hhhh8888+/=="
AUT = "ZZZZ9999yyyy8888xxxx7777wwww6666vvvv5555uuuu4444tttt3333ssss2222"
ENV = (
    "OPENAI_API_KEY=sk-test\n"
    "# 주석 NAVER_COOKIE_NID_SES=이건무시\n"
    "NAVER_COOKIE_NID_AUT=oldaut_oldaut_oldaut_oldaut_oldaut_oldaut_oldaut\n"
    "NAVER_COOKIE_NID_SES=oldses_oldses_oldses_oldses_oldses_oldses_oldses\n"
    "NAVER_COOKIE_NID_SES_BACKUP=backupses_backupses_backupses_backupses\n"
    "NAVER_COOKIE_NID_SES_ISSUED=2026-10-25\n"
    "NAVER_COOKIE_NID_AUT_ISSUED=2026-10-25\n"
    "OTHER=1\n"
)


def test_parse_accepts_the_three_input_shapes():
    assert snc.parse_input(SES + "\n") == {"NID_SES": SES}
    assert snc.parse_input(f"NID_SES={SES}\nNID_AUT={AUT}\n") == {"NID_SES": SES, "NID_AUT": AUT}
    tab = f"NID_SES\t{SES}\t.naver.com\t/\t2027-01-01\t604\n"                 # 개발자도구 행 복사
    assert snc.parse_input(tab) == {"NID_SES": SES}
    assert snc.parse_input(f"\r\nNID_SES={SES}\r\n\r\n") == {"NID_SES": SES}   # 윈도 줄바꿈·빈 줄


@pytest.mark.parametrize("bad", [
    "", "   \n", "NID_AUT=" + AUT + "\n",                       # NID_SES 없음
    "NID_SES=short", "NID_SES=" + "a" * 19,                     # 너무 짧음
    "NID_SES=" + SES + ";", 'NID_SES="' + SES + '"',            # 세미콜론·따옴표
    "NID_SES=has space in value_____________", "NID_XYZ=" + SES,   # 공백·미지원 이름
    f"NID_SES={SES}\nNID_SES={SES}\n",                          # 중복
    "Cookie: NID_SES=" + SES,                                    # 헤더 통째로
])
def test_parse_rejects_bad_input(bad):
    with pytest.raises(snc.CookieInputError):
        snc.parse_input(bad)


def test_apply_replaces_only_the_target_lines_and_dates():
    out = snc.apply_to_env(ENV, {"NID_SES": SES}, "2026-12-02")
    lines = out.split("\n")
    assert f"NAVER_COOKIE_NID_SES={SES}" in lines and "NAVER_COOKIE_NID_SES_ISSUED=2026-12-02" in lines
    assert "NAVER_COOKIE_NID_AUT=oldaut_oldaut_oldaut_oldaut_oldaut_oldaut_oldaut" in lines      # AUT 는 그대로
    assert "NAVER_COOKIE_NID_AUT_ISSUED=2026-10-25" in lines
    assert "NAVER_COOKIE_NID_SES_BACKUP=backupses_backupses_backupses_backupses" in lines        # 백업 쿠키 불변
    assert "OPENAI_API_KEY=sk-test" in lines and "OTHER=1" in lines
    assert "# 주석 NAVER_COOKIE_NID_SES=이건무시" in lines                                       # 주석 줄 불변
    assert [l for l in lines if l.startswith("NAVER_COOKIE_NID_SES=")] == [f"NAVER_COOKIE_NID_SES={SES}"]
    # 다른 줄의 개수·순서가 그대로다
    assert len(out.split("\n")) == len(ENV.split("\n"))


def test_apply_both_and_append_when_missing_and_dedupe():
    out = snc.apply_to_env(ENV, {"NID_SES": SES, "NID_AUT": AUT}, "2026-12-02")
    assert f"NAVER_COOKIE_NID_AUT={AUT}" in out.split("\n") and "NAVER_COOKIE_NID_AUT_ISSUED=2026-12-02" in out.split("\n")
    fresh = snc.apply_to_env("OTHER=1\n", {"NID_SES": SES}, "2026-12-02").split("\n")
    assert fresh[:3] == ["OTHER=1", f"NAVER_COOKIE_NID_SES={SES}", "NAVER_COOKIE_NID_SES_ISSUED=2026-12-02"]
    dup = snc.apply_to_env("NAVER_COOKIE_NID_SES=a\nNAVER_COOKIE_NID_SES=b\n", {"NID_SES": SES}, "2026-12-02")
    assert dup.count("NAVER_COOKIE_NID_SES=") == 1


def _run(tmp_path, stdin, *args):
    env_file = tmp_path / ".env"
    if not env_file.exists():
        env_file.write_text(ENV, encoding="utf-8")
    proc = subprocess.run([sys.executable, SCRIPT, *args], input=stdin, capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "NAVER_COOKIE_ENV_PATH": str(env_file), "PYTHONIOENCODING": "utf-8"}, timeout=60)
    return proc, env_file


def test_cli_never_prints_the_secret_and_writes_600(tmp_path, monkeypatch):
    # 백업은 /root 에 만들어지므로 시험에서는 임시 폴더로 돌린다 — 쓰기 단계는 아래 dry-run·함수 시험으로 확인하고, 여기서는 출력만 본다
    proc, env_file = _run(tmp_path, f"NID_SES={SES}\nNID_AUT={AUT}\n", "--dry-run")
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0 and "형식 검사 통과" in out
    assert SES not in out and AUT not in out and SES[:12] not in out         # 값(앞부분 포함)이 출력되지 않는다
    assert snc.fingerprint(SES) in out                                         # 지문만 나온다
    assert env_file.read_text(encoding="utf-8") == ENV                         # dry-run 은 쓰지 않는다


def test_cli_rejects_without_writing_and_without_echoing(tmp_path):
    proc, env_file = _run(tmp_path, "NID_SES=bad value with spaces and ; semicolon\n")
    out = proc.stdout + proc.stderr
    assert proc.returncode == 2 and "아무것도 쓰지 않았습니다" in out
    assert "bad value" not in out
    assert env_file.read_text(encoding="utf-8") == ENV


def test_cli_refuses_when_cookie_is_unchanged(tmp_path):
    same = "oldses_oldses_oldses_oldses_oldses_oldses_oldses"
    proc, env_file = _run(tmp_path, f"NID_SES={same}\n")
    assert proc.returncode == 3 and "현재 값과 모두 같습니다" in proc.stdout
    assert env_file.read_text(encoding="utf-8") == ENV


def test_full_write_backs_up_replaces_and_keeps_600(tmp_path, monkeypatch):
    # 쓰기 단계를 끝까지 — 백업 위치만 임시 폴더로 돌리고 실제로 파일을 만들어 내용·권한을 확인한다
    import datetime
    import io
    import zoneinfo

    import utils.secure_write as sw

    env_file = tmp_path / ".env"
    env_file.write_text(ENV, encoding="utf-8")
    backups = tmp_path / "bk"
    backups.mkdir()
    monkeypatch.setattr(snc.time, "strftime", lambda fmt: "TS")
    real_atomic = sw.atomic_write_secret_file

    def redirect(path, text):
        if path.startswith("/root/"):
            path = str(backups / os.path.basename(path))
        real_atomic(path, text)

    monkeypatch.setattr(sw, "atomic_write_secret_file", redirect)
    monkeypatch.setenv("NAVER_COOKIE_ENV_PATH", str(env_file))
    monkeypatch.setattr(sys, "stdin", io.StringIO("NID_SES=" + SES + "\n"))
    assert snc.main([]) == 0
    new = env_file.read_text(encoding="utf-8")
    today = datetime.datetime.now(zoneinfo.ZoneInfo("Asia/Seoul")).date().isoformat()
    assert ("NAVER_COOKIE_NID_SES=" + SES) in new.split("\n")
    assert ("NAVER_COOKIE_NID_SES_ISSUED=" + today) in new.split("\n")
    bk = backups / "backend_env_backup_TS_cookie"
    assert bk.read_text(encoding="utf-8") == ENV                              # 백업은 교체 전 원본
    if os.name != "nt":
        assert stat.S_IMODE(os.stat(env_file).st_mode) == 0o600 and stat.S_IMODE(os.stat(bk).st_mode) == 0o600


def test_line_endings_are_preserved_exactly_in_backup_and_untouched_lines(tmp_path, monkeypatch):
    # 2026-12-02 실제 교체에서 .env가 2바이트 줄었다 — 텍스트 모드 읽기가 CRLF를 LF로 바꿨기 때문. 백업은 원본과 바이트 단위로 같아야 한다.
    import io

    import utils.secure_write as sw

    raw = (b"A=1\r\nNAVER_COOKIE_NID_SES=old_old_old_old_old_old_old_old\r\nB=2\nC=3\r\n"
           b"NAVER_COOKIE_NID_SES_ISSUED=2026-10-25\nD=4\n")
    env_file = tmp_path / ".env"
    env_file.write_bytes(raw)
    backups = tmp_path / "bk"
    backups.mkdir()
    monkeypatch.setattr(snc.time, "strftime", lambda fmt: "TS")
    real_atomic = sw.atomic_write_secret_file

    def redirect(path, text):
        if path.startswith("/root/"):
            path = str(backups / os.path.basename(path))
        real_atomic(path, text)

    monkeypatch.setattr(sw, "atomic_write_secret_file", redirect)
    monkeypatch.setenv("NAVER_COOKIE_ENV_PATH", str(env_file))
    monkeypatch.setattr(sys, "stdin", io.StringIO("NID_SES=" + SES + "\n"))
    assert snc.main([]) == 0
    assert (backups / "backend_env_backup_TS_cookie").read_bytes() == raw                 # 백업은 바이트 그대로
    new = env_file.read_bytes()
    assert new.startswith(b"A=1\r\n") and b"B=2\nC=3\r\n" in new and new.endswith(b"D=4\n")   # 건드리지 않은 줄의 줄바꿈 유지
    assert (b"NAVER_COOKIE_NID_SES=" + SES.encode() + b"\r\n") in new                     # 교체한 줄은 원래 줄바꿈(CRLF) 유지
    assert snc.apply_to_env("K=1\r\n", {"NID_SES": SES}, "2026-12-02").startswith("K=1\r\n")


def test_write_uses_the_secure_writer():
    src = open(SCRIPT, encoding="utf-8").read()
    assert "atomic_write_secret_file(env_path" in src and 'open(env_path, "w"' not in src
