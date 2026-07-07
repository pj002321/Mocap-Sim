"""수신호 구독 → 기계 속도 명령 변환 노드.

인식 프로젝트(Mocap-Sample)가 rosbridge로 발행하는 /hand_signal(std_msgs/String,
JSON: {"signal": "stop", "confidence": 0.93, "timestamp": ...})을 구독해서
Gazebo 기계의 /cmd_vel(geometry_msgs/Twist)로 변환한다.

안전 규칙:
    - "stop" / "unknown"(인식 불가) → 즉시 정지
    - "idle"(신호 없음) → 직전 명령 유지
    - 하트비트 타임아웃(기본 2초, 인식기가 죽거나 연결 끊김) → 즉시 정지
"""

import json
import math

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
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
        self.timeout = self.get_parameter("heartbeat_timeout").value

        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.create_subscription(String, "/hand_signal", self.on_signal, 10)
        self.create_timer(0.2, self.check_heartbeat)  # 5Hz 안전 감시

        self.last_msg_time = self.get_clock().now()
        self.current = Twist()  # 시작은 정지
        self.stopped_by_timeout = False
        self.get_logger().info("수신호 대기 중: /hand_signal → /cmd_vel")

    def on_signal(self, msg: String) -> None:
        self.last_msg_time = self.get_clock().now()
        self.stopped_by_timeout = False
        try:
            signal = json.loads(msg.data)["signal"]
        except (json.JSONDecodeError, KeyError):
            self.get_logger().warning(f"잘못된 메시지 무시: {msg.data!r}")
            return

        mapped = SIGNAL_MAP.get(signal, (0.0, 0.0))  # 모르는 신호도 정지
        if mapped is None:  # idle: 직전 명령 유지
            self.cmd_pub.publish(self.current)
            return
        twist = Twist()
        twist.linear.x, twist.angular.z = mapped
        if (twist.linear.x, twist.angular.z) != (self.current.linear.x, self.current.angular.z):
            self.get_logger().info(f"신호 '{signal}' → 속도 {twist.linear.x:.2f} m/s, "
                                   f"회전 {twist.angular.z:.2f} rad/s")
        self.current = twist
        self.cmd_pub.publish(twist)

    def check_heartbeat(self) -> None:
        """인식기 하트비트가 끊기면 무조건 정지한다."""
        elapsed = (self.get_clock().now() - self.last_msg_time).nanoseconds / 1e9
        if elapsed > self.timeout:
            if not self.stopped_by_timeout:
                self.get_logger().warning(f"하트비트 {self.timeout}초 초과 — 안전 정지")
                self.stopped_by_timeout = True
            self.current = Twist()
            self.cmd_pub.publish(self.current)


def main() -> None:
    rclpy.init()
    node = SignalListener()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
