"""Aurora's face, rendered with Blender (Cycles, CPU) from Blender Studio's Human Base Meshes (CC0).

Env: BLEND (bundle .blend), OUTDIR, FRAMES ("mouth:blink,..." e.g. "0:0,0.5:0"), SAMPLES, RES (width), YAW (degrees).
Writes OUTDIR/f<i>.png with a transparent background, one per frame.

Free tools only: Blender as a Python module (pip install bpy==5.3.0, Python 3.13) and the CC0 bundle
https://download.blender.org/demo/asset-bundles/human-base-meshes/human-base-meshes-bundle-v1.4.1.zip
The frames used by the app (about 4 minutes on a laptop CPU):

    BLEND=.../human_base_meshes_bundle.blend OUTDIR=renders FRAMES="0:0,0.35:0,0.7:0,1:0,0:0.5,0:1" \
      SAMPLES=64 RES=512 python aurora_face.py
    python scripts/blender/pack_face.py renders
"""
import bpy, bmesh, os, math, random
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

random.seed(7)
bpy.ops.wm.open_mainfile(filepath=os.environ["BLEND"])
BODY, EL_N, ER_N = "GEO-body_female_realistic", "GEO-body_female_realistic.eye.L", "GEO-body_female_realistic.eye.R"
for o in list(bpy.data.objects):
    if o.name not in {BODY, EL_N, ER_N}: bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene
body, eyeL, eyeR = bpy.data.objects[BODY], bpy.data.objects[EL_N], bpy.data.objects[ER_N]
MW = body.matrix_world.copy(); MWI = MW.inverted()

# ---------------------------------------------------------------- anchors (world space, metres)
XC = -1.34
EYE_Z, EYE_Y, EYE_R = 1.5344, -0.122, 0.0124
EYES = [Vector((-1.3071, EYE_Y, EYE_Z)), Vector((-1.3730, EYE_Y, EYE_Z))]
MOUTH = Vector((XC, -0.153, 1.466))
JAW_PIVOT = Vector((XC, -0.035, 1.497))
HEAD_C = Vector((XC, -0.035, 1.545))
SCALP = Vector((0.03, 0.018, 0.013))

def hairline(az):  # height above eye level of the hairline, by azimuth in degrees (0 = front)
    a = abs(az)
    pts = [(0, 0.066), (30, 0.063), (55, 0.046), (75, 0.028), (100, 0.024), (125, -0.022), (150, -0.062), (180, -0.082)]
    for (a0, h0), (a1, h1) in zip(pts, pts[1:]):
        if a <= a1: t = (a - a0) / (a1 - a0); return h0 + (h1 - h0) * t
    return pts[-1][1]

