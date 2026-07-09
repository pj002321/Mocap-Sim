#!/usr/bin/env bash
# 앱 런처 설치 (1회 실행): GNOME 앱 목록과 바탕화면에 'Mocap-Sim 시뮬레이터'
# 아이콘을 등록해서, 이후로는 터미널 없이 더블클릭으로 시뮬레이터를 실행하게 한다.
# 아이콘 우클릭 메뉴에 '헤드리스(GUI 없음)' 실행도 들어간다.
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
chmod +x "$DIR/tools/run_sim.sh"

APP_DIR="$HOME/.local/share/applications"
mkdir -p "$APP_DIR"
APP="$APP_DIR/mocap-sim.desktop"

cat > "$APP" <<EOF
[Desktop Entry]
Type=Application
Name=Mocap-Sim 시뮬레이터
Comment=수신호 공정 기계 시뮬레이션 (Gazebo + ROS 2 일괄 실행)
Exec=$DIR/tools/run_sim.sh
Path=$DIR
Icon=applications-science
Terminal=true
Categories=Development;Science;
Actions=headless;

[Desktop Action headless]
Name=헤드리스 (GUI 없음)
Exec=$DIR/tools/run_sim.sh headless:=true
EOF

# 바탕화면 아이콘 (한국어/영어 로케일 모두 대응)
for DESK in "$HOME/바탕화면" "$HOME/Desktop"; do
    if [ -d "$DESK" ]; then
        cp "$APP" "$DESK/"
        chmod +x "$DESK/mocap-sim.desktop"
        # GNOME이 신뢰하는 런처로 표시 (미지원 환경이면 무시)
        gio set "$DESK/mocap-sim.desktop" metadata::trusted true 2>/dev/null || true
        echo "바탕화면 아이콘: $DESK/mocap-sim.desktop"
        break
    fi
done

update-desktop-database "$APP_DIR" 2>/dev/null || true
echo "설치 완료 — 실행 방법:"
echo "  · 바탕화면의 'Mocap-Sim 시뮬레이터' 더블클릭"
echo "  · 또는 활동(Super 키) → 'Mocap' 검색 → 클릭"
echo "  (바탕화면 아이콘이 물음표로 보이면: 우클릭 → '실행 허용' 한 번)"
