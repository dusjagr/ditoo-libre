"""Compatibility shim for older setuptools editable installs."""
from setuptools import find_packages, setup

setup(
    name="ditoo-libre",
    version="0.1.0",
    packages=find_packages(include=["ditoo_libre*"]),
    entry_points={"console_scripts": ["ditoo-libre = ditoo_libre.cli:main"]},
)
