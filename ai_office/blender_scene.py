"""Trusted Blender 4.x script. Run through native_render, never as model code."""
import json
import math
import sys

import bpy
from mathutils import Vector


def aim(obj, point):
    obj.rotation_euler = (Vector(point) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def material(name, rgb):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Roughness"].default_value = 0.42
    shader.inputs["Metallic"].default_value = 0.25
    return mat


def main():
    spec, output = sys.argv[sys.argv.index("--") + 1:]
    with open(spec, encoding="utf-8") as handle:
        data = json.load(handle)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 8
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 960, 540
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.frame_start, scene.frame_end = 1, data["seconds"] * 24
    scene.world = bpy.data.worlds.new("ORDO World")
    scene.world.color = (0.12, 0.12, 0.12)
    for i, item in enumerate(data["objects"]):
        op = {"cube": bpy.ops.mesh.primitive_cube_add, "sphere": bpy.ops.mesh.primitive_uv_sphere_add,
              "cylinder": bpy.ops.mesh.primitive_cylinder_add}[item["shape"]]
        op(location=item["position"])
        obj = bpy.context.object
        obj.scale = item["scale"]
        obj.data.materials.append(material(f"Object {i}", item["color"]))
        obj.keyframe_insert(data_path="rotation_euler", frame=1)
        obj.rotation_euler.z = item["spin"] * 2 * math.pi
        obj.keyframe_insert(data_path="rotation_euler", frame=scene.frame_end)
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -5.2))
    bpy.context.object.data.materials.append(material("Floor", (0.025, 0.025, 0.025)))
    bpy.ops.object.camera_add(location=(12, -15, 10))
    camera = bpy.context.object
    camera.data.lens = 43
    aim(camera, (0, 0, 0))
    scene.camera = camera
    camera.keyframe_insert(data_path="location", frame=1)
    camera.keyframe_insert(data_path="rotation_euler", frame=1)
    camera.location = (10, -14, 8)
    aim(camera, (0, 0, 0))
    camera.keyframe_insert(data_path="location", frame=scene.frame_end)
    camera.keyframe_insert(data_path="rotation_euler", frame=scene.frame_end)
    for loc, energy, size in [((5,-5,8), 2200, 5), ((-5,1,5), 1700, 4), ((0,6,7), 2600, 4)]:
        bpy.ops.object.light_add(type="AREA", location=loc)
        light = bpy.context.object
        light.data.energy, light.data.shape, light.data.size = energy, 'DISK', size
        aim(light, (0,0,0))
    scene.render.image_settings.file_format = 'FFMPEG'
    scene.render.ffmpeg.format = 'MPEG4'
    scene.render.ffmpeg.codec = 'H264'
    scene.render.ffmpeg.audio_codec = 'NONE'
    scene.render.filepath = output
    scene.render.use_file_extension = False
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
