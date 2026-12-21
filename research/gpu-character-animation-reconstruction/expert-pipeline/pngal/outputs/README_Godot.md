# PNGAL Godot import

This package contains sprite sheet PNG files, sequential PNG frames, and pngal_animation.json.
Import either the files under frames/ into SpriteFrames, or slice the sheets/ PNG files by the frame rectangles in the JSON.
Set the animation fps to the JSON fps.
Keep the texture background transparent and enable alpha-border fixing when edge artifacts appear.

Minimum support target: reproduce PNGAL exported frame animation. Layer rigs and runtime parameter editing are outside this package.
