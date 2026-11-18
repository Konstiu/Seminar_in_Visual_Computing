import bpy
import math
from mathutils import Vector

# ============================================================
# 1. CLEAN SCENE AND RENDER SETTINGS
# ============================================================

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 32
scene.render.resolution_x = 2400
scene.render.resolution_y = 1100
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False

world = bpy.data.worlds.new("White Background")
world.use_nodes = True
scene.world = world
world.use_nodes = True

bg = world.node_tree.nodes.get("Background")
bg.inputs["Color"].default_value = (1, 1, 1, 1)
bg.inputs["Strength"].default_value = 1.0

# ============================================================
# 2. MATERIALS
# ============================================================

def make_material(name, color):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)

    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*color, 1)
    emission.inputs["Strength"].default_value = 1

    mat.node_tree.links.new(
        emission.outputs["Emission"],
        output.inputs["Surface"]
    )
    return mat


OBJECT = make_material("Geometry", (0.48, 0.53, 0.58))
AABB_FILL = make_material("AABB fill", (0.88, 0.93, 0.98))
AABB_LINE = make_material("AABB outline", (0.20, 0.43, 0.72))

KDOP_FILL = make_material("Slab volume fill", (0.86, 0.95, 0.89))
KDOP_LINE = make_material("Slab volume outline", (0.10, 0.54, 0.35))

GUIDE = make_material("Slab boundary guides", (0.40, 0.60, 0.50))
TEXT = make_material("Text", (0.15, 0.18, 0.22))
NORMAL = make_material("Normal arrows", (0.65, 0.31, 0.14))


# ============================================================
# 3. DRAWING HELPERS
# ============================================================

def polygon(name, points, mat, z=0):
    mesh = bpy.data.meshes.new(name + " Mesh")

    verts = [(x, y, z) for x, y in points]
    face = tuple(range(len(points)))

    mesh.from_pydata(verts, [], [face])
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)

    return obj


def draw_line(name, points, mat, width=0.015, z=0.2):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = width
    curve.bevel_resolution = 3

    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)

    for i, (x, y) in enumerate(points):
        spline.points[i].co = (x, y, z, 1)

    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)

    return obj


def outline(name, points, mat, width=0.018, z=0.25):
    draw_line(
        name,
        points + [points[0]],
        mat,
        width,
        z
    )


def dashed_line(name, start, end, mat,
                dash=0.085, gap=0.065, z=0.12):
    a = Vector(start)
    b = Vector(end)

    direction = b - a
    length = direction.length

    if length < 1e-8:
        return

    direction.normalize()
    pos = 0
    count = 0

    while pos < length:
        stop = min(pos + dash, length)

        p0 = a + direction * pos
        p1 = a + direction * stop

        draw_line(
            name + str(count),
            [(p0.x, p0.y), (p1.x, p1.y)],
            mat,
            width=0.007,
            z=z
        )

        pos += dash + gap
        count += 1


def add_text(name, content, x, y, size=0.19):
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = content
    curve.size = size
    curve.align_x = "CENTER"

    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.location = (x, y, 0.5)
    obj.data.materials.append(TEXT)

    return obj


# ============================================================
# 4. OBJECT GEOMETRY
#
# An irregular elongated shape, identical in both panels.
# ============================================================

shape = [
    (-1.55, -0.88),
    (-1.19, -1.03),
    (-0.78, -0.67),
    (-0.29, -0.51),
    (0.03, -0.16),
    (0.52,  0.10),
    (0.93,  0.52),
    (1.50,  0.79),
    (1.24,  1.05),
    (0.79,  0.84),
    (0.35,  0.57),
    (-0.12, 0.34),
    (-0.49, -0.04),
    (-1.03, -0.43)
]

LEFT_X = -2.85
RIGHT_X = 2.85


def translated(points, dx, dy=0):
    return [(x + dx, y + dy) for x, y in points]


# ============================================================
# 5. LEFT PANEL: AXIS-ALIGNED BOUNDING BOX
# ============================================================

pad = 0.14

xmin = min(p[0] for p in shape) - pad
xmax = max(p[0] for p in shape) + pad
ymin = min(p[1] for p in shape) - pad
ymax = max(p[1] for p in shape) + pad

aabb = [
    (xmin, ymin),
    (xmax, ymin),
    (xmax, ymax),
    (xmin, ymax)
]

polygon(
    "AABB Fill",
    translated(aabb, LEFT_X),
    AABB_FILL,
    z=0.05
)

