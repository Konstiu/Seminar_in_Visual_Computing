
import bpy
import math
from mathutils import Vector, Euler

# ============================================================
# CLEAN SCENE
# ============================================================

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

scene = bpy.context.scene

scene.render.engine = "CYCLES"
scene.cycles.samples = 64

# Double the original width
scene.render.resolution_x = 4400
scene.render.resolution_y = 1200
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False

# ============================================================
# WHITE BACKGROUND
# ============================================================

world = bpy.data.worlds.new("White Background")
scene.world = world
world.use_nodes = True

world.node_tree.nodes["Background"].inputs[
    "Color"
].default_value = (1, 1, 1, 1)

world.node_tree.nodes["Background"].inputs[
    "Strength"
].default_value = 1.0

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

        links.new(
            shader.outputs["Emission"],
            output.inputs["Surface"]
        )

    else:
        bsdf = nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (*color, 1)
        bsdf.inputs["Roughness"].default_value = 0.7

    return mat


ROOT = material(
    "Root - dark gray", (0.22, 0.24, 0.27), True
)

HIT = material(
    "Intersected - blue", (0.10, 0.42, 0.80), True
)

MISS = material(
    "Skipped - orange", (0.88, 0.43, 0.15), True
)

DEEP = material(
    "Deeper level - green", (0.10, 0.57, 0.32), True
)

RAY = material(
    "Ray - red", (0.85, 0.07, 0.12), True
)

BLUE_OBJECT = material(
    "Blue geometry", (0.40, 0.65, 0.87)
)

ORANGE_OBJECT = material(
    "Orange geometry", (0.89, 0.69, 0.46)
)

GRAY_OBJECT = material(
    "Gray geometry", (0.65, 0.68, 0.72)
)

# Additional materials for the tree diagram

EDGE = material(
    "Tree edge", (0.35, 0.37, 0.40), True
)

SKIPPED_EDGE = material(
    "Skipped tree edge", (0.65, 0.65, 0.65), True
)

TEXT = material(
    "Text", (0.08, 0.08, 0.08), True
)

WHITE = material(
    "White node background", (1.0, 1.0, 1.0), True
)

LEAF_BLUE = material(
    "Blue leaf", (0.40, 0.65, 0.87), True
)

LEAF_ORANGE = material(
    "Orange leaf", (0.89, 0.69, 0.46), True
)

LEAF_GRAY = material(
    "Gray leaf", (0.65, 0.68, 0.72), True
)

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

def wire_box(
    name,
    center,
    dimensions,
    mat,
    rotation_deg=0,
    thickness=0.018
):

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

    rot = Euler(
        (0, 0, math.radians(rotation_deg)), "XYZ"
    )

    center = Vector(center)

    corners = [
        center + rot.to_matrix() @ Vector(p)
        for p in corners
    ]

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
# HELPER: ARROW
# ============================================================

def arrow(
    name,
    start,
    end,
    mat,
    thickness=0.028,
    arrow_length=0.24,
    arrow_radius=0.095
):

    start = Vector(start)
    end = Vector(end)

    direction = (end - start).normalized()

    line(name, [start, end], mat, thickness)

    arrow_center = end - direction * arrow_length / 2

    bpy.ops.mesh.primitive_cone_add(
        vertices=24,
        radius1=arrow_radius,
        radius2=0,
        depth=arrow_length,
        location=arrow_center
    )

    obj = bpy.context.object
    obj.name = name + " - arrowhead"

    obj.rotation_euler = direction.to_track_quat(
        "Z", "Y"
    ).to_euler()

    obj.data.materials.append(mat)

    return obj


# ============================================================
# LEFT PANEL: ORIGINAL SPATIAL REPRESENTATION
# ============================================================

initial_objects = set(scene.objects)

# Left group
sphere(
    "Left object A",
    (-2.55, -0.65, 0.00),
    0.33,
    BLUE_OBJECT
)

sphere(
    "Left object B",
    (-1.25, -0.60, 0.22),
    0.31,
    GRAY_OBJECT
)

# Right group
sphere(
    "Right object A",
    (1.10, 1.00, -0.10),
    0.33,
    ORANGE_OBJECT
)

sphere(
    "Right object B",
    (2.30, 1.05, 0.20),
    0.34,
    GRAY_OBJECT
)

