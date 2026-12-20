"""Beam builds this source distribution and stages it on every worker."""
from setuptools import find_namespace_packages, setup

setup(
    name="just-married-streaming",
    version="1.0.0",
    packages=find_namespace_packages(include=["dataflow", "dataflow.*"]),
    python_requires=">=3.11",
)
