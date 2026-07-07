# Mocap-Sim — 수신호 기반 공정 기계 시뮬레이터

인식 프로젝트([Mocap-Sample](../Mocap-Sample))가 발행하는 수신호(`/hand_signal`)를 받아
Gazebo 속 공정 기계가 반응(정지/감속/접근/회전)하는 ROS 2 시뮬레이션.

```
[Mocap-Sample, macOS/Windows]            [이 프로젝트, Ubuntu 24.04]
웹캠 → 수신호 인식 ──rosbridge(9090)──▶ /hand_signal → signal_listener → /cmd_vel → Gazebo 기계
```

## 요구 환경

Ubuntu 24.04 LTS + ROS 2 **Jazzy** + Gazebo **Harmonic** (기본 페어링). 두 가지 구축 경로:

| 경로 | 렌더링 | 비고 |
|---|---|---|
| **A. UTM/VMware VM (Apple Silicon Mac)** — 현재 검증된 구성 | CPU (`LIBGL_ALWAYS_SOFTWARE=1` 필수) | arm64 Ubuntu ISO 사용. 현재 워크로드엔 충분 |
| B. 네이티브 x86 PC + NVIDIA GPU — 추후 옵션 | 진짜 GPU | 센서 시뮬레이션 등 무거운 워크로드로 확장할 때 |

## 설치 (Ubuntu에서 1회)

```bash
# 0. (경로 B의 네이티브 + NVIDIA 머신에서만) GPU 드라이버 — VM에서는 건너뜀
# sudo ubuntu-drivers install && sudo reboot

# 1. (경로 A의 VM에서만) CPU 렌더링 강제 — 이거 없으면 Gazebo가 크래시남
echo 'export LIBGL_ALWAYS_SOFTWARE=1' >> ~/.bashrc && source ~/.bashrc

# 2. ROS 2 Jazzy
sudo apt install -y software-properties-common curl
sudo add-apt-repository universe
sudo curl -sSL https://raw.githubusercontent.com/ros/rosdistro/master/ros.key \
  -o /usr/share/keyrings/ros-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/ros-archive-keyring.gpg] \
  http://packages.ros.org/ros2/ubuntu $(. /etc/os-release && echo $UBUNTU_CODENAME) main" | \
  sudo tee /etc/apt/sources.list.d/ros2.list > /dev/null
sudo apt update
sudo apt install -y ros-jazzy-desktop ros-jazzy-ros-gz ros-jazzy-rosbridge-server \
                    python3-colcon-common-extensions

# 3. 빌드 (변경 없음)
cd Mocap-Sim
source /opt/ros/jazzy/setup.bash
colcon build
```

## 실행

```bash
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 launch signal_bridge sim.launch.py            # Gazebo GUI + 전체 스택
# GUI 없이: ros2 launch signal_bridge sim.launch.py headless:=true
```

실행되는 것: Gazebo(factory 월드 + 차동구동 기계) / ROS-Gazebo 브리지 / rosbridge 서버(9090) / 신호 변환 노드

## 인식기 연결 (macOS/Windows 쪽에서)

```bash
# Mocap-Sample 저장소에서
.venv/bin/python -m src.inference.predict --publish rosbridge \
    --rosbridge-url ws://<우분투머신IP>:9090
```

## 신호 → 기계 행동 매핑

| 신호 | 행동 |
|---|---|
| stop, unknown(인식 불가) | 즉시 정지 |
| slow | 0.1 m/s 감속 전진 |
| come | 0.4 m/s 접근 |
| back | -0.3 m/s 후진 |
| left_go / right_go | 선회 |
| idle | 직전 명령 유지 |
| (하트비트 2초 끊김) | **무조건 정지** (안전) |

매핑 수정: `src/signal_bridge/signal_bridge/signal_listener.py`의 `SIGNAL_MAP`

## 인식기 없이 테스트

```bash
# 가짜 수신호 발행 (기계가 전진해야 함)
ros2 topic pub -r 2 /hand_signal std_msgs/msg/String \
  '{data: "{\"signal\": \"come\", \"confidence\": 0.9, \"timestamp\": 0}"}'
# 정지 신호
ros2 topic pub -r 2 /hand_signal std_msgs/msg/String \
  '{data: "{\"signal\": \"stop\", \"confidence\": 0.9, \"timestamp\": 0}"}'
```
