import bpy
import math
from mathutils import Vector

# ============================================================
# CHOOSE WHICH FIGURE TO RENDER
# ============================================================
# Options:
#   "sah_split"     -> Figure 1: how SAH evaluates splits
#   "wald_binning"  -> Figure 2: full-sweep SAH vs. binned SAH
FIGURE = "wald_binning"

# ============================================================
# CLEAN SCENE
# ============================================================

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

scene = bpy.context.scene

scene.render.engine = "CYCLES"
scene.cycles.samples = 64
scene.render.resolution_x = 3200
scene.render.resolution_y = 1200
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False

# White background
world = bpy.data.worlds.new("White Background")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (1, 1, 1, 1)
bg.inputs["Strength"].default_value = 1.0

scene.view_settings.view_transform = "Standard"
try:
    scene.view_settings.look = "None"
except Exception:
    pass
scene.view_settings.exposure = 0
scene.view_settings.gamma = 1

# ============================================================
# MATERIALS
# ============================================================

def make_material(name, color):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    em = nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1.0)
    em.inputs["Strength"].default_value = 1.0
    links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat

DARK      = make_material("Dark",       (0.16, 0.18, 0.20))
MIDGRAY   = make_material("MidGray",    (0.58, 0.60, 0.63))
LIGHTGRAY = make_material("LightGray",  (0.88, 0.89, 0.91))
BLUE      = make_material("Blue",       (0.22, 0.52, 0.88))
BLUE_FILL = make_material("BlueFill",   (0.85, 0.92, 1.00))
ORANGE    = make_material("Orange",     (0.93, 0.52, 0.18))
ORANGE_FILL = make_material("OrangeFill",(1.00, 0.93, 0.84))
GREEN     = make_material("Green",      (0.20, 0.62, 0.38))
GREEN_FILL = make_material("GreenFill", (0.88, 0.97, 0.91))
RED       = make_material("Red",        (0.84, 0.21, 0.21))
BLACK     = make_material("Black",      (0.05, 0.05, 0.05))
PANEL_FILL = make_material("PanelFill", (0.985, 0.985, 0.985))

# ============================================================
# BASIC HELPERS
# ============================================================

def apply_mat(obj, mat):
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)

def add_plane(name, center, width, height, mat, z=0.0):
    bpy.ops.mesh.primitive_plane_add(location=(center[0], center[1], z))
    obj = bpy.context.object
    obj.name = name
    obj.scale = (width / 2, height / 2, 1)
    apply_mat(obj, mat)
    return obj

def add_circle(name, center, radius, mat, z=0.02):
    bpy.ops.mesh.primitive_circle_add(
        vertices=40,
        radius=radius,
        fill_type='NGON',
        location=(center[0], center[1], z)
    )
    obj = bpy.context.object
    obj.name = name
    apply_mat(obj, mat)
    return obj

def add_text(name, text, location, size=0.32, mat=BLACK, align="CENTER", z=0.03):
    curve = bpy.data.curves.new(name, type="FONT")
    curve.body = text
    curve.size = size
    curve.align_x = align
    curve.align_y = "CENTER"

    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.location = (location[0], location[1], z)
    obj.rotation_euler = (0, 0, 0)
    apply_mat(obj, mat)
    return obj

def add_polyline(name, points, mat, thickness=0.025, cyclic=False, z=0.04):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 1
    curve.bevel_depth = thickness
    curve.bevel_resolution = 3

    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)

    for i, p in enumerate(points):
        spline.points[i].co = (p[0], p[1], z, 1.0)

    spline.use_cyclic_u = cyclic

    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    apply_mat(obj, mat)
    return obj

def add_line(name, p0, p1, mat, thickness=0.025, z=0.04):
    return add_polyline(name, [p0, p1], mat, thickness=thickness, cyclic=False, z=z)

def add_dashed_line(name, p0, p1, mat, dash=0.22, gap=0.14, thickness=0.022, z=0.05):
    p0 = Vector((p0[0], p0[1]))
    p1 = Vector((p1[0], p1[1]))
    length = (p1 - p0).length
    if length == 0:
        return
    direction = (p1 - p0).normalized()

    d = 0.0
    idx = 0
    while d < length:
        a = p0 + direction * d
        b = p0 + direction * min(d + dash, length)
        add_line(f"{name}_{idx}", a, b, mat, thickness=thickness, z=z)
        d += dash + gap
        idx += 1

def add_rect_outline(name, center, width, height, mat, thickness=0.025, z=0.05):
    cx, cy = center
    hw = width / 2
    hh = height / 2
    pts = [
        (cx - hw, cy - hh),
        (cx + hw, cy - hh),
        (cx + hw, cy + hh),
        (cx - hw, cy + hh),
    ]
    return add_polyline(name, pts, mat, thickness=thickness, cyclic=True, z=z)

