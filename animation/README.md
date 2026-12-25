# The hammer scene

The animation at the top of my profile. There are no imported models, motion capture or video clips: `scene.py` builds the figure, the landscape, the lightning and the letters from code, animates them, and renders every frame with Blender's ray tracer.

## How it works

- **Figure:** each frame, joint positions are solved with two-bone inverse kinematics, so the feet stay planted and the hammer lands exactly on its mark. The body, armour and boots are then rebuilt around the joints as one fused surface.
- **Cloak:** a cloth simulation written in NumPy. It is pinned at the shoulders, moved by wind drag, and collides with the body and the ground.
- **Words:** each letter is its own object. The shockwave has a speed, so a letter turns only when the wave reaches it. The new letter arrives hot and cools to steel.
- **Ground:** the cracks are Voronoi cell edges that light up behind the wave.
- **Landscape:** the ridges are ridged fractal noise, paler with distance.
- **Finish:** `grade.py` adds glow and a filmic tone curve to the linear frames, and `pack.py` writes the animated WebP.

The design is original, loosely inspired by the hammer of old Norse myth.

## Render it

Needs Python 3.13.

```bash
pip install bpy numpy opencv-python-headless OpenEXR pillow
python scene.py --out test --only 19,36     # two test frames
python scene.py --out frames                # all 147 frames, about 45 minutes on 2 CPU cores
python grade.py frames graded
python pack.py graded thunder.webp thunder-still.png 80
```

To change the words, edit `WORDS` near the top of `scene.py`.

The font is [Montserrat](https://fonts.google.com/specimen/Montserrat) SemiBold, under the SIL Open Font License (`OFL.txt`).
