"""수신호 구독 → 기계 속도 명령 변환 노드.

인식 프로젝트(Mocap-Sample)가 rosbridge로 발행하는 /hand_signal(std_msgs/String,
JSON: {"signal": "stop", "confidence": 0.93, "timestamp": ...})을 구독해서
Gazebo 기계의 /cmd_vel(geometry_msgs/Twist)로 변환한다.

안전 규칙:
    - "stop" / "unknown"(인식 불가) → 즉시 정지
    - "idle"(신호 없음) → 직전 명령 유지
    - 하트비트 타임아웃(기본 2초, 인식기가 죽거나 연결 끊김) → 즉시 정지
    - 구역 감속: 위험 구역(<1m) 전진 금지, 경고 구역(<2m) 감속 — 신호가 뭐라 하든
      전진 속도는 구역 상한을 넘지 못한다 (속도 = min(신호, 구역)).
      신호(사람의 의도)와 구역(물리적 안전)을 독립 방어선으로 두는 구조.

전방 거리 소스 (라이다 우선, 없으면 오도메트리):
    - /scan (라이다, factory_lidar.sdf + lidar:=true) — 실측. 네이티브 GPU 전용
    - /odom + 장애물 좌표 파라미터 (기본 월드) — 시뮬 ground truth 기하 계산.
      VM은 센서 렌더링이 불가능해 이 경로를 쓴다. 실기계 전환 시 라이다로 대체.
"""

import json
import math

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String

# 신호 → (전진 속도 m/s, 회전 속도 rad/s). None은 "직전 명령 유지".
SIGNAL_MAP = {
    "stop": (0.0, 0.0),
    "unknown": (0.0, 0.0),      # 인식 불가 = 안전 기본값(정지)
    "slow": (0.1, 0.0),
    "come": (0.4, 0.0),
    "back": (-0.3, 0.0),
    "left_go": (0.2, math.radians(35)),
    "right_go": (0.2, math.radians(-35)),
    "idle": None,               # 직전 상태 유지
}