def sstep(a, b, x):
    if a == b: return 1.0 if x >= b else 0.0
    t = max(0.0, min(1.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)

# ---------------------------------------------------------------- skin colour attribute (lips, brows, lash line, blush)
me = body.data
base_co = [v.co.copy() for v in me.vertices]
world = [MW @ c for c in base_co]
SKIN = Vector((0.60, 0.40, 0.32))
LIP = Vector((0.50, 0.23, 0.22))
MOUTH_IN = Vector((0.16, 0.035, 0.035))
BROW = Vector((0.075, 0.048, 0.036))
LASH = Vector((0.10, 0.07, 0.06))
BLUSH = Vector((0.66, 0.33, 0.30))
cols = []
for p in world:
    c = SKIN.copy()
    # lips: an ellipse around the mouth, front-facing
    dx, dz = (p.x - MOUTH.x) / 0.0245, (p.z - MOUTH.z) / 0.0105
    lip = (1 - sstep(0.75, 1.05, dx * dx + dz * dz)) * sstep(-0.12, -0.145, p.y)
    c = c.lerp(LIP, 0.75 * lip)
    lat0 = abs(p.x - MOUTH.x)
    inner = (1 - sstep(0.016, 0.021, lat0)) * (1 - sstep(0.0028, 0.0045, abs(p.z - MOUTH.z))) * sstep(-0.1515, -0.1475, p.y)
    c = c.lerp(MOUTH_IN, inner)
    for e in EYES:
        side = 1 if e.x > XC else -1
        # brow: an arch above each eye
        u = (p.x - e.x) * side  # 0 at eye centre, + towards temple
        arch = e.z + 0.0205 + 0.004 * math.cos(max(-1.6, min(1.6, (u - 0.004) / 0.018)))
        band = (1 - sstep(0.0024, 0.0050, abs(p.z - arch))) * (1 - sstep(0.017, 0.026, abs(u - 0.002))) * sstep(-0.11, -0.135, p.y)
        c = c.lerp(BROW, 0.95 * band)
        # lash line: the upper lid margin around the eye opening
        d = (p - e).length; elev = math.atan2(p.z - e.z, -(p.y - e.y))
        lash = (1 - sstep(1.10, 1.36, d / EYE_R)) * sstep(0.98, 1.04, d / EYE_R) * sstep(-0.18, 0.18, elev) * sstep(-0.11, -0.13, p.y)
        c = c.lerp(LASH * 0.6, 0.92 * lash)
        # blush on the cheekbones
        ch = (p - Vector((e.x + side * 0.012, -0.135, e.z - 0.032))).length
        c = c.lerp(BLUSH, 0.3 * (1 - sstep(0.008, 0.03, ch)))
    # scalp under the hair takes the hair colour, so gaps between strands never show skin
    dh = p - HEAD_C; azp = math.degrees(math.atan2(dh.x, -dh.y))
    if p.z > 1.46: c = c.lerp(SCALP, sstep(-0.006, 0.002, (p.z - EYE_Z) - hairline(azp)))
    cols.append(c)
attr = me.color_attributes.new("tint", "FLOAT_COLOR", "POINT")
for i, c in enumerate(cols): attr.data[i].color = (c.x, c.y, c.z, 1.0)

# ---------------------------------------------------------------- deformations: jaw and eyelids, applied to the base mesh
def jaw_w(p):
    lat = abs(p.x - XC)
    zl = MOUTH.z - 0.0004 + 0.0025 * (lat / 0.025) ** 2
    h = 0.0008 + 0.022 * sstep(0.012, 0.05, lat)
    wz = 1 - sstep(zl - h, zl + 0.4 * h, p.z)
    return wz * (1 - sstep(0.03, 0.068, lat)) * sstep(-0.02, -0.07, p.y) * sstep(1.392, 1.42, p.z)

def lid_w(p, e):
    d = (p - e).length / EYE_R
    if d > 2.0 or p.y > e.y - 0.002: return 0.0
    elev = math.atan2(p.z - e.z, -(p.y - e.y))
    return (1 - sstep(1.12, 1.65, d)) * sstep(-0.10, 0.10, elev) * (1 - sstep(0.95, 1.35, elev))

def smile_d(p):
    lat = abs(p.x - XC); d = Vector((lat - 0.024, 0, p.z - MOUTH.z)).length
    w = (1 - sstep(0.004, 0.022, d)) * sstep(-0.11, -0.14, p.y)
    return Vector((0.0006 * (1 if p.x > XC else -1), 0.0009, 0.0016)) * w
JW = [jaw_w(p) for p in world]
SM = [smile_d(p) for p in world]
LW = [[lid_w(p, e) for e in EYES] for p in world]

def set_state(mouth, blink):
    ang = math.radians(5.0) * mouth
    blink = 0.12 + 0.88 * blink  # a relaxed lid covers the top of the iris
    rot = Matrix.Rotation(ang, 3, "X")  # positive X rotation swings the chin down and back for a -Y facing head
    for i, p0 in enumerate(world):
        p = p0 + SM[i] * SMILE
        q = p.copy()
        if JW[i] > 0: q = JAW_PIVOT + (rot @ (p - JAW_PIVOT) - (p - JAW_PIVOT)) * JW[i] + (p - JAW_PIVOT)
        for k, e in enumerate(EYES):
            w = LW[i][k]
            if w > 0 and blink > 0:
                v = q - e; r = math.hypot(v.y, v.z); el = math.atan2(v.z, -v.y) - math.radians(50) * blink * w
                q = Vector((q.x, e.y - r * math.cos(el), e.z + r * math.sin(el)))
        me.vertices[i].co = MWI @ q
    me.update()
    teeth_low.matrix_world = Matrix.Translation(JAW_PIVOT) @ Matrix.Rotation(ang, 4, "X") @ Matrix.Translation(-JAW_PIVOT) @ teeth_low_base

# ---------------------------------------------------------------- materials
def mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True; return m, m.node_tree.nodes, m.node_tree.links

skin, n, l = mat("skin"); bsdf = n["Principled BSDF"]
a = n.new("ShaderNodeAttribute"); a.attribute_name = "tint"
vary = n.new("ShaderNodeTexNoise"); vary.inputs["Scale"].default_value = 60; vary.inputs["Detail"].default_value = 3
mix = n.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 0.16
l.new(a.outputs["Color"], mix.inputs["A"]); l.new(vary.outputs["Color"], mix.inputs["B"]); l.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.42
bsdf.inputs["Subsurface Weight"].default_value = 0.35
bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.18)
bsdf.inputs["Subsurface Scale"].default_value = 0.008
bsdf.inputs["Specular IOR Level"].default_value = 0.45
pores = n.new("ShaderNodeTexNoise"); pores.inputs["Scale"].default_value = 2600; pores.inputs["Detail"].default_value = 2
bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.06; bump.inputs["Distance"].default_value = 0.0004
l.new(pores.outputs["Fac"], bump.inputs["Height"]); l.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
me.materials.clear(); me.materials.append(skin)

