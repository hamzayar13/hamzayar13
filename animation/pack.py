"""Pack graded PNG frames into a looping animated WebP, plus a still for reduced motion."""
import glob, sys
from PIL import Image
src, out, still, q = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
frames = [Image.open(p).convert("RGB") for p in sorted(glob.glob(src + "/*.png"))]
assert len(frames) == 147, len(frames)
cycle = [190] * 7 + [60] * 17 + [50] * 4 + [55] * 17 + [100] * 4        # ms; the calm part is held a little longer for reading
frames[0].save(out, save_all=True, append_images=frames[1:], duration=cycle * 3, loop=0, quality=q, method=6, minimize_size=False)
frames[6].save(still, optimize=True)
