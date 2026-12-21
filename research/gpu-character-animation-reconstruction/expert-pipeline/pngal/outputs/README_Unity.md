# PNGAL Unity import

This package contains sprite sheet PNG files, sequential PNG frames, and pngal_animation.json.
Import either the files under frames/ as a frame animation, or slice the sheets/ PNG files by the frame rectangles in the JSON.
Create a looped AnimationClip at the JSON fps.
Use transparent import settings and enable alpha transparency handling to avoid edge artifacts.

Minimum support target: reproduce PNGAL exported frame animation. Layer rigs and runtime parameter editing are outside this package.
