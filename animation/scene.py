"""A storm-lit warrior brings his hammer down and the words change.
Everything is built, simulated and rendered from code with Blender (bpy).

  python scene.py --out frames             all frames, as linear EXR
  python scene.py --out test --only 0,20   just those frames
"""
import argparse, math, random, os, time
import numpy as np
import bpy, bmesh
from mathutils import Matrix, Quaternion, Vector

ap = argparse.ArgumentParser()
ap.add_argument("--out", default="frames")
ap.add_argument("--only", default="")
ap.add_argument("--samples", type=int, default=24)
ap.add_argument("--scale", type=int, default=100)
A = ap.parse_args()

WORDS = [("SOFTWARE", "ENGINEER"), ("FULL STACK", "SYSTEMS"), ("MACHINE", "LEARNING")]
FONT = os.environ.get("THUNDER_FONT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "Montserrat-SemiBold.ttf"))
CYCLE, T_LIFT, T_BOLT, T_SLAM, T_HIT = 3.6, 1.0, 1.70, 2.05, 2.22
WAVE_SPEED = 15.0

# ---------------------------------------------------------------- timeline (seconds)
def cycle_times():
    t = [i * T_LIFT / 7 for i in range(7)]           # calm: few frames, held longer
    t += [T_LIFT + i * .06 for i in range(17)]       # rise and lightning
    t += [2.03, 2.08, 2.13, 2.18]                    # the blow
    t += [T_HIT + i * .055 for i in range(17)]       # impact and wave
    t += [3.2, 3.3, 3.4, 3.5]
    return t
TIMES = [(c, t) for c in range(len(WORDS)) for t in cycle_times()]

# ---------------------------------------------------------------- helpers
rnd = random.Random(7)
clamp = lambda x, a=0.0, b=1.0: max(a, min(b, x))
lerp = lambda a, b, u: a + (b - a) * u
def smooth(a, b, x):
    u = clamp((x - a) / (b - a)); return u * u * (3 - 2 * u)
def back(u, s=1.9):
    u = clamp(u) - 1; return u * u * ((s + 1) * u + s) + 1

bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
C = S.collection

def hexc(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c) + (1,)

def material(name, color, rough=.5, metal=0., emit=None, power=0., coat=0., sss=0., bump=0., bscale=8., sheen=0.):
    m = bpy.data.materials.new(name); m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    p = n["Principled BSDF"]
    p.inputs["Base Color"].default_value = hexc(color)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    p.inputs["Coat Weight"].default_value = coat
    p.inputs["Sheen Weight"].default_value = sheen
    if sss:
        p.inputs["Subsurface Weight"].default_value = sss
        p.inputs["Subsurface Radius"].default_value = (.2, .07, .04)
    if emit:
        p.inputs["Emission Color"].default_value = hexc(emit)
        p.inputs["Emission Strength"].default_value = power
    if bump:
        tc = n.new("ShaderNodeTexCoord"); nz = n.new("ShaderNodeTexNoise"); b = n.new("ShaderNodeBump")
        nz.inputs["Scale"].default_value = bscale; nz.inputs["Detail"].default_value = 5
        b.inputs["Strength"].default_value = bump; b.inputs["Distance"].default_value = .05
        l.new(tc.outputs["Object"], nz.inputs["Vector"]); l.new(nz.outputs[0], b.inputs["Height"])
        l.new(b.outputs[0], p.inputs["Normal"])
    return m

M = dict(
    skin=material("skin", "1d1512", .7),
    cloth=material("cloth", "101216", .9, bump=.35, bscale=40),
    cloak=material("cloak", "14171c", .88, sheen=.08, bump=.25, bscale=55),
    armor=material("armor", "30353c", .5, .9, bump=.25, bscale=16),
    edge=material("edge", "8b939d", .28, 1.),
    leather=material("leather", "1a130f", .55, bump=.35, bscale=22),
    hair=material("hair", "15100e", .65), void=material("void", "050608", 1.),
    stone=material("stone", "565c64", .6, bump=.7, bscale=7),
    plinth=material("plinth", "12161c", .22, bump=.06, bscale=3),
    rock=material("rock", "1c2128", .7, bump=1., bscale=3),
    wood=material("wood", "2e2018", .6, bump=.4, bscale=20),
)
def glow(name, color):
    m = bpy.data.materials.new(name); m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links; n.clear()
    o, e, i, k = n.new("ShaderNodeOutputMaterial"), n.new("ShaderNodeEmission"), n.new("ShaderNodeObjectInfo"), n.new("ShaderNodeSeparateColor")
    e.inputs["Color"].default_value = hexc(color)
    l.new(i.outputs["Color"], k.inputs[0]); l.new(k.outputs[0], e.inputs["Strength"]); l.new(e.outputs[0], o.inputs[0])
    return m
M["bolt"] = glow("bolt", "b5d6ff"); M["rune"] = glow("rune", "8cc4ff"); M["spark"] = glow("spark", "ff9a4a")

def letter_material():
    """Brushed steel that glows like hot metal while obj.color[0] > 0."""
    m = bpy.data.materials.new("letter"); m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links; p = n["Principled BSDF"]
    p.inputs["Metallic"].default_value = .75; p.inputs["Base Color"].default_value = hexc("dfe5ec")
    tc, mp, nz, mr, b = (n.new("ShaderNode" + x) for x in ("TexCoord", "Mapping", "TexNoise", "MapRange", "Bump"))
    mp.inputs["Scale"].default_value = (2, 90, 2); nz.inputs["Scale"].default_value = 2; nz.inputs["Detail"].default_value = 3
    l.new(tc.outputs["Object"], mp.inputs[0]); l.new(mp.outputs[0], nz.inputs["Vector"]); l.new(nz.outputs[0], mr.inputs[0])
    mr.inputs[3].default_value, mr.inputs[4].default_value = .26, .5; l.new(mr.outputs[0], p.inputs["Roughness"])
    b.inputs["Strength"].default_value = .06; l.new(nz.outputs[0], b.inputs["Height"]); l.new(b.outputs[0], p.inputs["Normal"])
    info, sep, ramp, mul = (n.new("ShaderNode" + x) for x in ("ObjectInfo", "SeparateColor", "ValToRGB", "Math"))
    e = ramp.color_ramp.elements; e[0].color = (0, 0, 0, 1); e[1].color = (1., .42, .12, 1)
    k = e.new(.45); k.color = (.75, .09, .01, 1)
    mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 2.2
    l.new(info.outputs["Color"], sep.inputs[0]); l.new(sep.outputs[0], ramp.inputs[0]); l.new(sep.outputs[0], mul.inputs[0])
    l.new(ramp.outputs[0], p.inputs["Emission Color"]); l.new(mul.outputs[0], p.inputs["Emission Strength"])
    return m
M["letter"] = letter_material()

def add(name, mesh, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), flat=False):
    o = bpy.data.objects.new(name, mesh); C.objects.link(o)
    if mat: mesh.materials.append(M[mat]) if not mesh.materials else None
    if not flat and hasattr(mesh, "polygons"):
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    o.parent = parent; o.location = loc; o.rotation_euler = rot; o.scale = scale
    return o
def empty(name, parent=None, loc=(0, 0, 0), rot=(0, 0, 0)):
    o = bpy.data.objects.new(name, None); C.objects.link(o)
    o.parent = parent; o.location = loc; o.rotation_euler = rot; return o