# Root node
wire_box(
    "Root",
    center=(0.0, 0.60, 0.0),
    dimensions=(7.6, 4.5, 2.8),
    mat=ROOT,
    thickness=0.014
)

# Left child
wire_box(
    "Left child - intersected",
    center=(-1.90, -0.65, 0.05),
    dimensions=(3.0, 1.40, 1.5),
    mat=HIT,
    rotation_deg=8,
    thickness=0.023
)

# Right child
wire_box(
    "Right child - skipped",
    center=(1.70, 1.00, 0.05),
    dimensions=(3.1, 1.40, 1.5),
    mat=MISS,
    rotation_deg=-10,
    thickness=0.023
)

# Grandchild
wire_box(
    "Grandchild",
    center=(-2.55, -0.65, 0.00),
    dimensions=(0.84, 0.84, 0.84),
    mat=DEEP,
    rotation_deg=8,
    thickness=0.018
)

# Original ray
arrow(
    "Spatial ray",
    start=(-4.55, -0.65, 0.00),
    end=(4.25, -0.65, 0.00),
    mat=RAY
)

# Store all objects belonging to the spatial illustration
spatial_objects = list(set(scene.objects) - initial_objects)

# ============================================================
# CAMERA
# ============================================================

def aim_camera(camera, target):
    direction = Vector(target) - camera.location

    camera.rotation_euler = direction.to_track_quat(
        "-Z", "Y"
    ).to_euler()


bpy.ops.object.camera_add(location=(5.0, -11.5, 7.0))

camera = bpy.context.object
camera.name = "Combined Figure Camera"
camera.data.type = "ORTHO"

# Exactly twice the original orthographic width
camera.data.ortho_scale = 21.6

aim_camera(camera, (0.0, 0.4, 0.0))

scene.camera = camera

bpy.context.view_layer.update()

# ============================================================
# CAMERA COORDINATE SYSTEM
# ============================================================

camera_rotation = camera.matrix_world.to_quaternion()

CAM_RIGHT = (
    camera_rotation @ Vector((1, 0, 0))
).normalized()

CAM_UP = (
    camera_rotation @ Vector((0, 1, 0))
).normalized()

CAM_FORWARD = (
    camera_rotation @ Vector((0, 0, -1))
).normalized()

FIGURE_CENTER = Vector((0.0, 0.4, 0.0))

# Each panel occupies half the image width
PANEL_WIDTH = camera.data.ortho_scale / 2

LEFT_CENTER = -PANEL_WIDTH / 2
RIGHT_CENTER = PANEL_WIDTH / 2

# ============================================================
# MOVE SPATIAL REPRESENTATION TO LEFT PANEL
# ============================================================

# Shift along the camera's horizontal axis rather than
# along the global X axis. This preserves the projection.

LEFT_SHIFT = CAM_RIGHT * LEFT_CENTER

for obj in spatial_objects:
    obj.location += LEFT_SHIFT

# ============================================================
# HELPERS: CAMERA-FACING TREE DIAGRAM
# ============================================================

def panel_point(u, v, depth=0.0):
    """
    Convert 2D figure coordinates to 3D world coordinates.

    Positive depth moves the object towards the camera.
    """

    return (
        FIGURE_CENTER
        + CAM_RIGHT * u
        + CAM_UP * v
        - CAM_FORWARD * depth
    )


def diagram_line(
    name,
    points,
    mat=EDGE,
    thickness=0.018,
    depth=0.0
):

    world_points = [
        panel_point(u, v, depth)
        for u, v in points
    ]

    return line(name, world_points, mat, thickness)


def diagram_arrow(
    name,
    start,
    end,
    mat=RAY,
    thickness=0.025,
    depth=0.12
):

    return arrow(
        name,
        panel_point(*start, depth),
        panel_point(*end, depth),
        mat,
        thickness=thickness,
        arrow_length=0.16,
        arrow_radius=0.065
    )


def dashed_line(
    name,
    start,
    end,
    mat=SKIPPED_EDGE,
    thickness=0.015,
    dash_length=0.13,
    gap_length=0.10,
    depth=0.02
):

    a = Vector(start)
    b = Vector(end)

    distance = (b - a).length

    if distance == 0:
        return

    direction = (b - a).normalized()

    position = 0.0
    index = 0

    while position < distance:

        p1 = a + direction * position

        p2 = a + direction * min(
            position + dash_length,
            distance
        )

        diagram_line(
            f"{name} - dash {index}",
            [p1, p2],
            mat,
            thickness,
            depth
        )

        position += dash_length + gap_length
        index += 1