outline(
    "AABB Outline",
    translated(aabb, LEFT_X),
    AABB_LINE,
    width=0.022
)

polygon(
    "Left Geometry",
    translated(shape, LEFT_X),
    OBJECT,
    z=0.18
)

add_text("Left Label", "Axis-aligned bounding box",
         LEFT_X, 1.83, 0.22)


# ============================================================
# 6. RIGHT PANEL: SLAB-BASED BOUNDING VOLUME
#
# We use four fixed normal directions:
#   (1, 0)
#   (0, 1)
#   (1, 1) / sqrt(2)
#   (1,-1) / sqrt(2)
#
# Each direction defines TWO parallel boundary lines.
# Their intersection forms a convex 8-DOP (2D analogue).
# ============================================================

root2 = math.sqrt(2)

normals = [
    (1.0, 0.0),
    (0.0, 1.0),
    (1/root2, 1/root2),
    (1/root2, -1/root2)
]

slabs = []

for nx, ny in normals:
    projections = [
        nx*x + ny*y for x, y in shape
    ]

    near = min(projections) - 0.10
    far = max(projections) + 0.10

    slabs.append((nx, ny, near, far))


# ============================================================
# 7. HALF-PLANE CLIPPING
#
# Construct the actual intersection of all slabs.
# ============================================================

def clip_halfplane(points, nx, ny, limit, keep_less):
    if not points:
        return []

    result = []

    def signed_value(p):
        value = nx*p[0] + ny*p[1] - limit
        return value if keep_less else -value

    previous = points[-1]
    previous_value = signed_value(previous)

    for current in points:
        current_value = signed_value(current)

        previous_inside = previous_value <= 1e-9
        current_inside = current_value <= 1e-9

        if previous_inside != current_inside:
            t = previous_value / (
                previous_value - current_value
            )

            intersection = (
                previous[0] + t*(current[0]-previous[0]),
                previous[1] + t*(current[1]-previous[1])
            )

            result.append(intersection)

        if current_inside:
            result.append(current)

        previous = current
        previous_value = current_value

    return result


# Start with a large rectangle
kdop = [
    (-4, -4),
    (4, -4),
    (4, 4),
    (-4, 4)
]

for nx, ny, near, far in slabs:
    kdop = clip_halfplane(
        kdop, nx, ny, far, keep_less=True
    )

    kdop = clip_halfplane(
        kdop, nx, ny, near, keep_less=False
    )


# ============================================================
# 8. DRAW EXTENDED SLAB BOUNDARY LINES
#
# Show only the two diagonal slab directions.
# The horizontal and vertical directions are already
# familiar from the AABB panel.
# ============================================================

for i, (nx, ny, near, far) in enumerate(slabs):
    if i < 2:
        continue

    # Tangent direction along the line
    tx, ty = -ny, nx
    extent = 2.35

    for j, offset in enumerate((near, far)):
        cx = nx * offset
        cy = ny * offset

        p0 = (
            cx - tx*extent + RIGHT_X,
            cy - ty*extent
        )

        p1 = (
            cx + tx*extent + RIGHT_X,
            cy + ty*extent
        )

        dashed_line(
            "Slab Guide " + str(i) + "-" + str(j),
            p0,
            p1,
            GUIDE
        )


polygon(
    "Slab Volume Fill",
    translated(kdop, RIGHT_X),
    KDOP_FILL,
    z=0.055
)

outline(
    "Slab Volume Outline",
    translated(kdop, RIGHT_X),
    KDOP_LINE,
    width=0.026,
    z=0.30
)

polygon(
    "Right Geometry",
    translated(shape, RIGHT_X),
    OBJECT,
    z=0.20
)

add_text(
    "Right Label",
    "Bounding volume from four slabs",
    RIGHT_X,
    1.83,
    0.22
)


# ============================================================
# 9. CAMERA
# ============================================================

bpy.ops.object.camera_add(location=(0, 0, 12))
camera = bpy.context.object
camera.name = "Top-down Orthographic Camera"

camera.data.type = "ORTHO"
camera.data.ortho_scale = 11.0

# Look straight down at XY plane
camera.rotation_euler = (0, 0, 0)
camera.rotation_euler = (
    math.radians(0),
    0,
    0
)

# Cameras look along local -Z.
scene.camera = camera


# ============================================================
# 10. FINISH
# ============================================================

scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "Medium High Contrast"

scene.render.filepath = "//slab_comparison.png"

print("2D slab comparison created.")
print("Press Numpad 0 for camera view.")
print("Press F12 to render.")
