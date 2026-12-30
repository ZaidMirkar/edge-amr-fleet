from glob import glob

from setuptools import setup

setup(
    name="edge_amr",
    version="1.0.0",
    packages=["edge_amr"],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/edge_amr"]),
        ("share/edge_amr", ["package.xml"]),
        ("share/edge_amr/launch", glob("launch/*.py")),
        ("share/edge_amr/config", glob("config/*.yaml")),
    ],
    entry_points={"console_scripts": ["agent = edge_amr.agent_node:main"]},
)
