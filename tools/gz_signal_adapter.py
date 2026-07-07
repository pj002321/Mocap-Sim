"""macOS 테스트용 어댑터: 인식기 UDP → Gazebo 토픽(/cmd_vel) 중계.

ROS 2가 없는 macOS에서 전체 체인을 테스트하기 위한 도구다. 최종 구성(Ubuntu)
에서는 rosbridge + signal_listener 노드가 이 역할을 한다 (매핑 규칙 동일).

    인식기(predict --publish udp) → UDP 5555 → 이 스크립트 → gz topic → 기계

사용법 (터미널 3개):
    1. gz sim -r src/signal_bridge/worlds/factory.sdf     # Gazebo (Mac 네이티브)
    2. python tools/gz_signal_adapter.py                  # 이 어댑터
    3. Mocap-Sample에서: .venv/bin/python -m src.inference.predict --publish udp

의존성 없음 (표준 라이브러리만). `gz` CLI가 PATH에 있어야 한다 (brew install gz-harmonic).
"""

import json
import math
import socket
import subprocess
import time

UDP_ADDR = ("127.0.0.1", 5555)
HEARTBEAT_TIMEOUT = 2.0  # 초 — 인식기가 죽으면 무조건 정지

# 신호 → (전진 m/s, 회전 rad/s). None은 직전 명령 유지.
# Ubuntu의 signal_listener.py SIGNAL_MAP과 동일하게 유지할 것.
SIGNAL_MAP = {
    "stop": (0.0, 0.0),
    "unknown": (0.0, 0.0),
    "slow": (0.1, 0.0),
    "come": (0.4, 0.0),
    "back": (-0.3, 0.0),
    "left_go": (0.2, math.radians(35)),
    "right_go": (0.2, math.radians(-35)),
    "idle": None,
}


def publish_twist(linear: float, angular: float) -> None:
    """gz CLI로 /cmd_vel에 Twist를 발행한다."""
    msg = f"linear: {{x: {linear}}}, angular: {{z: {angular}}}"
    subprocess.run(
        ["gz", "topic", "-t", "/cmd_vel", "-m", "gz.msgs.Twist", "-p", msg],
        check=False, capture_output=True,
    )


def main() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(UDP_ADDR)
    sock.settimeout(0.5)
    print(f"UDP {UDP_ADDR[0]}:{UDP_ADDR[1]} 수신 대기 → gz 토픽 /cmd_vel 중계")
    print("인식기를 --publish udp 로 실행하세요. 종료: Ctrl+C")

    current = (0.0, 0.0)
    last_rx = time.monotonic()
    timed_out = False
    publish_twist(*current)  # 시작은 정지

    while True:
        try:
            data, _ = sock.recvfrom(4096)
        except socket.timeout:
            # 하트비트 감시: 수신이 끊기면 정지
            if time.monotonic() - last_rx > HEARTBEAT_TIMEOUT and not timed_out:
                print(f"하트비트 {HEARTBEAT_TIMEOUT}초 초과 — 안전 정지")
                current = (0.0, 0.0)
                publish_twist(*current)
                timed_out = True
            continue

        last_rx = time.monotonic()
        timed_out = False
        try:
            signal = json.loads(data.decode("utf-8"))["signal"]
        except (json.JSONDecodeError, KeyError, UnicodeDecodeError):
            continue

        mapped = SIGNAL_MAP.get(signal, (0.0, 0.0))  # 모르는 신호도 정지
        if mapped is None:  # idle: 직전 명령 유지
            continue
        if mapped != current:
            print(f"신호 '{signal}' → 속도 {mapped[0]:.2f} m/s, 회전 {mapped[1]:.2f} rad/s")
            current = mapped
            publish_twist(*current)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        publish_twist(0.0, 0.0)  # 종료 시에도 기계는 정지 상태로
        print("\n종료 — 기계 정지 명령 전송됨")
