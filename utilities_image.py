"""Post processing of baked images: tiled (UDIM) aware pixel access, denoisers and the curvature filter"""

import os
import shutil
import tempfile

import bpy
import numpy as np


# Modes that encode exact IDs or lines, denoising would damage them
NO_DENOISE_MODES = {'id_element', 'id_material', 'selection', 'uv', 'wireframe'}


def read_pixels(image):
    width, height = image.size
    buffer = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(buffer)
    return buffer.reshape(height, width, 4)


def write_pixels(image, pixels):
    image.pixels.foreach_set(np.ascontiguousarray(pixels, dtype=np.float32).ravel())
    image.update()


def _process_single(image, func, size):
    if size and tuple(image.size) != tuple(size):
        image.scale(*size)
    if func:
        write_pixels(image, func(read_pixels(image)))


def process_image(image, func=None, size=None):
    """Apply func(pixels) -> pixels to every tile of the image, optionally resizing the tiles first"""
    if image.source != 'TILED':
        _process_single(image, func, size)
        return

    # Python can only access the first tile, so process every tile through a temporary file
    folder = tempfile.mkdtemp(prefix="textools_")
    extension, file_format = ('.exr', 'OPEN_EXR') if image.is_float else ('.png', 'PNG')
    colorspace = image.colorspace_settings.name
    try:
        image.filepath_raw = os.path.join(folder, "tile.<UDIM>" + extension)
        image.file_format = file_format
        image.save()
        if image.packed_files:
            # reload() would otherwise bring back the packed pixels instead of the processed files
            image.unpack(method='REMOVE')
        for tile in image.tiles:
            path = os.path.join(folder, f"tile.{tile.number}{extension}")
            tile_image = bpy.data.images.load(path, check_existing=False)
            tile_image.colorspace_settings.name = colorspace
            tile_image.alpha_mode = 'CHANNEL_PACKED'
            _process_single(tile_image, func, size)
            tile_image.filepath_raw = path
            tile_image.file_format = file_format
            tile_image.save()
            bpy.data.images.remove(tile_image)
        image.reload()
        image.pack()
        # The temporary folder is about to disappear, leave the image unsaved
        image.filepath_raw = ''
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def invert(pixels):
    pixels[..., :3] = 1.0 - pixels[..., :3]
    return pixels


# ---------------------------------------------------------------- Denoising

def _temp_float_image(name, pixels):
    height, width = pixels.shape[:2]
    image = bpy.data.images.new(name, width=width, height=height, alpha=True, float_buffer=True)
    image.colorspace_settings.name = 'Non-Color'
    opaque = pixels.copy()
    opaque[..., 3] = 1.0
    write_pixels(image, opaque)
    return image


def _render_to_array(scene, width, height, folder):
    render = scene.render
    render.resolution_x, render.resolution_y = width, height
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1.0
    render.image_settings.file_format = 'OPEN_EXR'
    render.image_settings.color_mode = 'RGBA'
    render.image_settings.color_depth = '32'
    render.use_file_extension = True
    render.dither_intensity = 0.0
    scene.view_settings.view_transform = 'Raw'
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    path = os.path.join(folder, "denoised.exr")
    render.filepath = path
    bpy.ops.render.render(write_still=True, scene=scene.name)

    result = bpy.data.images.load(path, check_existing=False)
    result.colorspace_settings.name = 'Non-Color'
    pixels = read_pixels(result).copy()
    bpy.data.images.remove(result)
    return pixels


