"""시뮬레이터 통합 실행: Gazebo + ROS-Gazebo 브리지 + rosbridge + 신호 변환 노드.

    ros2 launch signal_bridge sim.launch.py                # GUI 포함 (라이다 없음)
    ros2 launch signal_bridge sim.launch.py headless:=true
    ros2 launch signal_bridge sim.launch.py lidar:=true    # 라이다 월드 — 네이티브 GPU 전용
                                                           # (VM 소프트웨어 렌더링에서는 세그폴트)
"""

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition, UnlessCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node
import os


def generate_launch_description():
    worlds_dir = os.path.join(get_package_share_directory("signal_bridge"), "worlds")
    headless = LaunchConfiguration("headless")
    lidar = LaunchConfiguration("lidar")
    world = PythonExpression([
        f"'{worlds_dir}/' + ('factory_lidar.sdf' if '", lidar, "' == 'true' else 'factory.sdf')"
    ])

    return LaunchDescription([
        DeclareLaunchArgument("headless", default_value="false",
                              description="true면 Gazebo GUI 없이 물리 서버만 실행"),
        DeclareLaunchArgument("lidar", default_value="false",
                              description="true면 라이다 장착 월드 사용 (네이티브 GPU 전용)"),

        # Gazebo (GUI / 헤드리스)
        ExecuteProcess(cmd=["gz", "sim", "-r", world],
                       output="screen", condition=UnlessCondition(headless)),
        ExecuteProcess(cmd=["gz", "sim", "-r", "-s", world],
                       output="screen", condition=IfCondition(headless)),

        # ROS ↔ Gazebo 토픽 브리지
        #   /cmd_vel 양방향 / 오도메트리·라이다는 Gazebo→ROS 단방향
        #   (라이다 없는 월드에서는 /scan에 메시지가 안 흐를 뿐, 브리지는 무해)
        Node(
            package="ros_gz_bridge",
            executable="parameter_bridge",
            arguments=[
                "/cmd_vel@geometry_msgs/msg/Twist@gz.msgs.Twist",
                "/model/machine/odometry@nav_msgs/msg/Odometry[gz.msgs.Odometry",
                "/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan",
            ],
            remappings=[("/model/machine/odometry", "/odom")],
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
