"""Mac 데모 런처: Gazebo 서버 → GUI → 어댑터 → 인식기를 순서대로 실행한다.

macOS는 gz sim의 서버/GUI를 한 프로세스로 못 띄우는 제약이 있어(gz-sim#44)
구성 요소가 4개인데, 이 스크립트가 순서 보장과 일괄 종료를 대신한다.

    python3 tools/run_demo_mac.py

종료: 인식기 창에서 q (또는 이 터미널에서 Ctrl+C) → 전부 함께 정리된다.
"""

import subprocess
import sys
import time
from pathlib import Path

SIM_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_ROOT = SIM_ROOT.parent / "Mocap-Sample"
WORLD = SIM_ROOT / "src" / "signal_bridge" / "worlds" / "factory.sdf"
VENV_PY = SAMPLE_ROOT / ".venv" / "bin" / "python"


def wait_for_server(timeout: float = 30.0) -> bool:
    """Gazebo 서버가 /cmd_vel 토픽을 열 때까지 기다린다."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = subprocess.run(["gz", "topic", "-l"], capture_output=True, text=True)
        if "/cmd_vel" in result.stdout:
            return True
        time.sleep(1)
    return False


def main() -> int:
    if not VENV_PY.exists():
        print(f"인식 프로젝트 venv가 없습니다: {VENV_PY}")
        return 1

    procs: list[tuple[str, subprocess.Popen]] = []

    def spawn(name: str, cmd: list, **kw) -> subprocess.Popen:
        p = subprocess.Popen(cmd, **kw)
        procs.append((name, p))
        print(f"[demo] {name} 시작 (pid {p.pid})")
        return p

    try:
        spawn("Gazebo 서버", ["gz", "sim", "-s", "-r", str(WORLD)])
        print("[demo] 서버 준비 대기...")
        if not wait_for_server():
            print("[demo] Gazebo 서버가 준비되지 않았습니다. 종료합니다.")
            return 1

        spawn("Gazebo GUI", ["gz", "sim", "-g"])
        spawn("신호 어댑터", [sys.executable, str(SIM_ROOT / "tools" / "gz_signal_adapter.py")])

        print("[demo] 인식기 시작 — 웹캠 창에서 q를 누르면 전체가 종료됩니다")
        recognizer = spawn(
            "인식기",
            [str(VENV_PY), "-m", "src.inference.predict", "--publish", "udp"],
            cwd=str(SAMPLE_ROOT),
        )
        recognizer.wait()  # 인식기가 닫히면 데모 종료
        return 0

    except KeyboardInterrupt:
        return 0
    finally:
        print("\n[demo] 정리 중...")
        for name, p in reversed(procs):
            if p.poll() is None:
                p.terminate()
        time.sleep(1)
        for name, p in procs:
            if p.poll() is None:
                p.kill()
        print("[demo] 전부 종료됨")


if __name__ == "__main__":
    sys.exit(main())