# ============================================================
# HELPER: CAMERA-FACING TEXT
# ============================================================

def diagram_text(
    name,
    body,
    u,
    v,
    size=0.22,
    mat=TEXT,
    depth=0.2
):

    curve = bpy.data.curves.new(name, "FONT")

    curve.body = body
    curve.size = size
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"

    obj = bpy.data.objects.new(name, curve)

    bpy.context.collection.objects.link(obj)

    obj.location = panel_point(u, v, depth)
    obj.rotation_euler = camera.rotation_euler.copy()

    obj.data.materials.append(mat)

    return obj


# ============================================================
# HELPER: CAMERA-FACING RECTANGULAR NODE
# ============================================================

def diagram_node(
    name,
    center,
    width,
    height,
    border_mat,
    label=None,
    label_size=0.22
):

    u, v = center

    hw = width / 2
    hh = height / 2

    corners = [
        (u - hw, v - hh),
        (u + hw, v - hh),
        (u + hw, v + hh),
        (u - hw, v + hh)
    ]

    # White background to hide edges behind the node
    vertices = [
        panel_point(x, y, 0.10)
        for x, y in corners
    ]

    mesh = bpy.data.meshes.new(name + " mesh")

    mesh.from_pydata(
        vertices,
        [],
        [(0, 1, 2, 3)]
    )

    mesh.update()

    obj = bpy.data.objects.new(name, mesh)

    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(WHITE)

    # Colored outline
    diagram_line(
        name + " - outline",
        corners + [corners[0]],
        border_mat,
        thickness=0.025,
        depth=0.15
    )

    if label is not None:

        diagram_text(
            name + " - label",
            label,
            u,
            v,
            size=label_size,
            mat=border_mat,
            depth=0.20
        )

    return obj


# ============================================================
# HELPER: CAMERA-FACING PRIMITIVE
# ============================================================

def diagram_primitive(
    name,
    center,
    mat,
    radius=0.24,
    depth=0.18
):

    u, v = center

    segments = 48

    vertices = [
        panel_point(
            u + radius * math.cos(2 * math.pi * i / segments),
            v + radius * math.sin(2 * math.pi * i / segments),
            depth
        )
        for i in range(segments)
    ]

    mesh = bpy.data.meshes.new(name + " mesh")

    mesh.from_pydata(
        vertices,
        [],
        [tuple(range(segments))]
    )

    mesh.update()

    obj = bpy.data.objects.new(name, mesh)

    bpy.context.collection.objects.link(obj)

    obj.data.materials.append(mat)

    return obj


# ============================================================
# RIGHT PANEL: HIERARCHICAL REPRESENTATION
# ============================================================

# Convert tree-local coordinates to figure coordinates

def tree_pos(x, y):
    return (RIGHT_CENTER + x, y)


# Node positions

root = tree_pos(0.0, 1.90)

left_child = tree_pos(-2.10, 0.65)
right_child = tree_pos(2.10, 0.65)

deep = tree_pos(-3.15, -0.65)

left_object_b = tree_pos(-1.05, -0.65)

right_object_a = tree_pos(1.05, -0.65)
right_object_b = tree_pos(3.15, -0.65)

deep_object = tree_pos(-3.15, -1.90)

NODE_W = 1.65
NODE_H = 0.65

# ============================================================
# TREE EDGES
# ============================================================

def connect_nodes(
    name,
    parent,
    child,
    mat=EDGE,
    dashed=False
):

    start = (
        parent[0],
        parent[1] - NODE_H / 2
    )

    end = (
        child[0],
        child[1] + NODE_H / 2
    )

    if dashed:

        dashed_line(
            name,
            start,
            end,
            mat=mat
        )

    else:

        diagram_line(
            name,
            [start, end],
            mat=mat
        )


# Root to both children
connect_nodes(
    "Root to left child",
    root,
    left_child
)

connect_nodes(
    "Root to right child",
    root,
    right_child
)

# Left subtree
connect_nodes(
    "Left child to grandchild",
    left_child,
    deep
)

connect_nodes(
    "Left child to object B",
    left_child,
    left_object_b
)