import bmesh
def mesh_of(fn, name="m"):
    b = bmesh.new(); fn(b); me = bpy.data.meshes.new(name); b.to_mesh(me); b.free(); return me
def ball(r=1, s=32): return mesh_of(lambda b: bmesh.ops.create_uvsphere(b, u_segments=s, v_segments=s // 2, radius=r))
def cone(r1, r2, h, s=32, caps=True): return mesh_of(lambda b: bmesh.ops.create_cone(b, segments=s, radius1=r1, radius2=r2, depth=h, cap_ends=caps))
def box(sx, sy, sz, bevel=.05, seg=3):
    def f(b):
        bmesh.ops.create_cube(b, size=1); bmesh.ops.scale(b, vec=(sx, sy, sz), verts=b.verts)
        if bevel: bmesh.ops.bevel(b, geom=b.edges[:], offset=bevel, segments=seg, profile=.5, affect="EDGES")
    return mesh_of(f)
def lathe(profile, s=40):
    """Surface of revolution round Z from (radius, z) points."""
    def f(b):
        rings = [[b.verts.new((r * math.cos(2 * math.pi * i / s), r * math.sin(2 * math.pi * i / s), z)) for i in range(s)] for r, z in profile]
        for a, c in zip(rings, rings[1:]):
            for i in range(s): b.faces.new((a[i], a[(i + 1) % s], c[(i + 1) % s], c[i]))
        b.faces.new(rings[0][::-1]); b.faces.new(rings[-1])
    return mesh_of(f)
def torus(R, r, s=48, q=14):
    def f(b):
        v = [[b.verts.new(((R + r * math.cos(2 * math.pi * j / q)) * math.cos(2 * math.pi * i / s), (R + r * math.cos(2 * math.pi * j / q)) * math.sin(2 * math.pi * i / s), r * math.sin(2 * math.pi * j / q))) for j in range(q)] for i in range(s)]
        for i in range(s):
            for j in range(q): b.faces.new((v[i][j], v[(i + 1) % s][j], v[(i + 1) % s][(j + 1) % q], v[i][(j + 1) % q]))
    return mesh_of(f)
def strand(name, pts, radii, mat, parent, res=3):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 1; cu.bevel_resolution = res; cu.use_fill_caps = True; cu.resolution_u = 6
    sp = cu.splines.new("NURBS"); sp.points.add(len(pts) - 1); sp.use_endpoint_u = True; sp.order_u = min(4, len(pts))
    for p, c, r in zip(sp.points, pts, radii): p.co = (*c, 1); p.radius = r
    cu.materials.append(M[mat]); o = bpy.data.objects.new(name, cu); C.objects.link(o); o.parent = parent; return o


# ---------------------------------------------------------------- the warrior
# He faces +X. Joints are solved per frame; the body is re-skinned from them, so it bends like flesh.
ORIGIN = Vector((-4.35, 0, 0)); HIT = Vector((-2.62, -.42, .02))
R = math.radians
THIGH, SHIN, UP, LO, GRIP = .98, .98, .64, .62, .92          # GRIP: fist to hammer head

def ik(a, b, l1, l2, pole):
    d = b - a; L = min(d.length, l1 + l2 - .004); d.normalize(); b = a + d * L
    q = (L * L + l1 * l1 - l2 * l2) / (2 * L); h = math.sqrt(max(0, l1 * l1 - q * q))
    n = (pole - d * pole.dot(d)).normalized()
    return a + d * q + n * h, b

def acting(t):
    lift = smooth(T_LIFT, T_BOLT, t)
    slam = clamp((t - T_SLAM) / (T_HIT - T_SLAM)) ** 1.8
    return lift, slam

def joints(t):
    lift, slam = acting(t); up = lift * (1 - slam)
    legs = smooth(T_LIFT, T_BOLT - .12, t) * (1 - clamp((t - T_SLAM - .02) / (T_HIT - T_SLAM - .02)) ** 1.4)
    arm = smooth(T_LIFT + .18, T_BOLT + .02, t) * (1 - slam)
    cock = smooth(T_SLAM - .2, T_SLAM, t) * (1 - slam)
    after = t - T_HIT if t >= T_HIT else t + CYCLE - T_HIT
    sink = .07 * math.exp(-after * 6) * math.cos(after * 9) if t >= T_HIT or t < T_LIFT else 0
    br = .012 * math.sin(2 * math.pi * t / CYCLE * 2) * (1 - lift)
    J = {}
    hip = Vector((lerp(-.02, -.06, legs) + .1 * cock * 0, 0, lerp(1.0, 1.84, legs) - sink + br * .4))
    lean = lerp(R(52), R(-6), up) - R(9) * cock - br; tw = lerp(R(16), R(-12), up)
    ax = Vector((math.sin(lean), 0, math.cos(lean))); fw = Vector((math.cos(lean), 0, -math.sin(lean)))
    side = Vector((math.sin(tw), -math.cos(tw), 0)); side = (side - ax * side.dot(ax)).normalized()   # towards the camera
    J["hip"], J["waist"], J["chest"] = hip, hip + ax * .42 + fw * .02, hip + ax * .82 + fw * .03
    J["neck"] = hip + ax * 1.2; J["ax"], J["fw"], J["side"] = ax, fw, side
    hl = lean * .45 + lerp(R(4), R(-20), up); hx = Vector((math.sin(hl), 0, math.cos(hl)))
    J["head"] = J["neck"] + hx * .3 + Vector((.05, 0, 0)); J["hl"] = hl; J["yaw"] = lerp(R(24), R(16), up)
    J["shN"], J["shF"] = hip + ax * 1.04 + side * .49, hip + ax * 1.04 - side * .49
    J["hipN"], J["hipF"] = hip + Vector((0, -.17, -.04)), hip + Vector((0, .17, -.04))
    J["ankN"], J["ankF"] = Vector((-.86, -.24, .14 + .1 * (1 - legs))), Vector((.52, .24, .14))
    J["kneN"], _ = ik(J["hipN"], J["ankN"], THIGH, SHIN, Vector((1, -.25, -.35))); J["kneF"], _ = ik(J["hipF"], J["ankF"], THIGH, SHIN, Vector((1, .25, .3)))
    J["toeN"], J["toeF"] = J["ankN"] + Vector((.3, -.05, -.07 - .06 * (1 - legs))), J["ankF"] + Vector((.32, .03, -.07))
    # hammer arm (near side)
    th = R(73) + R(30) * cock; ph = R(60) + R(72) * cock
    raised = J["shN"] + Vector((math.cos(th), 0, math.sin(th))) * 1.23
    goal = (HIT - ORIGIN) + Vector((0, 0, .3)); a0 = R(-9)
    rest = goal - Vector((math.cos(a0), 0, math.sin(a0))) * GRIP
    # swing on an arc round the shoulder, not a straight line
    v0, v1 = rest - J["shN"], raised - J["shN"]; k0, k1 = math.atan2(v0.z, v0.x), math.atan2(v1.z, v1.x)
    k = lerp(k0, k1, arm); rad = lerp(v0.length, v1.length, arm) - .1 * math.sin(math.pi * arm)
    wr = J["shN"] + Vector((math.cos(k) * rad, lerp(v0.y, v1.y, arm), math.sin(k) * rad)); J["ph"] = lerp(a0, ph, arm)
    J["elN"], J["wrN"] = ik(J["shN"], wr, UP, LO, Vector((-.5, -.5, -.6)))
    wl = (J["kneF"] + Vector((.02, .04, .16))).lerp(J["shF"] + Vector((.42, .34, -.98)), smooth(.15, .8, legs))
    J["elF"], J["wrF"] = ik(J["shF"], wl, UP, LO, Vector((-.8, .5, -.2)))
    return J

def balls(J):
    """(position, radius) samples of the body, armour and boots: also used as cloth colliders."""
    b, arm, boot = [], [], []
    def limb(out, a, c, rs):
        n = len(rs) - 1; m = max(6, int((c - a).length / .035))
        for i in range(m + 1):
            u = i / m * n; k = min(int(u), n - 1); out.append((a.lerp(c, i / m), lerp(rs[k], rs[k + 1], u - k)))
    s, ax, fw = J["side"], J["ax"], J["fw"]
    limb(b, J["hip"], J["waist"], [.26, .255, .25]); limb(b, J["waist"], J["chest"], [.25, .3, .33])
    for q in (-1, 1):
        limb(b, J["hip"] + s * .1 * q, J["waist"] + s * .07 * q, [.2, .18]); limb(b, J["waist"] + s * .08 * q, J["chest"] + s * .17 * q + fw * .03, [.21, .26, .28])
        limb(b, J["chest"] + s * .2 * q, J["chest"] + s * .3 * q + ax * .2, [.26, .21]); limb(b, J["neck"] + ax * .02, (J["shN"] if q > 0 else J["shF"]) + ax * .04, [.13, .12, .15])
    limb(b, J["neck"] - ax * .15, J["head"], [.15, .115, .12])
    for n in "NF":
        limb(b, J["hip" + n], J["kne" + n], [.24, .245, .21, .165, .145]); limb(b, J["kne" + n], J["ank" + n], [.13, .15, .135, .1, .085])
        limb(b, J["sh" + n], J["el" + n], [.2, .18, .175, .135]); limb(b, J["el" + n], J["wr" + n], [.135, .15, .125, .09])
        limb(boot, J["kne" + n].lerp(J["ank" + n], .3), J["ank" + n], [.188, .184, .15, .13]); limb(boot, J["ank" + n], J["toe" + n], [.12, .11, .085]); limb(boot, J["ank" + n], J["ank" + n] + Vector((-.07, 0, -.05)), [.11, .09])
        limb(arm, J["el" + n].lerp(J["wr" + n], .22), J["wr" + n].lerp(J["el" + n], .06), [.162, .17, .145, .122])
    # cuirass
    limb(arm, J["waist"] + fw * .02, J["chest"] + fw * .05, [.28, .325, .35])
    for q in (-1, 1): limb(arm, J["waist"] + s * .09 * q + fw * .02, J["chest"] + s * .19 * q + fw * .06 + ax * .08, [.245, .285, .285])
    # cowl: heavy cloth over the shoulders, running into the hood
    cowl = []
    for n in "NF":
        q = (J["sh" + n] - J["neck"]); limb(cowl, J["neck"] + ax * .02, J["neck"] + q * .92 + ax * .06, [.2, .2, .2, .17])
        limb(cowl, J["neck"] + ax * .0 - fw * .08, J["neck"] + q * .8 - fw * .14 - ax * .05, [.2, .21, .17]); limb(cowl, J["neck"] + fw * .1 - ax * .03, J["neck"] + q * .7 + fw * .12 - ax * .04, [.17, .18, .15])
    limb(cowl, J["neck"] - ax * .04, J["head"] - Vector((.05, 0, .06)), [.23, .2, .17])
    return b, arm, boot, cowl

ICO = mesh_of(lambda b: bmesh.ops.create_icosphere(b, subdivisions=2, radius=1))
IV = np.array([v.co[:] for v in ICO.vertices]); IF = np.array([p.vertices[:] for p in ICO.polygons])
class Skinned:
    """Union of spheres, fused and smoothed into one surface by a voxel remesh."""
    def __init__(s, name, mat, voxel=.028, smooth_=6):
        s.o = add(name, bpy.data.meshes.new(name), None); s.o.data.materials.append(M[mat])
        r = s.o.modifiers.new("r", "REMESH"); r.mode = "VOXEL"; r.voxel_size = voxel; r.use_smooth_shade = True
        k = s.o.modifiers.new("s", "SMOOTH"); k.factor = .5; k.iterations = smooth_
        s.o.location = ORIGIN; s.mat = mat
    def set(s, pts):
        P = np.array([p[:] for p, _ in pts])[:, None]; r = np.array([q for _, q in pts])[:, None, None]
        v = (P + r * IV[None]).reshape(-1, 3); f = (IF[None] + np.arange(len(pts))[:, None, None] * len(IV)).reshape(-1, 3)
        me = s.o.data; me.clear_geometry(); me.vertices.add(len(v)); me.vertices.foreach_set("co", v.astype(np.float32).ravel())
        me.loops.add(f.size); me.loops.foreach_set("vertex_index", f.astype(np.int32).ravel())
        me.polygons.add(len(f)); me.polygons.foreach_set("loop_start", (np.arange(len(f)) * 3).astype(np.int32)); me.update()
BODY, ARMOR, BOOTS, COWL = Skinned("body", "cloth"), Skinned("armor", "armor", .024, 3), Skinned("boots", "leather", .026, 4), Skinned("cowl", "cloak", .026, 5)

man = empty("man", loc=ORIGIN)
headE = empty("head", man)
add("face", ball(1), "skin", headE, (.03, 0, .0), scale=(.15, .125, .18)); add("nose", ball(1), "skin", headE, (.18, 0, .0), (0, R(-20), 0), (.035, .025, .06)); add("brow", ball(1), "skin", headE, (.148, 0, .06), scale=(.04, .1, .025))
def hood_mesh():
    """Deep hood: an egg-shaped shell, open towards the face, with a soft peak and folds."""
    nu, nv = 40, 26; v = []; f = []
    for j in range(nv):
        w = j / (nv - 1)
        for i in range(nu):
            a = lerp(-1, 1, i / (nu - 1)) * lerp(2.36, 2.75, w)                    # 0 = back of the head
            z = lerp(.285, -.25, w); rr = math.sqrt(max(0, 1 - (max(0, z) / .29) ** 2)) * lerp(.215, .225, w) + .012 * math.sin(a * 9 + w * 5) * w
            x = -math.cos(a) * rr * 1.12 - .02; y = math.sin(a) * rr * lerp(.86, 1.12, w)
            x -= .05 * max(0, z) / .29; z += .05 * max(0, -x) * (1 if z > 0 else 0)
            v.append((x + .03, y, z))
    for j in range(nv - 1):
        for i in range(nu - 1): k = j * nu + i; f.append((k, k + 1, k + nu + 1, k + nu))
    me = bpy.data.meshes.new("hood"); me.from_pydata(v, [], f); return me
hood = add("hood", hood_mesh(), "cloak", headE); so = hood.modifiers.new("s", "SOLIDIFY"); so.thickness = .03; ss = hood.modifiers.new("u", "SUBSURF"); ss.levels = ss.render_levels = 1
BEARD = []
for k in range(46):
    u = rnd.uniform(-1, 1); a = u * 1.2; L = (.5 - .2 * abs(u)) * rnd.uniform(.8, 1.15); x, y = .135 * math.cos(a) + .03, .125 * math.sin(a)
    strand("lock", [(x, y, -.06), (x + .06, y * 1.1, -.12 - .15 * L), (x + .07, y * .9 + rnd.uniform(-.03, .03), -.12 - .6 * L), (x + rnd.uniform(-.05, .05), y * .5 + rnd.uniform(-.03, .03), -.1 - L)], [.022, .03, .022, .002], "hair", headE, 1)

# plates that ride on the skeleton
def plate(profile, seg=40): return lathe(profile, seg)
def aim(o, z, x):
    z = z.normalized(); y = z.cross(x).normalized(); x = y.cross(z)
    o.rotation_mode = "QUATERNION"; o.rotation_quaternion = Matrix((x, y, z)).transposed().to_quaternion()
PAULD = []
for n in "NF":
    e = empty("pauldron", man); PAULD.append((n, e))
    for i, (r, z) in enumerate(((.255, .02), (.235, -.09), (.212, -.19))):     # three overlapping lames
        prof = [(r * math.cos(q), z + r * .62 * math.sin(q)) for q in (0, .3, .6, .9, 1.2, 1.5)]
        o = add("lame", lathe([(r * 1.0, z - .035)] + prof), "armor", e); add("lip", torus(r, .011, 40, 8), "edge", e, (0, 0, z - .035))
BELT = empty("belt", man); add("beltband", lathe([(.255, -.05), (.268, -.04), (.268, .04), (.255, .05)]), "leather", BELT, scale=(1, 1.22, 1))
add("clasp", box(.05, .16, .12, .02), "edge", BELT, (.275, 0, 0))
STRIPS = []                                                                    # hanging leather strips of the war skirt
for k in range(15):
    a = 2 * math.pi * k / 15; o = add("strip", box(.02, .115, .52, .008, 1), "leather", BELT); STRIPS.append((o, a))
    add("stud", ball(.016, 10), "edge", o, (.016, 0, -.2)); add("stud", ball(.016, 10), "edge", o, (.016, 0, -.1))
FISTS = {}
for n in "NF":
    e = empty("fist", man); e.rotation_mode = "QUATERNION"; FISTS[n] = e
    add("palm", box(.17, .11, .2, .045, 3), "leather", e, (-.01, 0, 0))
    for i in range(4): add("finger", ball(1, 14), "leather", e, (.055, .035, -.072 + .048 * i), scale=(.05, .062, .026))
    add("thumb", ball(1, 14), "leather", e, (.03, -.055, .05), (.5, 0, 0), (.035, .035, .07))
    for i in range(3): add("knuckle", box(.02, .1, .045, .008, 1), "armor", e, (.085, .01, -.055 + .055 * i))

# war hammer: handle along +Z, striking axis along X
hammer = empty("hammer", man); hammer.rotation_mode = "QUATERNION"
add("shaft", lathe([(.036, -.24), (.034, .4), (.04, GRIP)], 20), "wood", hammer)
for k in range(13): add("wrap", torus(.037, .0085, 18, 8), "leather", hammer, (0, 0, -.18 + .03 * k), (R(8), 0, 0))
add("pommel", lathe([(.03, -.3), (.055, -.275), (.055, -.235), (.036, -.215)], 20), "edge", hammer)
hh = empty("hh", hammer, (0, 0, GRIP), (0, math.pi / 2, 0))
def hammer_head():
    """Forged block: octagonal section, waisted in the middle, stepped striking faces."""
    P = [(.165, -.36), (.19, -.345), (.19, -.27), (.165, -.255), (.15, -.12), (.15, .12), (.165, .255), (.19, .27), (.19, .345), (.165, .36)]
    v, f = [], []
    for r, z in P:
        for k in range(8):
            a = math.pi / 8 + k * math.pi / 4; v.append((r * 1.08 * math.cos(a), r * .95 * math.sin(a), z))
    for i in range(len(P) - 1):
        for k in range(8): f.append((i * 8 + k, i * 8 + (k + 1) % 8, i * 8 + 8 + (k + 1) % 8, i * 8 + 8 + k))
    f += [tuple(range(8))[::-1], tuple(range(len(v) - 8, len(v)))]
    me = bpy.data.meshes.new("hh"); me.from_pydata(v, [], f); return me
o = add("block", hammer_head(), "stone", hh, flat=True); bv = o.modifiers.new("b", "BEVEL"); bv.width = .012; bv.segments = 2
for z in (-.19, .19): add("band", lathe([(.168, -.02), (.178, -.012), (.178, .012), (.168, .02)], 8), "edge", hh, (0, 0, z), (0, 0, math.pi / 8), (1.06, .94, 1), flat=True)
add("socket", box(.2, .2, .12, .02), "edge", hh, (0, 0, 0), (0, 0, 0), (1.5, .9, 1))
runes = []
marks = [[((-.5, -1), (.5, 1)), ((.5, -1), (-.5, 1))], [((0, -1), (0, 1)), ((0, 1), (-.55, .35)), ((0, 1), (.55, .35))], [((0, -1), (.55, 0)), ((.55, 0), (0, 1)), ((0, 1), (-.55, 0)), ((-.55, 0), (0, -1))]]      # gebo, tiwaz, ingwaz
for k in range(3):                                                             # inlaid on both flat sides
    for sgn in (-1, 1):
        for p, q in marks[k]:
            pts = [((v * .045), sgn * .1375, -.075 + .075 * k + u * .04) for u, v in (p, q)]
            runes.append(strand("rune", pts, [.0045, .0045], "rune", hh, 1))

# ---------------------------------------------------------------- cloak: position-based cloth, looped
NU, NV = 30, 40
def simulate():
    """Verlet cloth pinned to the shoulders, colliding with the body and ground. Returns times and positions."""
    W_TOP, W_BOT, LEN = .95, 2.3, 2.2
    def pins(J):
        a, b, c = J["shF"], J["neck"] - J["fw"] * .16 + J["ax"] * .02, J["shN"]; out = []
        for i in range(NU):
            u = i / (NU - 1); p = (a * (1 - u) ** 2 + b * 2 * u * (1 - u) + c * u ** 2)
            out.append(p + J["ax"] * .14 - J["fw"] * (.17 + .12 * math.sin(math.pi * u)))
        return np.array(out)
    J = joints(0); top = pins(J); u = np.linspace(-1, 1, NU); v = np.linspace(0, 1, NV)
    X = np.zeros((NU, NV, 3)); X[:] = top[:, None]
    X[..., 0] -= v[None] * LEN * .75; X[..., 2] -= v[None] * LEN * .5; X[..., 1] -= (u[:, None] * v[None]) * (W_BOT - W_TOP) / 2
    rest_u = np.repeat((lerp(W_TOP, W_BOT, v) / (NU - 1))[None], NU - 1, 0); rest_v = np.full((NU, NV - 1), LEN / (NV - 1))
    P = X.copy(); dt = 1 / 150; n = int(round(CYCLE / dt)); rec = []; w = np.ones((NU, NV, 1)); w[:, 0] = 0
    rg = np.random.default_rng(3); fold = np.sin(u * 13)[:, None] * v[None]
    def solve(X, a, b, L, k=1.):
        d = X[b] - X[a]; l = np.linalg.norm(d, axis=-1, keepdims=True) + 1e-9; wa, wb = w[a], w[b]
        c = d * (k * (l - L[..., None]) / l / np.maximum(wa + wb, 1e-9)); X[a] += c * wa; X[b] -= c * wb
    sl = lambda *q: tuple(slice(*z) for z in q)
    for cyc in range(3):
        for s in range(n):
            t = s * dt; J = joints(t); b, ar, bt, cw = balls(J); b = b + cw
            C_ = np.array([p[:] for p, _ in b[::4] + ar[::3] + bt[::4]]); r = np.array([q for _, q in b[::4] + ar[::3] + bt[::4]]) + .035
            head = J["head"]; C_ = np.vstack([C_, [head[:]]]); r = np.append(r, .3)
            ph = 2 * math.pi * t / CYCLE; vel = (X - P) / dt
            wind = np.zeros_like(X); gust = 3.1 + .9 * math.sin(ph) + .5 * math.sin(2 * ph + 1) + (3.5 * math.exp(-(t - T_HIT) * 4) if t > T_HIT else 0)
            wind[..., 0] = -gust; wind[..., 1] = .9 * np.sin(v[None] * 6 - ph * 3 + u[:, None] * 2.2); wind[..., 2] = .55 * np.sin(v[None] * 7 - ph * 4 + u[:, None] * 2.8)
            F = (wind - vel) * 3.6; F[..., 2] -= 9.8; F[..., 2] += .8 * fold
            Vv = (X - P) * .995; P = X.copy(); X = X + (Vv + F * dt * dt) * w; X[:, 0] = pins(J)
            sp = np.linalg.norm(X - P, axis=-1, keepdims=True) / dt; X = P + (X - P) * np.minimum(1, 6.5 / np.maximum(sp, 1e-6)); X[:, 0] = pins(J)
            nk = J["neck"]                                                      # heavy wool stays behind him, never over his head
            far = nk.x - .08 - .34 * v[None] * LEN; over = np.maximum(X[..., 0] - far, 0); over[:, 0] = 0; X[..., 0] -= over * .35; P[..., 0] -= over * .2
            hi = nk.z + .22 - .12 * v[None]; over = np.maximum(X[..., 2] - hi, 0); over[:, 0] = 0; X[..., 2] -= over * .3; P[..., 2] -= over * .15
            for it in range(9):
                for o_ in (0, 1):
                    solve(X, sl((None,), (o_, NV - 1, 2)), sl((None,), (o_ + 1, NV, 2)), rest_v[:, o_::2]); solve(X, sl((o_, NU - 1, 2), (None,)), sl((o_ + 1, NU, 2), (None,)), rest_u[o_::2], .8)
                if it % 4 == 3:
                    d = X[:, :, None] - C_[None, None]; l = np.linalg.norm(d, axis=-1); m = np.maximum(r - l, 0); k = m.argmax(-1); i, j = np.ogrid[:NU, :NV]
                    push = m[i, j, k][..., None] * d[i, j, k] / (l[i, j, k][..., None] + 1e-9); X += push * w; P += push * w * .6
                    X[..., 2] = np.maximum(X[..., 2], .03)
            if cyc == 2: rec.append(X.copy())
    rec = np.array(rec); m = int(.35 / dt)                                      # ease the end into the start
    for i in range(m): rec[n - m + i] = lerp(rec[n - m + i], rec[0], smooth(0, 1, (i + 1) / m))
    return dt, rec
t0 = time.time(); CLOTH_DT, CLOTH = simulate(); print("cloth", CLOTH.shape, round(time.time() - t0, 1), "s", flush=True)
me = bpy.data.meshes.new("cloak"); me.from_pydata([tuple(p) for p in CLOTH[0].reshape(-1, 3)], [], [(i * NV + j, i * NV + j + 1, (i + 1) * NV + j + 1, (i + 1) * NV + j) for i in range(NU - 1) for j in range(NV - 1)])
cloak = add("cloak", me, "cloak", man); k = cloak.modifiers.new("s", "SOLIDIFY"); k.thickness = .022; k = cloak.modifiers.new("u", "SUBSURF"); k.levels = k.render_levels = 2

def pose_man(t):
    J = joints(t); b, ar, bt, cw = balls(J); BODY.set(b); ARMOR.set(ar); BOOTS.set(bt); COWL.set(cw)
    cloak.data.vertices.foreach_set("co", CLOTH[min(int(t / CLOTH_DT), len(CLOTH) - 1)].astype(np.float32).ravel()); cloak.data.update()
    headE.location = J["head"]; headE.rotation_euler = (0, J["hl"], -J["yaw"])
    for n, e in PAULD:
        out = J["side"] * (1 if n == "N" else -1); d = (J["sh" + n] - J["el" + n]).normalized(); up = (out * .75 + d * .55 + J["ax"] * .45)
        e.location = J["sh" + n] + out * .035 + J["ax"] * .035; aim(e, up, J["fw"])
    BELT.location = J["hip"] + J["ax"] * .13; aim(BELT, J["ax"], J["fw"]); inv = BELT.rotation_quaternion.inverted()
    kn = [(J["kne" + n] - J["hip"]).normalized() for n in "NF"]
    for o, a in STRIPS:
        dl = Vector((math.cos(a), 1.2 * math.sin(a), 0)); dw = BELT.rotation_quaternion @ dl
        side = J["kneN"] if dw.y < 0 else J["kneF"]; leg = (side - (J["hipN"] if dw.y < 0 else J["hipF"])).normalized()
        hang = (Vector((0, 0, -1)) * .75 + leg * max(0, .3 + dw.normalized().dot(leg)) * .95 + dw * .26).normalized()
        z = -(inv @ hang); o.location = Vector((.262 * math.cos(a), .262 * 1.22 * math.sin(a), -.03)) - z * .25; aim(o, z, Vector((math.cos(a), math.sin(a), 0)))
    hz = Vector((math.cos(J["ph"]), 0, math.sin(J["ph"]))); hx = Vector((math.sin(J["ph"]), 0, -math.cos(J["ph"])))
    hammer.location = J["wrN"] + (J["wrN"] - J["elN"]).normalized() * .075; q = Matrix((hx, hz.cross(hx), hz)).transposed().to_quaternion(); hammer.rotation_quaternion = q
    FISTS["N"].location = hammer.location; FISTS["N"].rotation_quaternion = q
    d = (J["wrF"] - J["elF"]).normalized(); FISTS["F"].location = J["wrF"] + d * .08; aim(FISTS["F"], Vector((0, .3, 1)).cross(d) * .2 + Vector((.6, 0, .5)), d)
    return J

# ---------------------------------------------------------------- the world
def ridge(y, h, seed, col, power, base=-1., n=420, x0=-40, x1=40):
    """Mountain silhouette from fractal noise; paler with distance, like haze."""
    rg = np.random.default_rng(seed); x = np.linspace(x0, x1, n); z = np.zeros(n)
    for o_ in range(8):
        k = 5 * 2 ** o_; q = np.interp(np.linspace(0, k, n), np.arange(k + 1), rg.uniform(-1, 1, k + 1)); z += (1 - np.abs(q)) * .55 ** o_
    z = (z - z.min()) / (z.max() - z.min()); z = h * (.25 + .75 * z ** 1.3)
    v = [(a, y, base) for a in x] + [(a, y, c) for a, c in zip(x, z)]; me = bpy.data.meshes.new("ridge"); me.from_pydata(v, [], [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)])
    m = bpy.data.materials.new("ridge"); m.use_nodes = True; nn, l = m.node_tree.nodes, m.node_tree.links; nn.clear()
    o_, e, r_, s_, g = (nn.new("ShaderNode" + q) for q in ("OutputMaterial", "Emission", "ValToRGB", "SeparateXYZ", "NewGeometry")); mr = nn.new("ShaderNodeMapRange")
    mr.inputs[2].default_value = h; l.new(g.outputs["Position"], s_.inputs[0]); l.new(s_.outputs[2], mr.inputs[0]); l.new(mr.outputs[0], r_.inputs[0])
    c = hexc(col); r_.color_ramp.elements[0].color = tuple(min(1, q * 4.2) for q in c[:3]) + (1,); r_.color_ramp.elements[1].color = c      # mist gathers at the foot
    l.new(r_.outputs[0], e.inputs[0]); e.inputs[1].default_value = power; l.new(e.outputs[0], o_.inputs[0]); me.materials.append(m); add("ridge", me, None, flat=True); return e.inputs[1]
RIDGES = [ridge(34, 9.5, 11, "26364a", .9), ridge(26, 6.0, 4, "182434", .85), ridge(19, 3.3, 8, "15202e", .8)]
add("plinth", box(9.6, 1.5, .92, .02), "plinth", None, (3.75, 1.35, .46))
for i, (x, y, r_) in enumerate([(-8.0, 2.6, .8), (-7.0, 3.6, 1.0), (-1.75, 2.6, .5), (-7.0, -1.2, .22), (-.95, -1.6, .08), (5.9, -1.5, .1), (-5.9, -1.9, .1), (1.9, -1.9, .06)]):
    me = mesh_of(lambda b: bmesh.ops.create_icosphere(b, subdivisions=5, radius=r_)); q = random.Random(i)
    from mathutils import noise
    off = Vector((i * 7.1, i * 3.3, 0))
    for v in me.vertices: v.co *= 1 + .42 * noise.fractal(v.co / r_ * 1.2 + off, .8, 2.1, 6)
    add("boulder", me, "rock", None, (x, y, r_ * .15), (i, i * 2, i * 3), (1, 1, .75))
def floor_material():
    m = bpy.data.materials.new("floor"); m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links; p = n["Principled BSDF"]
    def nd(t, **k):
        x = n.new("ShaderNode" + t)
        for a, b in k.items(): setattr(x, a, b)
        return x
    def math_(op, a, b=None):
        x = nd("Math", operation=op)
        for i, v in enumerate((a, b)):
            if v is None: continue
            l.new(v, x.inputs[i]) if hasattr(v, "links") else setattr(x.inputs[i], "default_value", v)
        return x.outputs[0]
    pos = nd("NewGeometry").outputs["Position"]
    nz = nd("TexNoise"); nz.inputs["Scale"].default_value = 1.1; nz.inputs["Detail"].default_value = 6; l.new(pos, nz.inputs["Vector"])
    wet = nd("MapRange"); wet.inputs[1].default_value, wet.inputs[2].default_value, wet.inputs[3].default_value, wet.inputs[4].default_value = .4, .62, .15, .5
    l.new(nz.outputs[0], wet.inputs[0]); l.new(wet.outputs[0], p.inputs["Roughness"])
    p.inputs["Base Color"].default_value = hexc("14181e")
    b = nd("Bump"); b.inputs["Strength"].default_value = .35; b.inputs["Distance"].default_value = .06; l.new(nz.outputs[0], b.inputs["Height"]); l.new(b.outputs[0], p.inputs["Normal"])
    # cracks: thin Voronoi edges, lit where the shockwave has just passed
    warp = nd("VectorMath", operation="ADD"); wn = nd("TexNoise"); wn.inputs["Scale"].default_value = 2.5; l.new(pos, wn.inputs["Vector"])
    ws = nd("VectorMath", operation="SCALE"); ws.inputs[3].default_value = .35; l.new(wn.outputs[1], ws.inputs[0]); l.new(pos, warp.inputs[0]); l.new(ws.outputs[0], warp.inputs[1])
    vo = nd("TexVoronoi", feature="DISTANCE_TO_EDGE"); vo.inputs["Scale"].default_value = 1.7; l.new(warp.outputs[0], vo.inputs["Vector"])
    line = nd("MapRange"); line.inputs[1].default_value, line.inputs[2].default_value, line.inputs[3].default_value, line.inputs[4].default_value = .0, .014, 1, 0
    l.new(vo.outputs["Distance"], line.inputs[0])
    dist = nd("VectorMath", operation="DISTANCE"); dist.inputs[1].default_value = (HIT.x, HIT.y, 0); l.new(pos, dist.inputs[0]); d = dist.outputs["Value"]
    rad = nd("Value"); rad.name = "radius"; amp = nd("Value"); amp.name = "amp"
    inside = math_("SUBTRACT", rad.outputs[0], d)
    behind = nd("MapRange"); behind.inputs[1].default_value, behind.inputs[2].default_value, behind.inputs[3].default_value, behind.inputs[4].default_value = 0, 7, 1, .12
    l.new(inside, behind.inputs[0])
    mask = math_("MULTIPLY", math_("GREATER_THAN", inside, 0.0), behind.outputs[0])
    fall = nd("MapRange"); fall.inputs[1].default_value, fall.inputs[2].default_value, fall.inputs[3].default_value, fall.inputs[4].default_value = .5, 9, 1, .25; l.new(d, fall.inputs[0])
    front = nd("MapRange"); front.inputs[1].default_value, front.inputs[2].default_value, front.inputs[3].default_value, front.inputs[4].default_value = 0, .35, .05, 0
    l.new(math_("ABSOLUTE", inside), front.inputs[0])
    st = math_("ADD", math_("MULTIPLY", math_("MULTIPLY", line.outputs[0], mask), fall.outputs[0]), front.outputs[0])
    l.new(math_("MULTIPLY", math_("MULTIPLY", st, amp.outputs[0]), 11.0), p.inputs["Emission Strength"])
    p.inputs["Emission Color"].default_value = hexc("ff8a3c")
    return m, rad.outputs[0], amp.outputs[0]
M["floor"], F_RAD, F_AMP = floor_material()
add("floor", mesh_of(lambda b: bmesh.ops.create_grid(b, x_segments=1, y_segments=1, size=60)), "floor", flat=True)

W = bpy.data.worlds.new("sky"); S.world = W; W.use_nodes = True
def sky():
    n, l = W.node_tree.nodes, W.node_tree.links; bg = n["Background"]
    tc = n.new("ShaderNodeTexCoord"); sp = n.new("ShaderNodeSeparateXYZ"); l.new(tc.outputs["Generated"], sp.inputs[0])
    ramp = n.new("ShaderNodeValToRGB"); e = ramp.color_ramp.elements
    e[0].position, e[0].color = .0, hexc("7f97ab"); e[1].position, e[1].color = .5, hexc("080c12")
    k = e.new(.09); k.color = hexc("4b6076"); k = e.new(.24); k.color = hexc("1c2733"); l.new(sp.outputs["Z"], ramp.inputs[0])
    mp = n.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (2.2, 2.2, 7); l.new(tc.outputs["Generated"], mp.inputs[0])
    nz = n.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.6; nz.inputs["Detail"].default_value = 6; l.new(mp.outputs[0], nz.inputs["Vector"])
    cl = n.new("ShaderNodeMapRange"); cl.inputs[1].default_value, cl.inputs[2].default_value, cl.inputs[3].default_value, cl.inputs[4].default_value = .36, .68, .35, 1.9; l.new(nz.outputs[0], cl.inputs[0])
    mix = n.new("ShaderNodeVectorMath"); mix.operation = "SCALE"; l.new(ramp.outputs[0], mix.inputs[0]); l.new(cl.outputs[0], mix.inputs[3])
    l.new(mix.outputs[0], bg.inputs[0]); return bg.inputs[1]
SKY = sky()

def light(kind, name, loc, target, color, power, size=1.):
    d = bpy.data.lights.new(name, kind); d.color = hexc(color)[:3]; d.energy = power
    if kind == "AREA": d.size = size
    if kind == "POINT": d.shadow_soft_size = size
    o = bpy.data.objects.new(name, d); C.objects.link(o); o.location = loc
    if target: o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o
light("AREA", "back", (-6.5, 9, 6.5), (-4, 0, 1.8), "a9c6e6", 3600, 5)
light("AREA", "rimL", (-10, 2.5, 4), (-4.3, 0, 2), "9fc4ec", 1500, 3)
light("AREA", "key", (-1, -9, 8), (.5, 0, 1.2), "fff1de", 700, 5)
light("AREA", "front", (6, -10, 3.5), (3, 0, 1), "dbe7f5", 650, 7)
light("AREA", "rimR", (9, 5, 6), (3, .5, 1), "9fbce0", 900, 4)
L_BOLT = light("POINT", "Lbolt", (-3.6, .6, 4.6), None, "c3dcff", 0, .3)
L_HIT = light("POINT", "Lhit", (HIT.x + .25, HIT.y - .3, .35), None, "ffa765", 0, .15)
# ---------------------------------------------------------------- letters
font = bpy.data.fonts.load(FONT)
def make_letter(ch):
    cu = bpy.data.curves.new("L" + ch, "FONT"); cu.body = ch; cu.font = font; cu.size = 1; cu.extrude = .075; cu.bevel_depth = .009; cu.bevel_resolution = 2; cu.resolution_u = 12
    o = bpy.data.objects.new("tmp", cu); C.objects.link(o); bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); bpy.data.objects.remove(o); return me
