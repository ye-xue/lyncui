import os

from setuptools import setup
from setuptools.command.build_py import build_py


class BuildPy(build_py):
    """Ship the root README inside the package so installed copies stay discoverable."""

    def run(self):
        super().run()
        dst = os.path.join(self.build_lib, "lyncui", "README.md")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        self.copy_file("README.md", dst)


setup(cmdclass={"build_py": BuildPy})