def draw_bbox(name, points, fill_mat, outline_mat, pad_x=0.30, pad_y=0.30, z_fill=0.01, z_outline=0.05):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]

    xmin, xmax = min(xs) - pad_x, max(xs) + pad_x
    ymin, ymax = min(ys) - pad_y, max(ys) + pad_y

    cx = 0.5 * (xmin + xmax)
    cy = 0.5 * (ymin + ymax)
    w = xmax - xmin
    h = ymax - ymin

    add_plane(name + "_fill", (cx, cy), w, h, fill_mat, z=z_fill)
    add_rect_outline(name + "_outline", (cx, cy), w, h, outline_mat, thickness=0.025, z=z_outline)

def draw_panel(panel_center_x, title, subtitle=None, width=8.7, height=5.6):
    add_plane("PanelFill", (panel_center_x, 0), width, height, PANEL_FILL, z=-0.02)
    add_rect_outline("PanelBorder", (panel_center_x, 0), width, height, MIDGRAY, thickness=0.018, z=0.06)
    add_text("PanelTitle", title, (panel_center_x, 2.35), size=0.36, mat=BLACK)
    if subtitle:
        add_text("PanelSubtitle", subtitle, (panel_center_x, 2.00), size=0.22, mat=MIDGRAY)

def shifted(points, dx=0.0, dy=0.0):
    return [(x + dx, y + dy) for (x, y) in points]

# ============================================================
# FIGURE 1: HOW SAH EVALUATES SPLITS
# ============================================================

def build_sah_split_figure():
    scene.render.filepath = "//figure_sah_split.png"

    panel_x = [-9.0, 0.0, 9.0]

    # same primitives in all panels
    primitives = [
        (-2.7,  0.15),
        (-2.1, -0.30),
        (-1.5,  0.42),
        (-0.5,  0.72),
        ( 0.2, -0.12),
        ( 1.5,  0.46),
        ( 2.1, -0.18),
        ( 2.7,  0.10),
    ]

    # ---------------- panel (a): candidate splits ----------------
    draw_panel(panel_x[0], "(a) Candidate split positions",
               "evaluate splits between consecutive primitives")

    pts = shifted(primitives, dx=panel_x[0], dy=0)
    draw_bbox("ParentA", pts, LIGHTGRAY, MIDGRAY, pad_x=0.45, pad_y=0.55)

    for i, p in enumerate(pts):
        add_circle(f"A_prim_{i}", p, 0.12, DARK)

    xs = sorted([p[0] for p in pts])
    for i in range(len(xs) - 1):
        xmid = 0.5 * (xs[i] + xs[i+1])
        add_dashed_line(f"A_split_{i}", (xmid, -1.15), (xmid, 1.25), RED,
                        dash=0.16, gap=0.12, thickness=0.018)

    add_text("A_axis", "sorted primitive centroids along split axis",
             (panel_x[0], -2.08), size=0.22, mat=MIDGRAY)

    # ---------------- panel (b): unfavorable split ----------------
    draw_panel(panel_x[1], "(b) Unfavorable split",
               "one child box remains large -> higher SAH cost")

    pts = shifted(primitives, dx=panel_x[1], dy=0)
    draw_bbox("ParentB", pts, LIGHTGRAY, MIDGRAY, pad_x=0.45, pad_y=0.55)

    bad_split_idx = 2   # split after the 2nd primitive
    left_pts = pts[:bad_split_idx]
    right_pts = pts[bad_split_idx:]

    draw_bbox("BadLeft", left_pts, BLUE_FILL, BLUE, pad_x=0.28, pad_y=0.28)
    draw_bbox("BadRight", right_pts, ORANGE_FILL, ORANGE, pad_x=0.28, pad_y=0.38)

    for i, p in enumerate(pts):
        add_circle(f"B_prim_{i}", p, 0.12, DARK)

    x_split = 0.5 * (pts[bad_split_idx - 1][0] + pts[bad_split_idx][0])
    add_dashed_line("B_split", (x_split, -1.15), (x_split, 1.25), RED,
                    dash=0.18, gap=0.12, thickness=0.024)

    add_text("B_label1", "left child", (panel_x[1] - 2.0, 1.52), size=0.22, mat=BLUE)
    add_text("B_label2", "right child", (panel_x[1] + 1.7, 1.52), size=0.22, mat=ORANGE)
    add_text("B_cost", "high SAH cost", (panel_x[1], -2.08), size=0.28, mat=RED)

    # ---------------- panel (c): favorable split ----------------
    draw_panel(panel_x[2], "(c) Favorable split",
               "tighter child boxes -> lower SAH cost")

    pts = shifted(primitives, dx=panel_x[2], dy=0)
    draw_bbox("ParentC", pts, LIGHTGRAY, MIDGRAY, pad_x=0.45, pad_y=0.55)

    good_split_idx = 5  # split after the 5th primitive
    left_pts = pts[:good_split_idx]
    right_pts = pts[good_split_idx:]

    draw_bbox("GoodLeft", left_pts, BLUE_FILL, BLUE, pad_x=0.28, pad_y=0.28)
    draw_bbox("GoodRight", right_pts, GREEN_FILL, GREEN, pad_x=0.28, pad_y=0.28)

    for i, p in enumerate(pts):
        add_circle(f"C_prim_{i}", p, 0.12, DARK)

    x_split = 0.5 * (pts[good_split_idx - 1][0] + pts[good_split_idx][0])
    add_dashed_line("C_split", (x_split, -1.15), (x_split, 1.25), RED,
                    dash=0.18, gap=0.12, thickness=0.024)

    add_text("C_label1", "left child", (panel_x[2] - 1.2, 1.52), size=0.22, mat=BLUE)
    add_text("C_label2", "right child", (panel_x[2] + 2.0, 1.52), size=0.22, mat=GREEN)
    add_text("C_cost", "low SAH cost", (panel_x[2], -2.08), size=0.28, mat=GREEN)