CAP, GAP, LEFT = .82, .125, -.75
ys = [v.co.y for v in make_letter("H").vertices]; cap = max(ys) - min(ys); K = CAP / cap
class Letter:
    def __init__(s, me, x, y, z):
        s.o = add("letter", me, "letter", flat=True); s.o.rotation_mode = "QUATERNION"; s.home = Vector((x, y, z))
        s.arrive = (x - HIT.x) / WAVE_SPEED + (.04 if y > .5 else 0)
WORD_OBJS = []
for top, low in WORDS:
    items = []
    for line, y, z in ((top, 1.0, .93), (low, -.1, .01)):
        x = 0; parts = []
        for ch in line:
            if ch == " ": x += .3; continue
            me = make_letter(ch); xs = [v.co.x for v in me.vertices]; cx = (min(xs) + max(xs)) / 2; w = (max(xs) - min(xs)) * K
            for v in me.vertices: v.co = Vector(((v.co.x - cx) * K, (v.co.y - cap / 2) * K, v.co.z * K))
            parts.append((me, x + w / 2)); x += w + GAP
        print(line, "ends at", round(LEFT + x - GAP, 2)); items += [Letter(me, LEFT + cx, y, z + CAP / 2) for me, cx in parts]
    WORD_OBJS.append(items)
