from setuptools import setup

package_name = "signal_bridge"

setup(
    name=package_name,
    version="0.1.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{package_name}"]),
        (f"share/{package_name}", ["package.xml"]),
        (f"share/{package_name}/launch", ["launch/sim.launch.py"]),
        (f"share/{package_name}/worlds", ["worlds/factory.sdf", "worlds/factory_lidar.sdf"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    description="수신호(/hand_signal)를 기계 속도 명령(/cmd_vel)으로 변환",
    license="MIT",
    entry_points={
        "console_scripts": [
            "signal_listener = signal_bridge.signal_listener:main",
        ],
    },
)
