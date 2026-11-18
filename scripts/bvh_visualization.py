import bpy
import math
from mathutils import Vector, Euler

# ============================================================
# CLEAN SCENE
# ============================================================

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

scene = bpy.context.scene

# Blender 4.x / 5.x compatible render engine
scene.render.engine = "CYCLES"
scene.cycles.samples = 64

scene.render.resolution_x = 2200
scene.render.resolution_y = 1200
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"

# White background
world = bpy.data.worlds.new("White Background")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (
    1, 1, 1, 1
)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0

# ============================================================
# MATERIALS
# ============================================================

def material(name, color, emission=False):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True

    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    if emission:
        nodes.clear()

        output = nodes.new("ShaderNodeOutputMaterial")
        shader = nodes.new("ShaderNodeEmission")

        shader.inputs["Color"].default_value = (*color, 1)
        shader.inputs["Strength"].default_value = 1.0

        links.new(shader.outputs["Emission"], output.inputs["Surface"])

    else:
        bsdf = nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (*color, 1)
        bsdf.inputs["Roughness"].default_value = 0.7

    return mat


ROOT = material("Root - dark gray", (0.22, 0.24, 0.27), True)
HIT = material("Intersected - blue", (0.10, 0.42, 0.80), True)
MISS = material("Skipped - orange", (0.88, 0.43, 0.15), True)
DEEP = material("Deeper level - green", (0.10, 0.57, 0.32), True)
RAY = material("Ray - red", (0.85, 0.07, 0.12), True)

BLUE_OBJECT = material("Blue geometry", (0.40, 0.65, 0.87))
ORANGE_OBJECT = material("Orange geometry", (0.89, 0.69, 0.46))
GRAY_OBJECT = material("Gray geometry", (0.65, 0.68, 0.72))

# ============================================================
# HELPER: DRAW 3D LINE
# ============================================================

def line(name, points, mat, thickness=0.018):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 1
    curve.bevel_depth = thickness
    curve.bevel_resolution = 3

    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)

    for i, p in enumerate(points):
        spline.points[i].co = (*p, 1)

    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)

    return obj


# ============================================================
# HELPER: ROTATED WIREFRAME BOX
# ============================================================

def wire_box(name, center, dimensions, mat,
             rotation_deg=0, thickness=0.018):

    hx, hy, hz = [d / 2 for d in dimensions]

    corners = [
        (-hx, -hy, -hz),
        ( hx, -hy, -hz),
        ( hx,  hy, -hz),
        (-hx,  hy, -hz),
        (-hx, -hy,  hz),
        ( hx, -hy,  hz),
        ( hx,  hy,  hz),
        (-hx,  hy,  hz),
    ]

    rot = Euler((0, 0, math.radians(rotation_deg)), "XYZ")
    center = Vector(center)

    corners = [center + rot.to_matrix() @ Vector(p)
               for p in corners]

    edges = [
        (0, 1), (1, 2), (2, 3), (3, 0),
        (4, 5), (5, 6), (6, 7), (7, 4),
        (0, 4), (1, 5), (2, 6), (3, 7),
    ]

    for i, (a, b) in enumerate(edges):
        line(
            f"{name} - edge {i}",
            [corners[a], corners[b]],
            mat,
            thickness
        )


# ============================================================
# HELPER: GEOMETRIC OBJECTS
# ============================================================

def sphere(name, location, radius, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=32,
        ring_count=16,
        radius=radius,
        location=location
    )
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)

    for face in obj.data.polygons:
        face.use_smooth = True

    return obj


# ============================================================
# GEOMETRY
#
# Two spatially separated groups of objects.
# A ray will intersect the LEFT group, but miss the RIGHT.
# ============================================================

# Left group
sphere("Left object A", (-2.55, -0.65, 0.00), 0.33, BLUE_OBJECT)
sphere("Left object B", (-1.25, -0.60, 0.22), 0.31, GRAY_OBJECT)

# Right group
sphere("Right object A", (1.10, 1.00, -0.10), 0.33, ORANGE_OBJECT)
sphere("Right object B", (2.30, 1.05, 0.20), 0.34, GRAY_OBJECT)

# ============================================================
# BOUNDING VOLUME HIERARCHY
# ============================================================

# Root enclosing ALL geometry and child boxes
wire_box(
    "Root",
    center=(0.0, 0.60, 0.0),
    dimensions=(7.6, 4.5, 2.8),
    mat=ROOT,
    thickness=0.014
)

# Left child: intersected by ray
wire_box(
    "Left child - intersected",
    center=(-1.90, -0.65, 0.05),
    dimensions=(3.0, 1.40, 1.5),
    mat=HIT,
    rotation_deg=8,
    thickness=0.023
)

# Right child: completely missed by ray
wire_box(
    "Right child - skipped",
    center=(1.70, 1.00, 0.05),
    dimensions=(3.1, 1.40, 1.5),
    mat=MISS,
    rotation_deg=-10,
    thickness=0.023
)

# Grandchild containing the first left object
wire_box(
    "Grandchild",
    center=(-2.55, -0.65, 0.00),
    dimensions=(0.84, 0.84, 0.84),
    mat=DEEP,
    rotation_deg=8,
    thickness=0.018
)

# ============================================================
# RAY WITH ARROWHEAD
# ============================================================

start = Vector((-4.55, -0.65, 0.00))
end = Vector((4.25, -0.65, 0.00))

direction = (end - start).normalized()

# Ray as a line
line("Ray", [start, end], RAY, thickness=0.028)

# Arrowhead
arrow_length = 0.24
arrow_radius = 0.095

arrow_center = end - direction * arrow_length / 2

bpy.ops.mesh.primitive_cone_add(
    vertices=24,
    radius1=arrow_radius,
    radius2=0,
    depth=arrow_length,
    location=arrow_center
)

arrow = bpy.context.object
arrow.name = "Ray direction"
arrow.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
arrow.data.materials.append(RAY)

# ============================================================
# CAMERA
# ============================================================

def aim_camera(camera, target):
    direction = Vector(target) - camera.location
    camera.rotation_euler = direction.to_track_quat(
        "-Z", "Y"
    ).to_euler()


# Slightly above and at an angle
bpy.ops.object.camera_add(location=(5.0, -11.5, 7.0))
camera = bpy.context.object
camera.name = "Figure Camera"
camera.data.type = "ORTHO"
camera.data.ortho_scale = 10.8

aim_camera(camera, (0.0, 0.4, 0.0))
scene.camera = camera

# ============================================================
# LIGHTING
# ============================================================

bpy.ops.object.light_add(
    type="AREA",
    location=(-3, -4, 8)
)
light = bpy.context.object
light.name = "Soft Lighting"
light.data.energy = 900
light.data.shape = "DISK"
light.data.size = 8

# ============================================================
# COLOR MANAGEMENT
# ============================================================

scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "Medium High Contrast"
scene.view_settings.exposure = 0
scene.view_settings.gamma = 1

# ============================================================
# FINISH
# ============================================================

scene.render.filepath = "//bvh_hierarchy.png"

print("BVH illustration created successfully.")
print("Press Numpad 0 to inspect the camera.")
print("Press F12 to render.")