def _new_temp_scene():
    scene = bpy.data.scenes.new("TexTools_denoise")
    camera_data = bpy.data.cameras.new("TexTools_denoise")
    camera = bpy.data.objects.new("TexTools_denoise", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    return scene, camera


def _denoise_oidn(source, folder):
    scene, camera = _new_temp_scene()
    tree = bpy.data.node_groups.new("TexTools_denoise", 'CompositorNodeTree')
    try:
        tree.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
        node_image = tree.nodes.new('CompositorNodeImage')
        node_image.image = source
        node_denoise = tree.nodes.new('CompositorNodeDenoise')
        node_output = tree.nodes.new('NodeGroupOutput')
        tree.links.new(node_image.outputs['Image'], node_denoise.inputs['Image'])
        tree.links.new(node_denoise.outputs['Image'], node_output.inputs['Image'])
        scene.compositing_node_group = tree
        scene.render.use_compositing = True
        width, height = source.size
        return _render_to_array(scene, width, height, folder)
    finally:
        camera_data = camera.data
        bpy.data.scenes.remove(scene)
        bpy.data.objects.remove(camera)
        bpy.data.cameras.remove(camera_data)
        bpy.data.node_groups.remove(tree)


def optix_available():
    addon = bpy.context.preferences.addons.get('cycles')
    if not addon:
        return False
    try:
        devices = addon.preferences.get_devices_for_type('OPTIX')
    except (ValueError, AttributeError):
        return False
    return any(device.type == 'OPTIX' for device in devices)


def _denoise_optix(source, folder):
    """Render the texture on a plane, seen by an orthographic camera, with the Cycles OptiX denoiser"""
    width, height = source.size
    scene, camera = _new_temp_scene()
    mesh = bpy.data.meshes.new("TexTools_denoise")
    material = bpy.data.materials.new("TexTools_denoise")
    plane = None
    try:
        half_x, half_y = width / max(width, height), height / max(width, height)
        mesh.from_pydata([(-half_x, -half_y, 0), (half_x, -half_y, 0), (half_x, half_y, 0), (-half_x, half_y, 0)],
                         [], [(0, 1, 2, 3)])
        uv_layer = mesh.uv_layers.new()
        for loop, uv in zip(uv_layer.uv, ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop.vector = uv

        material.use_nodes = True
        nodes = material.node_tree.nodes
        nodes.clear()
        node_image = nodes.new('ShaderNodeTexImage')
        node_image.image = source
        node_image.interpolation = 'Closest'
        node_image.extension = 'EXTEND'
        node_emission = nodes.new('ShaderNodeEmission')
        node_output = nodes.new('ShaderNodeOutputMaterial')
        material.node_tree.links.new(node_image.outputs['Color'], node_emission.inputs['Color'])
        material.node_tree.links.new(node_emission.outputs['Emission'], node_output.inputs['Surface'])
        mesh.materials.append(material)

        plane = bpy.data.objects.new("TexTools_denoise", mesh)
        scene.collection.objects.link(plane)
        camera.location = (0, 0, 1)
        camera.data.type = 'ORTHO'
        camera.data.ortho_scale = 2.0

        scene.render.engine = 'CYCLES'
        cycles = scene.cycles
        cycles.device = 'GPU'
        cycles.samples = 1
        cycles.use_adaptive_sampling = False
        cycles.filter_width = 0.01
        cycles.max_bounces = 0
        cycles.use_denoising = True
        cycles.denoiser = 'OPTIX'
        cycles.denoising_input_passes = 'RGB'
        return _render_to_array(scene, width, height, folder)
    finally:
        camera_data = camera.data
        bpy.data.scenes.remove(scene)
        if plane:
            bpy.data.objects.remove(plane)
        bpy.data.objects.remove(camera)
        bpy.data.cameras.remove(camera_data)
        bpy.data.meshes.remove(mesh)
        bpy.data.materials.remove(material)


def denoise_pixels(pixels, denoiser):
    """Denoise the RGB channels, the stored values are processed as-is and alpha is preserved"""
    source = _temp_float_image("TexTools_denoise", pixels)
    folder = tempfile.mkdtemp(prefix="textools_")
    try:
        backend = _denoise_optix if denoiser == 'OPTIX' else _denoise_oidn
        result = backend(source, folder)
    finally:
        bpy.data.images.remove(source)
        shutil.rmtree(folder, ignore_errors=True)

    output = pixels.copy()
    output[..., :3] = np.maximum(result[..., :3], 0.0)
    return output


# ---------------------------------------------------------------- Curvature

# Offset of each detail level (relative to the Curvature Size) and its weight when layered over the previous ones
CURVATURE_LEVELS = ((0.1, 1.0), (0.2, 0.6), (0.4, 0.5), (0.6, 0.4), (0.8, 0.3), (1.0, 0.2))
CURVE_X = np.linspace(0.0, 1.0, 11)
CURVE_Y = (0.0, 0.0042, 0.0209, 0.0693, 0.1897, 0.4679, 0.6141, 0.7308, 0.8289, 0.9164, 1.0)


def _shift(channel, offset, axis):
    """Sample channel at (position + offset) along axis, linearly interpolated and clamped to the edges"""
    length = channel.shape[axis]
    positions = np.clip(np.arange(length) + offset, 0, length - 1)
    lower = np.floor(positions).astype(int)
    upper = np.minimum(lower + 1, length - 1)
    shape = [1, 1]
    shape[axis] = length
    factor = (positions - lower).astype(np.float32).reshape(shape)
    return np.take(channel, lower, axis) * (1 - factor) + np.take(channel, upper, axis) * factor


def _blur(channel, radius=2):
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / (radius / 2)) ** 2)
    kernel /= kernel.sum()
    for axis in (0, 1):
        pad = [(radius, radius) if a == axis else (0, 0) for a in (0, 1)]
        padded = np.pad(channel, pad, mode='edge')
        length = channel.shape[axis]
        channel = sum(weight * np.take(padded, np.arange(i, i + length), axis) for i, weight in enumerate(kernel))
    return channel


def curvature(pixels, size, flip_y=False):
    """Convert a tangent space normal map into a curvature map (convex is bright, concave is dark)"""
    red, green = pixels[..., 0], pixels[..., 1]
    sign_y = -1.0 if flip_y else 1.0
    result = None
    for scale, weight in CURVATURE_LEVELS:
        offset = size * scale / 2
        horizontal = _shift(red, offset, 1) - _shift(red, -offset, 1)
        vertical = (_shift(green, offset, 0) - _shift(green, -offset, 0)) * sign_y
        level = 0.5 + 0.25 * (horizontal + vertical)
        level = np.interp(np.clip(_blur(level), 0, 1), CURVE_X, CURVE_Y)
        result = level if result is None else result * (1 - weight) + level * weight

    output = pixels.copy()
    output[..., :3] = result[..., None]
    return output
