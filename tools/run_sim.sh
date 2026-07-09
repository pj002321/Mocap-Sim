#!/usr/bin/env bash
# 우분투 원클릭 실행: ROS 환경 → (증분) 빌드 → 시뮬레이터 + ROS 스택 일괄 실행.
#
#   ./tools/run_sim.sh                  # Gazebo GUI 포함 전체 스택
#   ./tools/run_sim.sh headless:=true   # GUI 없이 (인자는 launch로 그대로 전달)
#
# 파일 탐색기에서 더블클릭 → "프로그램으로 실행"으로도 동작한다.
set -e
cd "$(dirname "$0")/.."

# 렌더링 환경: 기본적으로 아무것도 강제하지 않는다.
#   Mesa 25.x부터는 VM에서도 자동 폴백이 잘 동작하며, 과거의 LIBGL_ALWAYS_SOFTWARE=1
#   강제가 오히려 EGL 세그폴트를 일으킨다 (2026-07-10 UTM VM에서 실측 확인).
#   구형 Mesa 등에서 화면이 깨지거나 죽으면 FORCE_SW=1 로 실행해 과거 방식을 쓴다.
if [ -n "${FORCE_SW:-}" ]; then
    export LIBGL_ALWAYS_SOFTWARE=1
    export QT_QPA_PLATFORM=xcb
    echo "[run_sim] FORCE_SW 지정 — 소프트웨어 렌더링 강제"
else
    # 과거 README가 ~/.bashrc에 넣게 했던 잔재가 남아 있으면 제거 (새 Mesa에서 크래시 원인)
    unset LIBGL_ALWAYS_SOFTWARE
fi

source /opt/ros/jazzy/setup.bash
colcon build   # 변경 없으면 수 초 만에 통과 (증분 빌드)
source install/setup.bash
exec ros2 launch signal_bridge sim.launch.py "$@"
