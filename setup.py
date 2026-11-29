from setuptools import setup, find_packages

setup(
    name="x-growth-studio",
    version="1.0.0",
    description="High-Fidelity 𝕏 (Twitter) Autonomous Growth & Marketing Automation Studio",
    long_description=open("README.md", encoding="utf-8").read(),
    long_description_content_type="text/markdown",
    author="alqnOffical",
    url="https://github.com/alqnOffical/x-growth-studio",
    packages=find_packages(),
    py_modules=["app", "launcher"],
    include_package_data=True,
    package_data={
        "": ["ui/*", "ui/assets/*", "*.ico", "*.png", ".env.example"],
    },
    install_requires=[
        "playwright>=1.40.0",
        "cryptography>=41.0.0",
        "requests>=2.31.0",
        "pillow>=10.0.0",
    ],
    entry_points={
        "console_scripts": [
            "xgrowth = app:run_app",
            "xgrowth-server = app:run_app",
            "xgrowth-launcher = launcher:main",
        ],
    },
    python_requires=">=3.9",
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
    ],
)