connect_nodes(
    "Grandchild to object A",
    deep,
    deep_object
)

# Skipped right subtree
connect_nodes(
    "Skipped right object A",
    right_child,
    right_object_a,
    mat=SKIPPED_EDGE,
    dashed=True
)

connect_nodes(
    "Skipped right object B",
    right_child,
    right_object_b,
    mat=SKIPPED_EDGE,
    dashed=True
)

# ============================================================
# TREE NODES
# ============================================================

diagram_node(
    "Root node",
    root,
    NODE_W,
    NODE_H,
    ROOT,
    label="Root"
)

diagram_node(
    "Left interior node",
    left_child,
    NODE_W,
    NODE_H,
    HIT,
    label="Hit"
)

diagram_node(
    "Right interior node",
    right_child,
    NODE_W,
    NODE_H,
    MISS,
    label="Miss"
)

diagram_node(
    "Grandchild node",
    deep,
    NODE_W,
    NODE_H,
    DEEP,
    label="Hit"
)

# ============================================================
# LEAF GEOMETRY
# ============================================================

diagram_primitive(
    "Left primitive A",
    deep_object,
    LEAF_BLUE
)

diagram_primitive(
    "Left primitive B",
    left_object_b,
    LEAF_GRAY
)

diagram_primitive(
    "Right primitive A",
    right_object_a,
    LEAF_ORANGE
)

diagram_primitive(
    "Right primitive B",
    right_object_b,
    LEAF_GRAY
)

# ============================================================
# TRAVERSAL PATH
# ============================================================

def traversal_arrow(name, parent, child):

    start = (
        parent[0],
        parent[1] - NODE_H / 2 - 0.04
    )

    end = (
        child[0],
        child[1] + NODE_H / 2 + 0.04
    )

    diagram_arrow(
        name,
        start,
        end,
        RAY
    )


# Ray entering the hierarchy
diagram_arrow(
    "Ray entering hierarchy",
    (root[0], root[1] + 0.85),
    (root[0], root[1] + NODE_H / 2 + 0.04),
    RAY
)

# Highlight the successful path
traversal_arrow(
    "Ray through root",
    root,
    left_child
)

traversal_arrow(
    "Ray through left child",
    left_child,
    deep
)

traversal_arrow(
    "Ray reaching primitive",
    deep,
    deep_object
)

# ============================================================
# NODE ANNOTATIONS
# ============================================================

diagram_text(
    "Root annotation",
    "Root node",
    root[0] + 1.65,
    root[1],
    size=0.20
)

diagram_text(
    "Interior annotation",
    "Interior nodes",
    RIGHT_CENTER,
    0.65,
    size=0.19
)

diagram_text(
    "Skipped annotation",
    "Subtree skipped",
    right_child[0],
    -0.04,
    size=0.19,
    mat=MISS
)

diagram_text(
    "Leaf annotation",
    "Leaf primitives",
    RIGHT_CENTER,
    -1.52,
    size=0.20
)

# ============================================================
# PANEL LABELS
# ============================================================

diagram_text(
    "Spatial panel label",
    "(a) Spatial representation",
    LEFT_CENTER,
    -2.63,
    size=0.25
)

diagram_text(
    "Tree panel label",
    "(b) Hierarchical representation",
    RIGHT_CENTER,
    -2.63,
    size=0.25
)

# ============================================================
# LIGHTING
# ============================================================

bpy.ops.object.light_add(
    type="AREA",
    location=Vector((-3, -4, 8)) + LEFT_SHIFT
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

# The available looks can differ between Blender versions.
# Use a neutral fallback when necessary.

try:
    scene.view_settings.look = "Medium High Contrast"
except (TypeError, ValueError):
    scene.view_settings.look = "None"

scene.view_settings.exposure = 0
scene.view_settings.gamma = 1

# ============================================================
# FINISH
# ============================================================

scene.render.filepath = "//bvh_hierarchy_combined.png"

bpy.context.view_layer.update()

print("Combined BVH illustration created successfully.")
print("Resolution: 4400 x 1200")
print("Left panel: spatial representation")
print("Right panel: hierarchical representation")
print("Press Numpad 0 to inspect the camera.")
print("Press F12 to render.")

# Uncomment to render automatically:
# bpy.ops.render.render(write_still=True)