# ============================================================
# FIGURE 2: FULL-SWEEP SAH VS. WALD'S BINNING
# ============================================================

def build_binning_figure():
    scene.render.filepath = "//figure_wald_binning.png"

    panel_x = [-6.5, 6.5]

    # same primitives in both panels
    primitives = [
        (-3.1, 0.25),
        (-2.6,-0.05),
        (-2.2, 0.38),
        (-1.6, 0.08),
        (-0.8, 0.48),
        (-0.4,-0.18),
        ( 0.6, 0.28),
        ( 1.5, 0.08),
        ( 2.0, 0.45),
        ( 2.9,-0.08),
    ]

    # ---------------- panel (a): full-sweep SAH ----------------
    draw_panel(panel_x[0], "(a) Full-sweep SAH",
               "evaluate all candidate splits between sorted primitives",
               width=11.5, height=5.6)

    pts = shifted(primitives, dx=panel_x[0], dy=0.15)
    add_line("FS_axis", (panel_x[0] - 3.8, -1.20), (panel_x[0] + 3.8, -1.20), MIDGRAY, thickness=0.018)

    for i, p in enumerate(pts):
        add_circle(f"FS_prim_{i}", p, 0.11, DARK)

    xs = sorted([p[0] for p in pts])
    for i in range(len(xs) - 1):
        xmid = 0.5 * (xs[i] + xs[i+1])
        add_dashed_line(f"FS_split_{i}", (xmid, -0.92), (xmid, 1.00), RED,
                        dash=0.14, gap=0.10, thickness=0.018)

    add_text("FS_count", r"n − 1 candidate splits per axis", (panel_x[0], -2.00), size=0.28, mat=RED)
    add_text("FS_label", "primitive centroids", (panel_x[0], 1.52), size=0.22, mat=MIDGRAY)

    # ---------------- panel (b): Wald's binned SAH ----------------
    draw_panel(panel_x[1], "(b) Wald's binned SAH",
               "group primitives into bins; evaluate only bin boundaries",
               width=11.5, height=5.6)

    pts = shifted(primitives, dx=panel_x[1], dy=0.15)

    # draw bins
    bin_left = panel_x[1] - 3.6
    bin_right = panel_x[1] + 3.6
    num_bins = 5
    bin_width = (bin_right - bin_left) / num_bins
    bin_y = -0.15
    bin_h = 1.45

    for i in range(num_bins):
        cx = bin_left + (i + 0.5) * bin_width
        # alternate subtle fills
        fill = LIGHTGRAY if i % 2 == 0 else PANEL_FILL
        add_plane(f"Bin_{i}", (cx, bin_y), bin_width * 0.98, bin_h, fill, z=0.00)
        add_rect_outline(f"BinOutline_{i}", (cx, bin_y), bin_width * 0.98, bin_h, MIDGRAY, thickness=0.012, z=0.05)
        add_text(f"BinLabel_{i}", f"b{i+1}", (cx, -1.05), size=0.20, mat=MIDGRAY)

    # primitives
    for i, p in enumerate(pts):
        add_circle(f"BS_prim_{i}", p, 0.11, DARK)

    # candidate splits only at bin boundaries
    for i in range(1, num_bins):
        x = bin_left + i * bin_width
        add_dashed_line(f"BS_split_{i}", (x, -0.85), (x, 1.00), RED,
                        dash=0.18, gap=0.12, thickness=0.022)

    add_text("BS_count", r"b − 1 candidate splits per axis", (panel_x[1], -2.00), size=0.28, mat=GREEN)
    add_text("BS_note", r"typically b ≪ n", (panel_x[1], -2.32), size=0.22, mat=MIDGRAY)

# ============================================================
# CAMERA
# ============================================================

bpy.ops.object.camera_add(location=(0, 0, 20))
camera = bpy.context.object
camera.data.type = "ORTHO"
camera.data.ortho_scale = 26.0
camera.rotation_euler = (0, 0, 0)
scene.camera = camera

# ============================================================
# BUILD CHOSEN FIGURE
# ============================================================

if FIGURE == "sah_split":
    build_sah_split_figure()
elif FIGURE == "wald_binning":
    build_binning_figure()
else:
    raise ValueError("Unknown FIGURE setting.")

# ============================================================
# FINISH
# ============================================================

bpy.context.view_layer.update()

print("Done.")
print("Current figure:", FIGURE)
print("Output path:", scene.render.filepath)
print("Press Numpad 0 to inspect the camera, then F12 to render.")
# Uncomment the next line if you want automatic rendering:
# bpy.ops.render.render(write_still=True)