class SignalListener(Node):
    def __init__(self) -> None:
        super().__init__("signal_listener")
        self.declare_parameter("heartbeat_timeout", 2.0)
        self.declare_parameter("zone_danger", 1.0)    # 이 거리 미만이면 전진 금지 (m)
        self.declare_parameter("zone_warn", 2.0)      # 이 거리 미만이면 감속 (m)
        self.declare_parameter("warn_speed_cap", 0.1) # 경고 구역의 전진 속도 상한 (m/s)
        self.declare_parameter("front_sector_deg", 60.0)  # 전방 판정 부채꼴 (전체 각)
        # 오도메트리 경로용 장애물 목록 [x, y, 반경, ...] — 월드의 pallet 위치와 일치해야 함
        self.declare_parameter("obstacles", [4.0, 0.0, 0.7, 6.0, -2.0, 0.7])
        self.timeout = self.get_parameter("heartbeat_timeout").value
        self.zone_danger = self.get_parameter("zone_danger").value
        self.zone_warn = self.get_parameter("zone_warn").value
        self.warn_cap = self.get_parameter("warn_speed_cap").value
        self.front_sector = math.radians(self.get_parameter("front_sector_deg").value)
        flat = list(self.get_parameter("obstacles").value)
        self.obstacles = [tuple(flat[i : i + 3]) for i in range(0, len(flat) - 2, 3)]

        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.create_subscription(String, "/hand_signal", self.on_signal, 10)
        self.create_subscription(LaserScan, "/scan", self.on_scan, 10)
        self.create_subscription(Odometry, "/odom", self.on_odom, 10)
        self.create_timer(0.2, self.check_heartbeat)  # 5Hz 안전 감시

        self.last_msg_time = self.get_clock().now()
        self.desired = Twist()  # 신호가 요구하는 속도 (구역 제한 적용 전)
        self.front_dist = math.inf  # 전방 최근접 장애물 거리 (없으면 inf = 제한 없음)
        self.zone = "safe"
        self.last_scan_time = None  # 라이다 수신 이력 — 있으면 오도메트리보다 우선
        self.stopped_by_timeout = False
        self.get_logger().info("수신호 대기 중: /hand_signal → /cmd_vel (구역 감속 활성)")

    def speed_cap(self) -> float:
        """현재 구역의 전진 속도 상한. 후진·회전은 제한하지 않는다(라이다가 전방만 봄)."""
        if self.front_dist < self.zone_danger:
            return 0.0
        if self.front_dist < self.zone_warn:
            return self.warn_cap
        return math.inf

    def publish_cmd(self) -> None:
        """속도 = min(신호 속도, 구역 상한)을 적용해 발행한다."""
        twist = Twist()
        twist.linear.x = min(self.desired.linear.x, self.speed_cap())
        twist.angular.z = self.desired.angular.z
        self.cmd_pub.publish(twist)

    def on_signal(self, msg: String) -> None:
        self.last_msg_time = self.get_clock().now()
        self.stopped_by_timeout = False
        try:
            signal = json.loads(msg.data)["signal"]
        except (json.JSONDecodeError, KeyError):
            self.get_logger().warning(f"잘못된 메시지 무시: {msg.data!r}")
            return

        mapped = SIGNAL_MAP.get(signal, (0.0, 0.0))  # 모르는 신호도 정지
        if mapped is not None:  # idle(None)은 직전 명령 유지
            twist = Twist()
            twist.linear.x, twist.angular.z = mapped
            if (twist.linear.x, twist.angular.z) != (self.desired.linear.x, self.desired.angular.z):
                self.get_logger().info(f"신호 '{signal}' → 속도 {twist.linear.x:.2f} m/s, "
                                       f"회전 {twist.angular.z:.2f} rad/s")
            self.desired = twist
        self.publish_cmd()

    def update_front(self, dist: float) -> None:
        """전방 거리로 구역을 갱신하고, 구역이 바뀌면 즉시 재발행한다."""
        self.front_dist = dist
        zone = ("danger" if dist < self.zone_danger
                else "warn" if dist < self.zone_warn else "safe")
        if zone != self.zone:
            label = {"danger": "위험(전진 금지)", "warn": "경고(감속)", "safe": "안전"}[zone]
            self.get_logger().info(f"전방 {dist:.2f}m — {label} 구역")
            self.zone = zone
            self.publish_cmd()  # 이동 중 진입/이탈 시 신호를 기다리지 않고 즉시 반영

    def on_scan(self, msg: LaserScan) -> None:
        """라이다 실측: 전방 부채꼴의 최근접 거리."""
        self.last_scan_time = self.get_clock().now()
        half = self.front_sector / 2.0
        dists = [r for i, r in enumerate(msg.ranges)
                 if abs(msg.angle_min + i * msg.angle_increment) <= half
                 and math.isfinite(r) and r >= msg.range_min]
        self.update_front(min(dists) if dists else math.inf)

    def on_odom(self, msg: Odometry) -> None:
        """오도메트리 ground truth: 기계 위치·방향과 장애물 좌표로 전방 거리를 계산한다.
        라이다가 살아 있으면(최근 1초 내 /scan 수신) 실측에 양보한다."""
        if self.last_scan_time is not None and \
                (self.get_clock().now() - self.last_scan_time).nanoseconds < 1e9:
            return
        p = msg.pose.pose.position
        q = msg.pose.pose.orientation
        yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y),
                         1.0 - 2.0 * (q.y * q.y + q.z * q.z))
        half = self.front_sector / 2.0
        dists = []
        for ox, oy, radius in self.obstacles:
            dx, dy = ox - p.x, oy - p.y
            bearing = math.atan2(dy, dx) - yaw
            bearing = math.atan2(math.sin(bearing), math.cos(bearing))  # [-π, π] 정규화
            if abs(bearing) <= half:
                dists.append(max(math.hypot(dx, dy) - radius, 0.0))
        self.update_front(min(dists) if dists else math.inf)

    def check_heartbeat(self) -> None:
        """인식기 하트비트가 끊기면 무조건 정지한다."""
        elapsed = (self.get_clock().now() - self.last_msg_time).nanoseconds / 1e9
        if elapsed > self.timeout:
            if not self.stopped_by_timeout:
                self.get_logger().warning(f"하트비트 {self.timeout}초 초과 — 안전 정지")
                self.stopped_by_timeout = True
            self.desired = Twist()
            self.cmd_pub.publish(self.desired)


def main() -> None:
    rclpy.init()
    node = SignalListener()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()  # launch가 먼저 shutdown한 경우 중복 호출 에러 방지


if __name__ == "__main__":
    main()