UPRIGHT = Quaternion((1, 0, 0), math.pi / 2)
def pose_letters(cyc, t):
    """As the wave passes, each letter turns edge-on; the new one turns in, still hot, and cools."""
    OUT, IN = .15, .34
    for i, items in enumerate(WORD_OBJS):
        old, new = i == cyc, i == (cyc + 1) % len(WORD_OBJS)
        for L in items:
            ta = T_HIT + L.arrive; show = False; ang = 0.; heat = 0.
            if old:
                u = (t - ta) / OUT; show = u < 1; ang = math.pi / 2 * clamp(u) ** 1.6
                heat = max(clamp(1 - (t + CYCLE - ta - OUT) / 1.3) ** 1.6, .9 * clamp(u) ** 2)
            elif new and t >= ta + OUT:
                u = clamp((t - ta - OUT) / IN); show = True; ang = -math.pi / 2 * (1 - u) ** 3; heat = clamp(1 - (t - ta - OUT) / 1.3) ** 1.6
            o = L.o; o.location = L.home; o.rotation_quaternion = Quaternion((0, 0, 1), ang) @ UPRIGHT; o.scale = (1, 1, 1); o.color = (heat, 0, 0, 1); o.hide_render = not show; yield o

# ---------------------------------------------------------------- lightning, sparks, chips
def t_index(f): return f % (len(TIMES) // len(WORDS))
def bolt_curve(a, b, seed, r=.05, jag=.2, branches=5):
    rg = random.Random(seed); segs = 22
    def path(a, b, segs, jag):
        pts = [a.lerp(b, i / segs) for i in range(segs + 1)]
        for i in range(1, segs): pts[i] += Vector((rg.uniform(-1, 1), rg.uniform(-.5, .5), rg.uniform(-.35, .35))) * jag
        return pts
    cu = bpy.data.curves.new("bolt", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 1; cu.bevel_resolution = 1
    main = path(a, b, segs, jag)
    for i, p in enumerate(main): p.z -= 1.0 * math.sin(math.pi * i / segs) ** .9     # arcs down across the frame
    lines = [(main, r)]
    for _ in range(branches):
        i = rg.randint(2, segs - 5); p = main[i]; lines.append((path(p, p + Vector((rg.uniform(-1.5, 1.1), rg.uniform(-.3, .6), -rg.uniform(.4, 1.1))), 7, .16), r * .42))
    for pts, rr in lines:
        sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
        for k, (p, c) in enumerate(zip(sp.points, pts)): p.co = (*c, 1); p.radius = rr * (1 if rr == r else 1 - .8 * k / len(pts))
    cu.materials.append(M["bolt"]); o = bpy.data.objects.new("bolt", cu); C.objects.link(o); return o
SPARKS = []
for i in range(90):
    a = rnd.uniform(-.5, math.pi + .3); v = rnd.uniform(1.5, 6.5)
    vel = Vector((math.cos(a) * v, rnd.uniform(-2.2, 1.4), abs(math.sin(a)) * v * .8 + .6))
    o = add("spark", ball(1, 8), "spark"); o.rotation_mode = "QUATERNION"; SPARKS.append((o, vel, rnd.uniform(.25, .75), rnd.uniform(.006, .014)))
CHIPS = []
for i in range(26):
    me = mesh_of(lambda b: bmesh.ops.create_icosphere(b, subdivisions=1, radius=rnd.uniform(.02, .055)))
    for v in me.vertices: v.co *= rnd.uniform(.65, 1.2)
    a = rnd.uniform(0, 2 * math.pi); CHIPS.append((add("chip", me, "rock", flat=True), Vector((math.cos(a) * rnd.uniform(.5, 2.4), math.sin(a) * rnd.uniform(.4, 1.5), rnd.uniform(1.6, 4))), a))
def flicker(t):
    """Brightness of the bolt: one swell with a soft shimmer (no hard strobing)."""
    if not T_BOLT <= t < T_SLAM + .03: return 0
    u = (t - T_BOLT) / (T_SLAM + .03 - T_BOLT)
    return clamp(u / .12) * (1 - .55 * u) * (.88 + .12 * math.cos(u * 25))

cam_d = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cam_d); C.objects.link(cam); S.camera = cam
cam_d.lens = 60; CAM, AIM = Vector((.8, -22.2, 1.9)), Vector((.5, 0, 2.42)); cam.rotation_mode = "QUATERNION"

# ---------------------------------------------------------------- bake transforms to keyframes (gives true motion blur)
MOVE = [headE, hammer, *FISTS.values(), BELT, *[e for _, e in PAULD], *[o for o, _ in STRIPS]]
def key(o, col=False):
    o.keyframe_insert("location"); o.keyframe_insert("scale"); o.keyframe_insert("rotation_quaternion" if o.rotation_mode == "QUATERNION" else "rotation_euler")
    if col: o.keyframe_insert("color")
only = [int(x) for x in A.only.split(",") if x]; wanted = only or list(range(len(TIMES))); near = {j for i in wanted for j in (i - 1, i, i + 1)}
bolts = []
for f, (cyc, t) in enumerate(TIMES):
    if f not in near: continue
    S.frame_set(f); pose_man(t); b = flicker(t); ts = t - T_HIT; hit = math.exp(-ts * 5.5) if ts >= 0 else 0
    for o in MOVE: key(o)
    for o in pose_letters(cyc, t): key(o, True); o.keyframe_insert("hide_render")
    ch = smooth(T_BOLT - .1, T_BOLT + .05, t) * (1 - smooth(T_HIT + .1, T_HIT + .9, t))
    for r_ in runes: r_.color = (.25 + 7 * ch, 0, 0, 1); r_.keyframe_insert("color")
    for o, vel, life, r_ in SPARKS:
        on = 0 <= ts < life; s_ = max(ts, 0); drag = (1 - math.exp(-2.2 * s_)) / 2.2; p = HIT + Vector((.05, 0, .05)) + vel * drag + Vector((0, 0, -4.9 * s_ * s_)); v = vel * math.exp(-2.2 * s_) + Vector((0, 0, -9.8 * s_))
        p.z = max(p.z, .01); q = (1 - ts / life) if on else 0
        o.location = p; o.rotation_quaternion = v.to_track_quat("X", "Z"); o.scale = Vector((r_ * (1 + .8 * v.length), r_, r_)) * max(q, 1e-4) ** .5; o.color = (30 * q, 0, 0, 1); key(o, True)
    for o, vel, a in CHIPS:
        tt = max(0, ts); land = vel.z / 4.9; g = min(tt, land)
        o.location = Vector((HIT.x + math.cos(a) * .2, HIT.y + math.sin(a) * .2, .02 + max(0, vel.z * tt - 4.9 * tt * tt))) + Vector((vel.x, vel.y, 0)) * g; o.rotation_euler = (a + 11 * g, 7 * g, 0)
        k_ = 1 - smooth(.8, 1.2, ts); o.scale = (k_,) * 3 if ts > 0 and k_ > .01 else (1e-4,) * 3; key(o)
    bpy.context.view_layer.update(); tip = hh.matrix_world.translation.copy()
    L_BOLT.location = tip + Vector((.5, .5, .5)); L_BOLT.data.energy = 1900 * b; L_HIT.data.energy = 420 * hit
    L_BOLT.keyframe_insert("location"); L_BOLT.data.keyframe_insert("energy"); L_HIT.data.keyframe_insert("energy")
    SKY.default_value = 1 + 1.1 * b + .3 * hit; SKY.keyframe_insert("default_value")
    for r_, base in zip(RIDGES, (.9, .85, .8)): r_.default_value = base * (1 + .9 * b + .25 * hit); r_.keyframe_insert("default_value")
    F_RAD.default_value = ts * WAVE_SPEED if ts >= 0 else -1; F_AMP.default_value = math.exp(-ts * 2.6) if ts >= 0 else 0
    F_RAD.keyframe_insert("default_value"); F_AMP.keyframe_insert("default_value")
    sh = .055 * math.exp(-ts * 8) if ts >= 0 else 0
    cam.location = CAM + Vector((sh * math.sin(ts * 71), 0, sh * math.cos(ts * 62))); cam.rotation_quaternion = (AIM - CAM).to_track_quat("-Z", "Y"); cam.keyframe_insert("location"); cam.keyframe_insert("rotation_quaternion")
    if b > 0: bolts.append((f, bolt_curve(Vector((3.6 + rnd.uniform(-.2, .2), 3, 6.0)), tip + Vector((0, .05, .1)), 40 + t_index(f) // 3), b))
for f, o, b in bolts:                            # each bolt exists for one frame only
    o.color = (55 * b, 0, 0, 1)
    for g, h in ((0, True), (f - 1, True), (f, False), (f + 1, True)):
        if g >= 0: o.hide_render = h; o.keyframe_insert("hide_render", frame=g)
for act in bpy.data.actions:
    for layer in act.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for fc in bag.fcurves:
                    for kp in fc.keyframe_points: kp.interpolation = "CONSTANT" if fc.data_path == "hide_render" else "LINEAR"

r = S.render; r.engine = "CYCLES"; r.resolution_x, r.resolution_y, r.resolution_percentage = 1200, 520, A.scale
r.use_motion_blur = True; r.motion_blur_shutter = .4; r.use_persistent_data = False
r.image_settings.file_format = "OPEN_EXR"; r.image_settings.color_depth = "16"; r.image_settings.exr_codec = "ZIP"
cy = S.cycles; cy.device = "CPU"; cy.samples = A.samples; cy.use_adaptive_sampling = True; cy.adaptive_threshold = .03
cy.use_denoising = True; cy.denoiser = "OPENIMAGEDENOISE"; cy.max_bounces = 4; cy.diffuse_bounces = 2; cy.glossy_bounces = 3; cy.sample_clamp_indirect = 4; cy.caustics_reflective = cy.caustics_refractive = False
os.makedirs(A.out, exist_ok=True)
for f in wanted:
    p = os.path.abspath(f"{A.out}/{f:04d}.exr")
    if os.path.exists(p) and not only: continue
    t0 = time.time(); S.frame_set(f); cyc, t = TIMES[f]
    J = joints(t); b_, ar_, bt_, cw_ = balls(J); BODY.set(b_); ARMOR.set(ar_); BOOTS.set(bt_); COWL.set(cw_)
    cloak.data.vertices.foreach_set("co", CLOTH[min(int(t / CLOTH_DT), len(CLOTH) - 1)].astype(np.float32).ravel()); cloak.data.update()
    r.filepath = p; bpy.ops.render.render(write_still=True); print("frame", f, TIMES[f], round(time.time() - t0, 1), "s", flush=True)
