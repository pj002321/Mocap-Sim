"""시뮬레이터 통합 실행: Gazebo + ROS-Gazebo 브리지 + rosbridge + 신호 변환 노드.

    ros2 launch signal_bridge sim.launch.py            # GUI 포함
    ros2 launch signal_bridge sim.launch.py headless:=true
"""

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition, UnlessCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
import os


def generate_launch_description():
    world = os.path.join(
        get_package_share_directory("signal_bridge"), "worlds", "factory.sdf"
    )
    headless = LaunchConfiguration("headless")

    return LaunchDescription([
        DeclareLaunchArgument("headless", default_value="false",
                              description="true면 Gazebo GUI 없이 물리 서버만 실행"),

        # Gazebo (GUI / 헤드리스)
        ExecuteProcess(cmd=["gz", "sim", "-r", world],
                       output="screen", condition=UnlessCondition(headless)),
        ExecuteProcess(cmd=["gz", "sim", "-r", "-s", world],
                       output="screen", condition=IfCondition(headless)),

        # ROS ↔ Gazebo 토픽 브리지 (/cmd_vel)
        Node(
            package="ros_gz_bridge",
            executable="parameter_bridge",
            arguments=["/cmd_vel@geometry_msgs/msg/Twist@gz.msgs.Twist"],
            output="screen",
        ),

        # rosbridge 웹소켓 서버 (인식 프로젝트가 접속하는 곳, 포트 9090)
        Node(
            package="rosbridge_server",
            executable="rosbridge_websocket",
            output="screen",
        ),

        # 수신호 → 속도 명령 변환
        Node(
            package="signal_bridge",
            executable="signal_listener",
            output="screen",
        ),
    ])