# eyes: sclera, an azure iris with fibres, a black pupil, a wet cornea
for e_obj in (eyeL, eyeR):
    em, n, l = mat("eye_" + e_obj.name[-1]); b = n["Principled BSDF"]
    vs = [e_obj.matrix_world @ v.co for v in e_obj.data.vertices]; ctr = sum(vs, Vector()) / len(vs)
    tc = n.new("ShaderNodeTexCoord"); mp = n.new("ShaderNodeMapping"); mp.vector_type = "POINT"
    mp.inputs["Location"].default_value = -(e_obj.matrix_world.inverted() @ ctr)
    l.new(tc.outputs["Object"], mp.inputs["Vector"])
    sep = n.new("ShaderNodeSeparateXYZ"); l.new(mp.outputs["Vector"], sep.inputs["Vector"])
    # radial distance in the plane facing the camera (x, z), only on the front (y < 0)
    sx = n.new("ShaderNodeMath"); sx.operation = "MULTIPLY"; l.new(sep.outputs["X"], sx.inputs[0]); l.new(sep.outputs["X"], sx.inputs[1])
    sz = n.new("ShaderNodeMath"); sz.operation = "MULTIPLY"; l.new(sep.outputs["Z"], sz.inputs[0]); l.new(sep.outputs["Z"], sz.inputs[1])
    ad = n.new("ShaderNodeMath"); ad.operation = "ADD"; l.new(sx.outputs[0], ad.inputs[0]); l.new(sz.outputs[0], ad.inputs[1])
    rt = n.new("ShaderNodeMath"); rt.operation = "SQRT"; l.new(ad.outputs[0], rt.inputs[0])
    nr = n.new("ShaderNodeMath"); nr.operation = "DIVIDE"; l.new(rt.outputs[0], nr.inputs[0]); nr.inputs[1].default_value = 0.0062
    front = n.new("ShaderNodeMath"); front.operation = "LESS_THAN"; l.new(sep.outputs["Y"], front.inputs[0]); front.inputs[1].default_value = -0.004
    keep = n.new("ShaderNodeMath"); keep.operation = "MULTIPLY"; l.new(front.outputs[0], keep.inputs[0])
    inv = n.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0; l.new(nr.outputs[0], inv.inputs[1])
    cl = n.new("ShaderNodeClamp"); l.new(inv.outputs[0], cl.inputs[0]); l.new(cl.outputs[0], keep.inputs[1])
    radial = n.new("ShaderNodeMath"); radial.operation = "SUBTRACT"; radial.inputs[0].default_value = 1.0; l.new(keep.outputs[0], radial.inputs[1])
    ramp = n.new("ShaderNodeValToRGB"); cr = ramp.color_ramp
    cr.elements[0].position = 0.0; cr.elements[0].color = (0.004, 0.004, 0.006, 1)
    cr.elements[1].position = 1.0; cr.elements[1].color = (0.76, 0.71, 0.67, 1)
    for pos, col in [(0.33, (0.004, 0.004, 0.006, 1)), (0.37, (0.10, 0.36, 0.62, 1)), (0.62, (0.22, 0.62, 0.95, 1)), (0.88, (0.06, 0.20, 0.42, 1)), (0.93, (0.03, 0.08, 0.15, 1)), (0.965, (0.74, 0.70, 0.66, 1))]:
        el = cr.elements.new(pos); el.color = col
    l.new(radial.outputs[0], ramp.inputs["Fac"])
    fib = n.new("ShaderNodeTexWave"); fib.wave_type = "RINGS"; fib.inputs["Scale"].default_value = 3.0; fib.inputs["Distortion"].default_value = 9; fib.inputs["Detail"].default_value = 6
    l.new(mp.outputs["Vector"], fib.inputs["Vector"])
    mx = n.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "OVERLAY"; mx.inputs["Factor"].default_value = 0.35
    l.new(ramp.outputs["Color"], mx.inputs["A"]); l.new(fib.outputs["Color"], mx.inputs["B"]); l.new(mx.outputs["Result"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.25; b.inputs["Coat Weight"].default_value = 1.0; b.inputs["Coat Roughness"].default_value = 0.02
    e_obj.data.materials.clear(); e_obj.data.materials.append(em)

# ---------------------------------------------------------------- mouth: a dark cavity and two rows of teeth
def ellipsoid(name, loc, scale, material):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, location=loc); o = bpy.context.active_object
    o.name = name; o.scale = scale; o.data.materials.append(material); bpy.ops.object.shade_smooth(); return o
cav, n, l = mat("mouth"); cav_b = n["Principled BSDF"]; cav_b.inputs["Base Color"].default_value = (0.012, 0.003, 0.003, 1); cav_b.inputs["Roughness"].default_value = 1.0
tth, n, l = mat("teeth"); t_b = n["Principled BSDF"]; t_b.inputs["Base Color"].default_value = (0.80, 0.77, 0.70, 1); t_b.inputs["Roughness"].default_value = 0.3
ellipsoid("cavity", (XC, -0.124, 1.461), (0.021, 0.017, 0.015), cav)
ellipsoid("teeth_up", (XC, -0.1445, 1.4685), (0.0165, 0.0055, 0.0032), tth)
teeth_low = ellipsoid("teeth_low", (XC, -0.1425, 1.4595), (0.0150, 0.0050, 0.0028), tth)
teeth_low_base = teeth_low.matrix_world.copy()

# ---------------------------------------------------------------- clothing: a high-neck top from the body itself
bpy.ops.object.select_all(action="DESELECT")
top = body.copy(); top.data = body.data.copy(); top.name = "top"; sc.collection.objects.link(top)
bm = bmesh.new(); bm.from_mesh(top.data)
NECK_CUT = 1.408
kill = [v for v in bm.verts if (MW @ v.co).z > NECK_CUT or (MW @ v.co).z < 1.05]
bmesh.ops.delete(bm, geom=kill, context="VERTS"); bm.to_mesh(top.data); bm.free()
for m in list(top.modifiers): top.modifiers.remove(m)
sub = top.modifiers.new("sub", "SUBSURF"); sub.levels = 2; sub.render_levels = 2
dsp = top.modifiers.new("puff", "DISPLACE"); dsp.strength = 0.0055; dsp.mid_level = 0.0
sol = top.modifiers.new("thick", "SOLIDIFY"); sol.thickness = 0.003; sol.offset = 1.0
fab, n, l = mat("fabric"); f_b = n["Principled BSDF"]
f_b.inputs["Base Color"].default_value = (0.018, 0.024, 0.036, 1); f_b.inputs["Roughness"].default_value = 0.62
f_b.inputs["Sheen Weight"].default_value = 0.5; f_b.inputs["Sheen Tint"].default_value = (0.35, 0.6, 1.0, 1)
rib = n.new("ShaderNodeTexWave"); rib.inputs["Scale"].default_value = 260; bmp = n.new("ShaderNodeBump"); bmp.inputs["Strength"].default_value = 0.15
l.new(rib.outputs["Fac"], bmp.inputs["Height"]); l.new(bmp.outputs["Normal"], f_b.inputs["Normal"])
top.data.materials.clear(); top.data.materials.append(fab)
# a thin azure light line on the collar, Aurora's signature
bpy.ops.mesh.primitive_torus_add(major_radius=0.056, minor_radius=0.0085, major_segments=72, minor_segments=16, location=(XC, -0.026, NECK_CUT - 0.001)); roll = bpy.context.active_object
roll.scale = (1.0, 1.08, 0.9); roll.data.materials.append(fab); bpy.ops.object.shade_smooth()
bpy.ops.mesh.primitive_torus_add(major_radius=0.0652, minor_radius=0.0008, major_segments=96, location=(XC, -0.026, NECK_CUT - 0.004)); ring = bpy.context.active_object
ring.scale = (1.0, 1.08, 1.0)
glow, n, l = mat("glow"); g_b = n["Principled BSDF"]; g_b.inputs["Emission Color"].default_value = (0.25, 0.7, 1.0, 1); g_b.inputs["Emission Strength"].default_value = 5
ring.data.materials.append(glow)

# ---------------------------------------------------------------- hair: strands combed back over the skull into a low bun
dg = bpy.context.evaluated_depsgraph_get()
bvh = BVHTree.FromObject(body, dg)
def surface(dirv):
    o = HEAD_C + dirv * 0.4; hit = bvh.ray_cast(MWI @ o, (MW.to_3x3().inverted() @ -dirv).normalized(), 0.6)
    return (MW @ hit[0] - HEAD_C).length if hit[0] is not None else None
BUN = HEAD_C + Vector((0, 0.112, -0.058))
bun_dir = (BUN - HEAD_C).normalized()
def slerp(a, b, t):
    om = math.acos(max(-1, min(1, a.dot(b))))
    if om < 1e-4: return a.copy()
    return (a * math.sin((1 - t) * om) + b * math.sin(t * om)) / math.sin(om)
N_STR, N_PT = int(os.environ.get("STRANDS", "24000")), 24
PART = 14.0  # side parting, degrees of azimuth
strands = []
tries = 0
while len(strands) < N_STR and tries < N_STR * 30:
    tries += 1
    u, v = random.random(), random.random(); th = 2 * math.pi * u; ph = math.acos(2 * v - 1)
    d = Vector((math.sin(ph) * math.cos(th), math.sin(ph) * math.sin(th), math.cos(ph)))
    r = surface(d)
    if r is None: continue
    root = HEAD_C + d * r
    az = math.degrees(math.atan2(d.x, -d.y))
    if root.z - EYE_Z < hairline(az) or root.z < 1.47: continue
    side = 1 if az > PART else -1
    azf = math.radians(side * (94 + 76 * min(1.0, abs(az - PART) / 165) + random.uniform(-7, 7)))
    elf = math.radians(random.uniform(-26, -12))
    fall = Vector((math.sin(azf) * math.cos(elf), -math.cos(azf) * math.cos(elf), math.sin(elf)))
    pts = []; n_s = 12
    for k in range(n_s):
        t = k / (n_s - 1); dd = slerp(d, fall, t).normalized()
        rr = surface(dd) or r
        off = 0.0016 + 0.0075 * math.sin(math.pi * 0.5 * t) + 0.0012 * random.random()
        pts.append(HEAD_C + dd * (rr + off))
    start = pts[-1]; out = Vector((start.x - XC, start.y - HEAD_C.y, 0)).normalized()
    L = random.uniform(0.15, 0.2); ph0 = random.uniform(0, 6.28)
    for k in range(1, N_PT - n_s + 1):
        t = k / (N_PT - n_s)
        pts.append(start + Vector((0, 0, -L * t)) + out * (0.02 * t ** 0.8) + Vector((math.sin(ph0 + 9 * t) * 0.0025, math.cos(ph0 + 7 * t) * 0.0025, 0)))
    strands.append(pts)
# the bun: strands wound around a squashed sphere
BUN_N = int(os.environ.get("BUN", "0"))
for i in range(BUN_N):
    ax = Vector((random.gauss(0, 1), random.gauss(0, 1), random.gauss(0, 1))).normalized()
    ref = ax.cross(Vector((0, 0, 1))); ref = ref.normalized() if ref.length > 1e-3 else Vector((1, 0, 0))
    ref2 = ax.cross(ref); rad = random.uniform(0.024, 0.033); start = random.uniform(0, 2 * math.pi); span = random.uniform(2.2, 4.2)
    pts = []
    for k in range(N_PT):
        a = start + span * k / (N_PT - 1); p = (ref * math.cos(a) + ref2 * math.sin(a)) * rad
        pts.append(BUN + Vector((p.x * 1.15, p.y * 0.85, p.z * 0.95)))
    strands.append(pts)
hc = bpy.data.hair_curves.new("hair"); hc.add_curves([N_PT] * len(strands))
flat = [c for s in strands for p in s for c in (p.x, p.y, p.z)]
hc.position_data.foreach_set("vector", flat)
if "radius" not in hc.attributes: hc.attributes.new("radius", "FLOAT", "POINT")
rads = [0.00034 * (1 - 0.45 * (k / (N_PT - 1))) for _ in strands for k in range(N_PT)]
hc.attributes["radius"].data.foreach_set("value", rads)
hair = bpy.data.objects.new("hair", hc); sc.collection.objects.link(hair)
hm, n, l = mat("hair"); out = n["Material Output"]; n.remove(n["Principled BSDF"])
ph_ = n.new("ShaderNodeBsdfHairPrincipled"); ph_.parametrization = "MELANIN"
ph_.inputs["Melanin"].default_value = 0.72; ph_.inputs["Melanin Redness"].default_value = 0.42; ph_.inputs["Roughness"].default_value = 0.32; ph_.inputs["Radial Roughness"].default_value = 0.4
l.new(ph_.outputs[0], out.inputs["Surface"]); hc.materials.append(hm)

# ---------------------------------------------------------------- camera, lights, render settings
bpy.ops.preferences.addon_enable(module="cycles")
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = int(os.environ.get("SAMPLES", "48")); sc.cycles.use_denoising = True
W = int(os.environ.get("RES", "512")); sc.render.resolution_x, sc.render.resolution_y = W, int(W * 1.25)
sc.render.film_transparent = True; sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
try: sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
except Exception: pass
target = Vector((XC, -0.06, 1.515))
cam_data = bpy.data.cameras.new("cam"); cam_data.lens = 85; cam_data.sensor_fit = "VERTICAL"; cam_data.sensor_height = 24
cam = bpy.data.objects.new("cam", cam_data); sc.collection.objects.link(cam); sc.camera = cam
yaw = math.radians(float(os.environ.get("YAW", "-6"))); dist = float(os.environ.get("DIST", "1.12"))
cam.location = target + Vector((math.sin(yaw) * dist, -math.cos(yaw) * dist, 0.035))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
if os.environ.get("CLOSE"):
    cam_data.lens = 180; t2 = Vector((XC, -0.15, float(os.environ["CLOSE"]))); cam.location = t2 + Vector((0, -0.6, 0.0)); cam.rotation_euler = (t2 - cam.location).to_track_quat("-Z", "Y").to_euler()
def area(name, rel, energy, size, color=(1, 1, 1)):
    L = bpy.data.lights.new(name, "AREA"); L.energy = energy; L.size = size; L.color = color
    o = bpy.data.objects.new(name, L); sc.collection.objects.link(o); o.location = target + Vector(rel)
    o.rotation_euler = (target - o.location).to_track_quat("-Z", "Y").to_euler(); return o
area("key", (-0.6, -0.7, 0.45), 8.0, 0.6, (1.0, 0.94, 0.88))
area("fill", (0.65, -0.6, 0.0), 0.8, 0.9, (0.85, 0.92, 1.0))
area("rimL", (-0.45, 0.55, 0.35), 5.0, 0.35, (0.45, 0.75, 1.0))
area("rimR", (0.5, 0.5, 0.3), 6.0, 0.35, (0.45, 0.75, 1.0))
area("top", (0.0, -0.1, 0.8), 1.5, 0.6, (1.0, 0.97, 0.94))
w = bpy.data.worlds.new("w"); sc.world = w
bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.02, 0.025, 0.035, 1); bg.inputs[1].default_value = 0.6

SMILE = float(os.environ.get("SMILE", "1.0"))
frames = [tuple(float(x) for x in f.split(":")) for f in os.environ.get("FRAMES", "0:0").split(",")]
os.makedirs(os.environ["OUTDIR"], exist_ok=True)
for i, (mo, bl) in enumerate(frames):
    set_state(mo, bl)
    sc.render.filepath = os.path.join(os.environ["OUTDIR"], f"f{i}.png")
    bpy.ops.render.render(write_still=True)
    print("frame", i, mo, bl, "done", flush=True)
