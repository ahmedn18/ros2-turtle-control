import os
from glob import glob

from setuptools import find_packages, setup

package_name = 'turtle_control'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'),
            glob('launch/*.launch.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Ahmed Nader',
    maintainer_email='ahmed.naderadly@proton.me',
    description='Keyboard teleop and colour-sensor perception for turtlesim.',
    license='MIT',
    entry_points={
        'console_scripts': [
            'turtle_controller = turtle_control.turtle_controller:main',
        ],
    },
)
