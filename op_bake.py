import bpy
import os
import time

from . import utilities_ui
from . import utilities_uv
from . import settings
from . import utilities_bake as ub
from . import utilities_image

from .settings import tt_settings, prefs

# Notes: https://docs.blender.org/manual/en/dev/render/blender_render/bake.html
modes = {
    # 'displacement':              ub.BakeMode(type='DISPLACEMENT', use_project=True, engine='CYCLES'),
    'normal_tangent_bevel': ub.BakeMode('bake_bevel_normal', type='NORMAL', color=(0.5, 0.5, 1, 1),
                                        params=["bake_bevel_samples", "bake_bevel_size"]),
    'normal_object_bevel': ub.BakeMode('bake_bevel_normal', type='NORMAL', color=(0.5, 0.5, 1, 1),
                                       normal_space='OBJECT', params=["bake_bevel_samples", "bake_bevel_size"]),
    'thickness': ub.BakeMode('bake_thickness',
                             params=["bake_samples", "bake_thickness_distance", "bake_thickness_contrast",
                                     "bake_thickness_local"]),
    'bevel_mask': ub.BakeMode('bake_bevel_mask', params=["bake_bevel_samples", "bake_bevel_size"]),
    'wireframe': ub.BakeMode('bake_wireframe', params=["bake_wireframe_size"]),
    'selection': ub.BakeMode('bake_vertex_color', setVColor=ub.setup_vertex_color_selection),
    'dust': ub.BakeMode('bake_dust', setVColor=ub.setup_vertex_color_dirty),
    'id_element': ub.BakeMode('bake_vertex_color', setVColor=ub.setup_vertex_color_id_element),
    'id_material': ub.BakeMode('bake_vertex_color', setVColor=ub.setup_vertex_color_id_material),
    'cavity': ub.BakeMode('bake_cavity', setVColor=ub.setup_vertex_color_dirty),
    'position': ub.BakeMode('bake_position'),
    'paint_base': ub.BakeMode('bake_paint_base'),
    'base_color': ub.BakeMode(type='EMIT', relink={'needed': True, 'b': ub.chs['ech'], 'n': 0}),
    'sss_color': ub.BakeMode(type='EMIT', relink={'needed': True, 'b': ub.chs['ech'], 'n': ub.chs['scch']}),
    'specular_tint': ub.BakeMode(type='EMIT', relink={'needed': True, 'b': ub.chs['ech'], 'n': ub.chs['stch']}),
    'specular': ub.BakeMode(type='ROUGHNESS', relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['sch']}),
    'sss_strength': ub.BakeMode(type='ROUGHNESS', relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['ssch']}),
    'metallic': ub.BakeMode(type='ROUGHNESS', relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['mch']}),
    'anisotropic': ub.BakeMode(type='ROUGHNESS', relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['ach']}),
    'anisotropic_rotation': ub.BakeMode(type='ROUGHNESS',
                                        relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['arch']}),
    'sheen': ub.BakeMode(type='ROUGHNESS', relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['shch']}),
    'sheen_tint': ub.BakeMode(type='EMIT', relink={'needed': True, 'b': ub.chs['ech'], 'n': ub.chs['shtch']}),
    'clearcoat': ub.BakeMode(type='ROUGHNESS', relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['cch']}),
    'clearcoat_roughness': ub.BakeMode(type='ROUGHNESS',
                                       relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['crch']}),
    'transmission_roughness': ub.BakeMode(type='ROUGHNESS',
                                          relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['trch']}),
    'normal_object': ub.BakeMode(type='NORMAL', color=(0.5, 0.5, 1, 1), normal_space='OBJECT'),
    'normal_tangent': ub.BakeMode(type='NORMAL', color=(0.5, 0.5, 1, 1), use_project=True),
    'curvature': ub.BakeMode(type='NORMAL', use_project=True, params=["bake_curvature_size"], composite="curvature"),
    'ao': ub.BakeMode(type='AO', params=["bake_samples"], engine='CYCLES'),
    'shadow': ub.BakeMode(type='SHADOW', params=["bake_samples"]),
    'combined': ub.BakeMode(type='COMBINED', params=["bake_samples"]),
    'glossiness': ub.BakeMode(type='ROUGHNESS', invert=True),
    'roughness': ub.BakeMode(type='ROUGHNESS'),
    'diffuse': ub.BakeMode(type='DIFFUSE'),
    'environment': ub.BakeMode(type='ENVIRONMENT'),
    'transmission': ub.BakeMode(type='TRANSMISSION'),
    # Cycles' own 'UV' bake type returns black images, so the coordinates are baked as emission
    'uv': ub.BakeMode('TT_bake_uv', type='EMIT'),
    'emission': ub.BakeMode(type='EMIT'),
}

if settings.bversion >= 2.91:
    modes['emission_strength'] = ub.BakeMode(type='ROUGHNESS',
                                             relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['esch']})
    modes['alpha'] = ub.BakeMode(type='ROUGHNESS', relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['alch']})
else:
    modes['alpha'] = ub.BakeMode(type='ROUGHNESS', relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['esch']})


class op(bpy.types.Operator):
    bl_idname = "uv.textools_bake"
    bl_label = "Bake"
    bl_description = "Bake selected objects"

    @classmethod
    def poll(cls, context):

        if len(settings.sets) == 0:
            settings.bake_error = ""
            return False

        bake_mode = utilities_ui.get_bake_mode()
        if bake_mode not in modes:
            settings.bake_error = ""
            return False

        if bake_mode in {'ao', 'normal_tangent', 'normal_object', 'curvature', 'environment', 'uv', 'shadow'}:
            settings.bake_error = ""
            return True
        bake_settings = bpy.context.scene.render.bake
        if bake_mode == 'combined':
            if not any((bake_settings.use_pass_direct, bake_settings.use_pass_indirect, bake_settings.use_pass_emit)):
                settings.bake_error = "Lighting or Emit pass needed"
                return False
            settings.bake_error = ""
            return True

        if modes[bake_mode].setVColor or not modes[bake_mode].material:
            def is_bakeable(obj):
                if len(obj.data.materials) <= 0:  # There are no material slots
                    settings.bake_error = "Materials needed"
                    return False
                elif not any(obj.data.materials):  # All material slots are empty
                    settings.bake_error = "Materials needed"
                    return False
                else:
                    for slot in obj.material_slots:
                        if slot.material is not None:
                            if not slot.material.use_nodes:
                                settings.bake_error = "Nodal materials needed"
                                return False
                            if not ub.find_bsdf(slot.material)[1]:
                                bool_alpha_ignore = prefs().bool_alpha_ignore
                                bool_clean_transmission = prefs().bool_clean_transmission
                                builtin_modes_material = {'diffuse', 'emission', 'roughness', 'glossiness',
                                                          'transmission'}
                                if modes[bake_mode].relink['needed'] or (
                                        bool_clean_transmission and bake_mode == 'transmission') or \
                                        (bool_alpha_ignore and bake_mode not in builtin_modes_material):
                                    settings.bake_error = "BSDF nodes needed"
                                    return False
                    # else:
                    # 	settings.bake_error = "Materials needed"
                    # 	return False
                settings.bake_error = ""
                return True

            for bset in settings.sets:
                if (len(bset.objects_high) + len(bset.objects_float)) == 0:
                    if not modes[bake_mode].material:
                        for obj in bset.objects_low:
                            if not is_bakeable(obj):
                                return False
                else:
                    if not modes[bake_mode].material:
                        for obj in (bset.objects_high + bset.objects_float):
                            if not is_bakeable(obj):
                                return False

        settings.bake_error = ""
        return True

    def execute(self, context):
        startTime = time.perf_counter()
        circular_report = [False, ]
        color_report = [False, ]

        if prefs().bool_clean_transmission:
            modes['transmission'] = ub.BakeMode(type='ROUGHNESS',
                                              relink={'needed': True, 'b': ub.chs['rch'], 'n': ub.chs['tch']})
        else:
            modes['transmission'] = ub.BakeMode(type='TRANSMISSION')

        bake_mode = utilities_ui.get_bake_mode()

        if bake_mode not in modes:
            self.report({'ERROR_INVALID_INPUT'},
                        "Unknown mode '{}' only available: '{}'".format(bake_mode, ", ".join(modes.keys())))
            return {'CANCELLED'}

        # Store Selection
        active_object = bpy.context.view_layer.objects.active
        selected_objects = [obj for obj in bpy.context.selected_objects]
        pre_selection_mode = None
        if active_object:
            pre_selection_mode = bpy.context.active_object.mode
        ub.store_bake_settings()

        if prefs().bake_device != 'DEFAULT':
            bpy.context.scene.cycles.device = prefs().bake_device
        bpy.context.scene.render.engine = modes[bake_mode].engine  # Switch render engine

        # Avoid weird rendering problems when Progressive Refine is activated from Blender 2.90
        if settings.bversion < 3:
            bpy.context.scene.cycles.use_progressive_refine = False
        # Make it sure that an Image, and not a Vertex Colors layer, is the target of the bake
        if settings.bversion >= 2.92:
            bpy.context.scene.render.bake.target = 'IMAGE_TEXTURES'
        # Disable denoising until it is properly implemented for baking
        if settings.bversion >= 3:
            bpy.context.scene.cycles.use_denoising = False

        # Render sets
        denoise_report = []
        result = bake(
            self=self,
            mode=bake_mode,
            size=tt_settings().size,
            bake_force=tt_settings().bake_force,
            sampling_scale=int(tt_settings().bake_sampling),
            circular_report=circular_report,
            color_report=color_report,
            selected=selected_objects,
            active=active_object,
            pre_selection_mode=pre_selection_mode,
            denoise_report=denoise_report
        )
        if result == {'CANCELLED'}:
            ub.restore_bake_settings()
            return result

        elapsed = round(time.perf_counter() - startTime, 2)
        if circular_report[0]:
            if color_report[0]:
                self.report({'WARNING'},
                            f"Possible Circular Dependency: a previously baked image may have affected the new bake; "
                            f"{color_report[0]} Baking finished in {elapsed}s")
            else:
                self.report({'WARNING'},
                            f"Possible Circular Dependency: a previously baked image may have affected the new bake. "
                            f"Baking finished in {elapsed}s")
        else:
            if color_report[0]:
                self.report({'WARNING'}, f"{color_report[0]}. Baking finished in {elapsed}s.")
            else:
                self.report({'INFO'}, f"Baking finished in {elapsed}s.")
        if denoise_report:
            self.report({'WARNING'}, denoise_report[0])

        return {'FINISHED'}


def bake(self, mode, size, bake_force, sampling_scale, circular_report, color_report, selected, active,
         pre_selection_mode, denoise_report):
    print(f"Bake '{mode}'")

    # Get the baking sets / pairs
    sets = settings.sets

    for bset in sets:
        # Requires 1+ low poly objects
        if len(bset.objects_low) == 0:
            self.report({'ERROR_INVALID_INPUT'}, f"No low poly object as part of the '{bset.name}' set")
            return {'CANCELLED'}
        # Check for UV maps
        for obj in bset.objects_low:
            try:
                if obj.name not in bpy.data.objects: raise ReferenceError
            except ReferenceError:
                continue
            if (not obj.data.uv_layers) or len(obj.data.uv_layers) == 0:
                self.report({'ERROR_INVALID_INPUT'}, f"No UV map available for '{obj.name}'")
                return {'CANCELLED'}
        # Check for cage inconsistencies
        if len(bset.objects_cage) > 0 and (len(bset.objects_low) != len(bset.objects_cage)):
            self.report({'ERROR_INVALID_INPUT'},
                        f"{len(bset.objects_cage)}x cage objects do not match {len(bset.objects_low)}x low poly objects in set '{bset.name}'")
            return {'CANCELLED'}

    # Disable edit mode
    if bpy.context.view_layer.objects.active != None and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    bool_emission_strength_ignore = prefs().bool_emission_ignore
    bool_alpha_ignore = prefs().bool_alpha_ignore
    render_width = sampling_scale * size[0]
    render_height = sampling_scale * size[1]

    # Get custom materials
    material_loaded = get_material(mode)

    # Setup properties of the custom material_loaded
    if material_loaded:
        setup_material_loaded(mode, material_loaded)

    # If baking Material ID, make sure the color for each material is consistent between bakes
    if mode == 'id_material':
        # Try to redirect deleted materials which were recovered with undo
        if len(ub.allMaterials) > 0:
            for i, mtl in enumerate(ub.allMaterials):
                try:
                    mtl.name
                except:
                    ub.allMaterials[i] = bpy.data.materials.get(ub.allMaterialsNames[i])
        else:  # Store a persistent ordered list of all originally used materials in the scene
            ub.allMaterials = [mtl for mtl in bpy.data.materials if (mtl is not None and mtl.users != 0)]
            ub.allMaterialsNames = [mtl.name for mtl in ub.allMaterials]

    # If baking Element ID, make sure the color for each element is consistent between bakes
    if mode == 'id_element':
        ub.elementsCount = 0

    # Create dictionaries to remember original and temporary -copied- materials used in the baked objects
    previous_materials = {}
    copied_materials = {}
    # Container to save existing UDIM tile names of each set
    tiles = []

    for bset in sets:
        for obj in (bset.objects_low + bset.objects_high + bset.objects_float):
            try:
                if obj.name not in bpy.data.objects: raise ReferenceError
            except ReferenceError:
                continue
            if obj not in previous_materials:
                previous_materials[obj] = []
                for i, mtl in enumerate(obj.data.materials):
                    if mtl is None:
                        previous_materials[obj].append(None)
                    else:
                        previous_materials[obj].append(obj.data.materials[i].name)

    # Substitute original materials for copied ones to avoid restoral after tuning
    def use_copied_mtls(obj):
        for i, mtl in enumerate(obj.data.materials):
            if mtl is not None:
                if mtl.name not in copied_materials:
                    mat_copied = mtl.copy()
                    obj.data.materials[i] = mat_copied
                    copied_materials[mtl.name] = mat_copied.name
                else:
                    obj.data.materials[i] = copied_materials[mtl.name]

    def use_material_loaded(obj):
        if len(obj.data.materials) > 0:
            for i in range(len(obj.data.materials)):
                obj.data.materials[i] = bpy.data.materials[material_loaded]
        else:
            obj.data.materials.append(bpy.data.materials[material_loaded])

    for bset in settings.sets:
        valid_low = []
        for obj in bset.objects_low:
            try:
                if obj.name in bpy.data.objects: valid_low.append(obj)
            except ReferenceError:
                continue

        valid_high_float = []
        for obj in (bset.objects_high + bset.objects_float):
            try:
                if obj.name in bpy.data.objects: valid_high_float.append(obj)
            except ReferenceError:
                continue
        if (len(bset.objects_high) + len(bset.objects_float)) == 0:
            tiles.append(utilities_uv.get_UDIM_tiles(valid_low))
            for obj in valid_low:
                if material_loaded:
                    use_material_loaded(obj)
                else:
                    use_copied_mtls(obj)
        else:
            tiles.append(utilities_uv.get_UDIM_tiles(valid_high_float))
            if material_loaded:
                for obj in bset.objects_low:
                    use_copied_mtls(obj)
                for obj in (bset.objects_high + bset.objects_float):
                    use_material_loaded(obj)
            else:
                for obj in (valid_low + valid_high_float):
                    use_copied_mtls(obj)

    relinkedMaterials = []
    EmissionIgnoredMaterials = []
    AlphaIgnoredMaterials = []

    bakeReadyMaterials = []  # Store references of materials where the baking image node is ready and an Avoid Circular Dependency action has been taken
    image = previous_image = imagecopy = None  # Store image references globally just in case they have to be used to bake all sets
    stored_images = []  # [image, previous_image, imagecopy] list of lists

    # Hide all cage objects in render
    render_state = {}
    for bset in sets:
        render_state[bset.name] = {}
        for obj_cage in bset.objects_cage:
            render_state[bset.name][obj_cage] = obj_cage.hide_render
            obj_cage.hide_render = True

    try:
        for s, bset in enumerate(sets):
            name_texture = f"{bset.name}_{mode}"
            if bake_force == "Single":
                name_texture = f"{sets[0].name}_{mode}"  # In Single mode, bake into the same texture
            # path = bpy.path.abspath("//{}.tga".format(name_texture))

            is_clear = (not bake_force == "Single") or (bake_force == "Single" and s == 0)

            # Setup "image" to bake on and retrieve "previous_image": an image that exists in the blend file with the same name
            # than "image", maybe used in materials involved in the bake
            if is_clear:
                bakeReadyMaterials = []
                loaded = True
                if not material_loaded:
                    loaded = False

                image, previous_image = setup_image(color_report, mode, name_texture, render_width, render_height,
                                                    tiles[s], material_load=loaded)

                # Avoid Circular Dependency method A: Create image copy to use in existing nodes that may be affected
                # if baking directly in a "previous_image" whose source is an external file
                imagecopy = image.copy() if image == previous_image else None
                image_name = image.name
                previous_image_name = previous_image.name if previous_image else None
                imagecopy_name = imagecopy.name if imagecopy else None

                stored_images.append([image_name, previous_image_name, imagecopy_name, name_texture])

            def assign_tune_materials(obj, setup_bake_nodes=False):

                if material_loaded:
                    # If baking ID Materials, update the persistent ordered list of all materials in the scene
                    if mode == 'id_material':
                        for mtlname in previous_materials[obj]:
                            if mtlname and bpy.data.materials[mtlname] not in ub.allMaterials:
                                ub.allMaterials.append(bpy.data.materials[mtlname])
                                ub.allMaterialsNames.append(mtlname)
                    if modes[mode].setVColor:
                        ub.assign_vertex_color(obj)
                        if mode == 'id_material':
                            modes[mode].setVColor(obj, previous_materials)
                        else:
                            modes[mode].setVColor(obj)

                elif modes[mode].relink['needed']:
                    for slot in obj.material_slots:
                        if slot.material:
                            if slot.material not in relinkedMaterials:
                                relink_nodes(mode, slot.material)
                                relinkedMaterials.append(slot.material)
                            if modes[mode].type == 'EMIT' and settings.bversion >= 2.91:
                                if slot.material not in EmissionIgnoredMaterials:
                                    channel_ignore(modes['emission_strength'].relink['n'], slot.material)
                                    EmissionIgnoredMaterials.append(slot.material)
                            if (bool_alpha_ignore and mode != 'ao' and mode != 'diffuse') or mode == 'alpha':
                                if slot.material not in AlphaIgnoredMaterials:
                                    channel_ignore(modes['alpha'].relink['n'], slot.material)
                                    AlphaIgnoredMaterials.append(slot.material)
                    if setup_bake_nodes:
                        setup_image_bake_node(obj, bakeReadyMaterials, image_name, previous_image_name, imagecopy_name)

                elif bool_emission_strength_ignore and settings.bversion >= 2.91 and mode == 'emission':
                    for slot in obj.material_slots:
                        if slot.material and ub.find_bsdf(slot.material)[1]:
                            if slot.material not in EmissionIgnoredMaterials:
                                channel_ignore(modes['emission_strength'].relink['n'], slot.material)
                                EmissionIgnoredMaterials.append(slot.material)
                            if (bool_alpha_ignore and mode != 'ao' and mode != 'diffuse') or mode == 'alpha':
                                if slot.material not in AlphaIgnoredMaterials:
                                    channel_ignore(modes['alpha'].relink['n'], slot.material)
                                    AlphaIgnoredMaterials.append(slot.material)
                    if setup_bake_nodes:
                        setup_image_bake_node(obj, bakeReadyMaterials, image_name, previous_image_name, imagecopy_name)

                else:
                    if (bool_alpha_ignore and mode != 'ao' and mode != 'diffuse') or mode == 'alpha':
                        for slot in obj.material_slots:
                            if slot.material and ub.find_bsdf(slot.material)[1]:
                                if slot.material not in AlphaIgnoredMaterials:
                                    channel_ignore(modes['alpha'].relink['n'], slot.material)
                                    AlphaIgnoredMaterials.append(slot.material)
                    if setup_bake_nodes:
                        setup_image_bake_node(obj, bakeReadyMaterials, image_name, previous_image_name, imagecopy_name)

            # Assign Materials to Objects / tune the existing materials, and distribute temp bake image nodes
            if (len(bset.objects_high) + len(bset.objects_float)) == 0:
                # Low poly bake: Assign material to lowpoly or tune the existing material/s
                for obj in bset.objects_low:
                    try:
                        if obj.name not in bpy.data.objects: raise ReferenceError
                    except ReferenceError:
                        continue
                    if mode in {'ao', 'normal_tangent', 'normal_object', 'curvature', 'environment', 'uv', 'shadow',
                                'combined'}:
                        # Clean unused material slots?
                        # if len(obj.data.materials) > 0:
                        # 	if not any(obj.data.materials):	# All material slots are empty
                        # 		obj.active_material_index = 0
                        # 		for i in range(len(obj.material_slots)):
                        # 			bpy.ops.object.material_slot_remove({'object': obj})
                        if len(obj.material_slots) == 0 or (not all(obj.data.materials)):
                            if "TT_bake_node" not in bpy.data.materials:
                                bpy.data.materials.new(name="TT_bake_node")
                            if len(obj.material_slots) == 0:
                                obj.data.materials.append(bpy.data.materials["TT_bake_node"])
                            else:
                                for slot in obj.material_slots:
                                    if not slot.material:
                                        slot.material = bpy.data.materials["TT_bake_node"]
                    assign_tune_materials(obj, setup_bake_nodes=True)
                if material_loaded:
                    setup_image_bake_node(bset.objects_low[0], bakeReadyMaterials, image_name, previous_image_name,
                                          imagecopy_name)
            else:
                # High to low poly: Low poly requires any material to bake into image
                for obj in bset.objects_low:
                    try:
                        if obj.name not in bpy.data.objects: raise ReferenceError
                    except ReferenceError:
                        continue
                    if len(obj.material_slots) == 0 or (not all(obj.data.materials)):
                        if "TT_bake_node" not in bpy.data.materials:
                            bpy.data.materials.new(name="TT_bake_node")
                        if len(obj.material_slots) == 0:
                            obj.data.materials.append(bpy.data.materials["TT_bake_node"])
                        else:
                            for slot in obj.material_slots:
                                if not slot.material:
                                    slot.material = bpy.data.materials["TT_bake_node"]
                    setup_image_bake_node(obj, bakeReadyMaterials, image_name, previous_image_name, imagecopy_name)
                # Assign material to highpoly or tune the existing material/s
                for obj in (bset.objects_high + bset.objects_float):
                    try:
                        if obj.name not in bpy.data.objects: raise ReferenceError
                    except ReferenceError:
                        continue
                    assign_tune_materials(obj)

            print("Bake", bset.name)

            # Bake each low poly object in this set
            for i in range(len(bset.objects_low)):
                obj_low = None

                try:
                    candidate = bset.objects_low[i]
                    if candidate.name in bpy.data.objects:
                        obj_low = candidate
                except (ReferenceError, AttributeError) as e:
                    print(f"Warning: Could not access low poly object at index {i}: {e}")

                if obj_low is None:
                    if active and active.name in bpy.data.objects:
                        obj_low = active
                    else:
                        continue

                try:
                    obj_low.hide_render = False
                    obj_low.hide_viewport = False
                    obj_low.select_set(True)
                    bpy.context.view_layer.objects.active = obj_low
                except:
                    pass
                obj_cage = None if i >= len(bset.objects_cage) else bset.objects_cage[i]

                # Disable hide render
                obj_low.hide_render = False

                bpy.ops.object.select_all(action='DESELECT')
                obj_low.select_set(True)
                bpy.context.view_layer.objects.active = obj_low

                # if modes[mode].engine == 'BLENDER_EEVEE':	#TODO would this still be needed when the set background code has been moved to the next lines?
                # 	# Assign image to texture faces
                # 	bpy.ops.object.mode_set(mode='EDIT')
                # 	bpy.ops.mesh.select_all(action='SELECT')
                # 	for area in bpy.context.screen.areas:
                # 		if area.ui_type == 'UV':
                # 			area.spaces[0].image = image
                # 	# bpy.data.screens['UV Editing'].areas[1].spaces[0].image = image
                # 	bpy.ops.object.mode_set(mode='OBJECT')

                for obj_high in bset.objects_high:
                    obj_high.select_set(True)

                cycles_bake(mode, tt_settings().padding, sampling_scale, len(bset.objects_high) > 0, obj_cage)

                # Bake Floaters separate bake
                if len(bset.objects_float) > 0:
                    bpy.ops.object.select_all(action='DESELECT')
                    for obj_high in bset.objects_float:
                        obj_high.select_set(True)
                    obj_low.select_set(True)

                    cycles_bake(mode, 0, sampling_scale, len(bset.objects_float) > 0, obj_cage)

            # Operations to be made only after the bake is -or the bakes are- finished
            if (not bake_force == "Single") or (bake_force == "Single" and s == len(sets) - 1):
                finish_image(bpy.data.images[image_name], mode, size, denoise_report)

        # TODO: if autosave: image.save()


    finally:
        # Restore visibility in renders for cage objects
        for bset in sets:
            for obj_cage in bset.objects_cage:
                obj_cage.hide_render = render_state[bset.name][obj_cage]

        # Restore materials whether or not there is a problem during the baking
        for obj in previous_materials:
            try:
                if obj.name not in bpy.data.objects: raise ReferenceError
            except ReferenceError:
                continue
            if len(previous_materials[obj]) == 0:
                if len(obj.material_slots) > 0:
                    obj.active_material_index = 0
                    context_override = {'object': obj}
                    for i in range(len(obj.material_slots)):
                        with bpy.context.temp_override(**context_override):
                            bpy.ops.object.material_slot_remove()
            else:
                for i, mtlname in enumerate(previous_materials[obj]):
                    if mtlname is None:
                        obj.data.materials[i] = None
                    else:
                        obj.data.materials[i] = bpy.data.materials[mtlname]

            if material_loaded and modes[mode].setVColor:
                if 'TexTools_temp' in obj.data.color_attributes:
                    obj.data.color_attributes.remove(obj.data.color_attributes['TexTools_temp'])

        for mtl in copied_materials.values():
            bpy.data.materials.remove(bpy.data.materials[mtl], do_unlink=True)

        if "TT_bake_node" in bpy.data.materials:
            bpy.data.materials.remove(bpy.data.materials["TT_bake_node"], do_unlink=True)

        while ub.temp_node_groups:
            bpy.data.node_groups.remove(ub.temp_node_groups.pop())

        if material_loaded:
            bpy.data.materials.remove(bpy.data.materials[material_loaded], do_unlink=True)

        for images in stored_images:
            if images[1] and images[1] in bpy.data.images and bpy.data.images[images[0]] != bpy.data.images[images[1]]:
                # If Avoid Circular Dependency method B was used, change previous_image for the newly baked image in all materials
                # bpy.data.images[images[1]].user_remap(bpy.data.images[images[0]])
                for material in bpy.data.materials:
                    if material.use_nodes:
                        tree = material.node_tree
                        for node in tree.nodes:
                            if node.bl_idname == 'ShaderNodeTexImage':
                                if node.image == bpy.data.images[images[1]]:
                                    if material.name in copied_materials.values():
                                        circular_report[0] = True
                                    node.image = bpy.data.images[images[0]]

            # Force previous or temporary images to be removed (user related errors may be prompted in console, but the process should be stable)
            if images[2] and images[2] in bpy.data.images:
                # bpy.data.images[images[2]].user_clear()
                # bpy.data.batch_remove([bpy.data.images[images[2]]])
                bpy.data.images.remove(bpy.data.images[images[2]], do_unlink=True)  # Delete imagecopy
            elif images[1] and images[1] in bpy.data.images:
                # bpy.data.images[images[1]].user_clear()
                # bpy.data.batch_remove([bpy.data.images[images[1]]])
                bpy.data.images.remove(bpy.data.images[images[1]], do_unlink=True)  # Delete previous_image

            # If Avoid Circular Dependency method A was used, clear users of the saved image and recover them for the newly baked image (they share the ID but are not the same)
            if images[2]:
                circular_report[0] = True
                bpy.data.images[images[0]].user_clear()
                for material in bpy.data.materials:
                    if material.use_nodes:
                        tree = material.node_tree
                        for node in tree.nodes:
                            if node.bl_idname == 'ShaderNodeTexImage':
                                if node.image and node.image.name == images[0]:
                                    node.image = bpy.data.images[images[0]]

            # Always set proper name to the newly baked image (when all previous or temporary images have been removed)
            bpy.data.images[images[0]].name = images[3]

        # Restore settings and selection mode
        ub.restore_bake_settings()
        bpy.ops.object.select_all(action='DESELECT')
        for obj in selected:
            obj.select_set(True)
        if active:
            bpy.context.view_layer.objects.active = active
            bpy.ops.object.mode_set(mode=pre_selection_mode)


def finish_image(image, mode, size, denoise_report):
    """Post process a baked image: invert, downscale, denoise and composite"""
    if modes[mode].invert:
        utilities_image.process_image(image, utilities_image.invert)
    if tuple(image.size) != tuple(size):
        utilities_image.process_image(image, size=size)

    denoiser = tt_settings().bake_denoiser
    if denoiser != 'NONE' and mode not in utilities_image.NO_DENOISE_MODES:
        if denoiser == 'OPTIX' and not utilities_image.optix_available():
            denoise_report.append("OptiX is not available on this system, used OpenImageDenoise instead")
            denoiser = 'OPENIMAGEDENOISE'
        try:
            utilities_image.process_image(image, lambda p: utilities_image.denoise_pixels(p, denoiser))
        except RuntimeError as error:
            denoise_report.append(f"Denoising failed: {error}")

    if modes[mode].composite == 'curvature':
        curvature_size = tt_settings().bake_curvature_size
        flip_y = prefs().swizzle_y_coordinate == 'Y-'
        utilities_image.process_image(image, lambda p: utilities_image.curvature(p, curvature_size, flip_y))


def setup_image(color_report, mode, name, width, height, tiles, material_load=False):
    if prefs().bool_bake_back_color == 'CUSTOM':
        bake_back_color = tt_settings().bake_back_color
    else:
        bake_back_color = modes[mode].color
    if modes[mode].invert:
        # The result gets inverted after the bake, pre-invert the background to keep its color
        bake_back_color = (*(1.0 - c for c in bake_back_color[:3]), bake_back_color[3])

    def set_color_space(color_report, image):
        image.alpha_mode = 'NONE'
        try:
            image.colorspace_settings.name = tt_settings().bake_color_space
        except:
            try:
                if tt_settings().bake_color_space == 'Utility - Linear - sRGB':
                    tt_settings().bake_color_space = 'Non-Color'
                    color_report[0] = "ACES Color Space type is not available"
                elif tt_settings().bake_color_space == 'Utility - sRGB - Texture':
                    tt_settings().bake_color_space = 'sRGB'
                    color_report[0] = "ACES Color Space type is not available"
                elif tt_settings().bake_color_space == 'Non-Color':
                    tt_settings().bake_color_space = 'Utility - Linear - sRGB'
                    color_report[0] = "Standard RGB Color Space type is not available"
                elif tt_settings().bake_color_space == 'sRGB':
                    tt_settings().bake_color_space = 'Utility - sRGB - Texture'
                    color_report[0] = "Standard RGB Color Space type is not available"
                image.colorspace_settings.name = tt_settings().bake_color_space
            except:
                color_report[0] = "No one of the known Color Space types is available"
                return None

    def resize(image):
        if image.size[0] != width or image.size[
            1] != height or image.generated_width != width or image.generated_height != height:
            image.scale(width, height)

    def set_image_as_background(image):
        for area in bpy.context.screen.areas:
            if area.ui_type == 'UV':
                area.spaces[0].image = bpy.data.images[image.name]

    def apply_color(image):
        # Set background color to a small version of the image for performance
        image.pixels = [pv for p in range(4) for pv in bake_back_color]
        # Set final size of the image
        resize(image)

    def image_create():
        is_float_32 = prefs().bake_32bit_float == '32'

        if tiles and settings.bversion >= 3.2:
            # Create a full size new tiled image with alpha background
            image = bpy.data.images.new(name, width=width, height=height, alpha=True, float_buffer=is_float_32,
                                        tiled=True)
        else:
            # Create a small new image
            image = bpy.data.images.new(name, width=2, height=2, alpha=True, float_buffer=is_float_32, tiled=False)

        set_image_as_background(image)
        set_color_space(color_report, image)

        if tiles and settings.bversion >= 3.2:
            image.tiles.get(1001).generated_color = bake_back_color
            for tile in tiles:
                bpy.ops.image.tile_add(number=tile, width=width, height=height, float=is_float_32,
                                       color=bake_back_color)
            image.tiles.active_index = 0
        else:
            apply_color(image)

        # TODO revisit this if image save is implemented
        # image.file_format = 'TARGA'
        return image

    if name in bpy.data.images:
        previous_image = bpy.data.images[name]
        if previous_image.source == 'FILE':
            # Clear image if it was deleted or moved outside
            print("Existing image expected path", bpy.path.abspath(previous_image.filepath))
            if not os.path.isfile(bpy.path.abspath(previous_image.filepath)):
                print("Unlinking missing image", name)
                image = image_create()
                if material_load:
                    return image, None  # Not possible Circular Dependency
                return image, previous_image  # Avoid Circular Dependency: use method B
            else:
                set_image_as_background(previous_image)
                set_color_space(color_report, previous_image)
                if settings.bversion < 3.2 or not tiles:
                    previous_image.scale(2, 2)
                    apply_color(previous_image)
                if material_load:
                    return previous_image, None  # Not possible Circular Dependency
                return previous_image, previous_image  # Avoid Circular Dependency: use method A
        else:
            if material_load:
                set_image_as_background(previous_image)
                set_color_space(color_report, previous_image)
                if settings.bversion < 3.2 or not tiles:
                    previous_image.scale(2, 2)
                    apply_color(previous_image)
                return previous_image, None  # Not possible Circular Dependency
            image = image_create()
            return image, previous_image  # Avoid Circular Dependency: use method B
    else:
        image = image_create()
        return image, None  # Not possible Circular Dependency


def setup_image_bake_node(obj, bakeReadyMaterials, image_name, previous_image_name, imagecopy_name):
    image = bpy.data.images[image_name]
    imagecopy = bpy.data.images[imagecopy_name] if imagecopy_name else None
    previous_image = bpy.data.images[previous_image_name] if previous_image_name else None

    if len(obj.data.materials) <= 0:
        print("ERROR, need spare material to setup active image texture to bake!!!")

    else:
        def avoid_circular(tree, image):
            # Avoid Circular Dependency method A
            for node in tree.nodes:
                if node.bl_idname == 'ShaderNodeTexImage':
                    if node.image == image:
                        node.image = imagecopy

        def assign_node(tree):
            # Assign bake node
            if "TexTools_bake" in tree.nodes:
                node = tree.nodes["TexTools_bake"]
            else:
                node = tree.nodes.new("ShaderNodeTexImage")
                node.name = "TexTools_bake"
            node.select = True
            node.image = image
            tree.nodes.active = node

        for slot in obj.material_slots:
            if slot.material:
                if slot.material.name not in bakeReadyMaterials:
                    if image == previous_image:
                        if not slot.material.use_nodes:
                            # No need to Avoid Circular Dependency
                            slot.material.use_nodes = True
                            assign_node(slot.material.node_tree)
                        else:
                            # Use Avoid Circular Dependency method A to preserve external linking of the existing previous_image
                            avoid_circular(slot.material.node_tree, image)
                            assign_node(slot.material.node_tree)
                    else:
                        # Avoid Circular Dependency method B is used just by not baking directly on the existing previous_image
                        if not slot.material.use_nodes:
                            slot.material.use_nodes = True
                        assign_node(slot.material.node_tree)

                    bakeReadyMaterials.append(slot.material.name)


def relink_nodes(mode, material):
	"""Feed the input 'b' of the Principled BSDF with whatever drives its input 'n'"""
	tree, bsdf_node = ub.find_bsdf(material, editable=True)
	if not bsdf_node:
		return

	base = bsdf_node.inputs[modes[mode].relink['b']]
	source = bsdf_node.inputs[modes[mode].relink['n']]
	source_socket = source.links[0].from_socket if source.is_linked else None

	if not (source_socket and base.is_linked and base.links[0].from_socket == source_socket):
		if base.is_linked:
			tree.links.remove(base.links[0])

		value = source.default_value
		if hasattr(base.default_value, '__len__'):
			base.default_value = tuple(value) if hasattr(value, '__len__') else (value, value, value, 1)
		else:
			base.default_value = value[0] if hasattr(value, '__len__') else value

		if source_socket:
			tree.links.new(source_socket, base)

	# Other layers of the shader would contaminate the baked channel
	for name in ('Coat Weight', 'Sheen Weight'):
		layer = bsdf_node.inputs[name]
		if layer.is_linked:
			tree.links.remove(layer.links[0])
		layer.default_value = 0.0


def channel_ignore(channel, material):
	tree, bsdf_node = ub.find_bsdf(material, editable=True)
	if not bsdf_node:
		return

	socket = bsdf_node.inputs[channel]
	if socket.is_linked:
		tree.links.remove(socket.links[0])

	# So far, Channels whose effect on others is wanted to be ignored have to be set equal to 1.0
	socket.default_value = 1.0


def setup_material_loaded(mode, name):
    nodes = bpy.data.materials[name].node_tree.nodes
    if mode in ('normal_tangent_bevel', 'normal_object_bevel', 'bevel_mask') and 'Bevel' in nodes:
        nodes["Bevel"].inputs[0].default_value = tt_settings().bake_bevel_size
        nodes["Bevel"].samples = tt_settings().bake_bevel_samples
    elif mode == 'wireframe' and 'Value' in nodes:
        nodes["Value"].outputs[0].default_value = tt_settings().bake_wireframe_size
    elif mode == 'thickness':
        if 'ao' in nodes:
            nodes["ao"].samples = tt_settings().bake_samples
            nodes["ao"].only_local = tt_settings().bake_thickness_local
        if "Distance" in nodes:
            nodes["Distance"].outputs[0].default_value = tt_settings().bake_thickness_distance
        if "Contrast" in nodes:
            nodes["Contrast"].outputs[0].default_value = tt_settings().bake_thickness_contrast


def get_material(mode):
    if modes[mode].material == "":
        return None  # No material setup required

    # Find or load material
    name = modes[mode].material
    if mode == 'uv':
        return create_uv_material(name)
    path = os.path.join(os.path.dirname(__file__), "resources/materials.blend", "Material")
    if "bevel" in mode or "thickness" in mode:
        path = os.path.join(os.path.dirname(__file__), "resources/materials_2.80.blend", "Material")
    # print("Get material {}\n{}".format(mode, path))

    if bpy.data.materials.get(name) is None:
        # print("Material not yet loaded: "+mode)
        bpy.ops.wm.append(filename=name, directory=path, link=False, autoselect=False)

    return name


def create_uv_material(name):
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    node_uv = nodes.new('ShaderNodeUVMap')
    node_emission = nodes.new('ShaderNodeEmission')
    node_output = nodes.new('ShaderNodeOutputMaterial')
    material.node_tree.links.new(node_uv.outputs['UV'], node_emission.inputs['Color'])
    material.node_tree.links.new(node_emission.outputs['Emission'], node_output.inputs['Surface'])
    return name


def cycles_bake(mode, padding, sampling_scale, is_multi, obj_cage):
    # if modes[mode].engine == 'BLENDER_EEVEE':
    # 	# Snippet: https://gist.github.com/AndrewRayCode/760c4634a77551827de41ed67585064b
    # 	bpy.context.scene.render.bake_margin = padding

    # 	# AO Settings
    # 	bpy.context.scene.render.bake_type = modes[mode].type
    # 	bpy.context.scene.render.use_bake_normalize = True

    # 	if modes[mode].type == 'AO':
    # 		bpy.context.scene.world.light_settings.use_ambient_occlusion = True
    # 		bpy.context.scene.world.light_settings.gather_method = 'RAYTRACE'
    # 		bpy.context.scene.world.light_settings.samples = samples

    # 	bpy.context.scene.render.use_bake_selected_to_active = is_multi
    # 	bpy.context.scene.render.bake_distance = ray_distance
    # 	bpy.context.scene.render.use_bake_clear = False

    # 	bpy.ops.object.bake_image()

    bake_settings = bpy.context.scene.render.bake
    if modes[mode].engine == 'CYCLES' or modes[mode].engine == 'BLENDER_EEVEE':

        if modes[mode].normal_space == 'OBJECT':
            # See: https://twitter.com/Linko_3D/status/963066705584054272
            bake_settings.normal_r = 'POS_X'
            bake_settings.normal_g = 'POS_Z'
            bake_settings.normal_b = 'NEG_Y'

        elif modes[mode].normal_space == 'TANGENT':
            bake_settings.normal_r = 'POS_X'
            bake_settings.normal_b = 'POS_Z'
            # Adjust Y swizzle from Addon preferences
            bake_settings.normal_g = 'NEG_Y' if (prefs().swizzle_y_coordinate == 'Y-') else 'POS_Y'

        # Set samples
        bpy.context.scene.cycles.samples = tt_settings().bake_samples

        # Speed up samples for simple render modes
        if modes[mode].type in {'EMIT', 'DIFFUSE', 'ROUGHNESS', 'TRANSMISSION', 'ENVIRONMENT',
                                'UV'} and mode != 'thickness':
            bpy.context.scene.cycles.samples = 1

        # Pixel Padding
        bake_settings.margin = padding * sampling_scale

        # Disable Direct and Indirect for all 'DIFFUSE' bake types
        if modes[mode].type == 'DIFFUSE':
            bake_settings.use_pass_direct = False
            bake_settings.use_pass_indirect = False
            bake_settings.use_pass_color = True

        kwargs = {
            'type': modes[mode].type,
            'use_clear': False,
            'use_selected_to_active': is_multi,
            'cage_extrusion': tt_settings().bake_cage_extrusion,
            'max_ray_distance': tt_settings().bake_ray_distance,
            'normal_space': modes[mode].normal_space
        }
        if settings.bversion < 2.90:
            del kwargs['max_ray_distance']

        if obj_cage:
            kwargs['use_cage'] = True
            kwargs['cage_object'] = obj_cage.name

        bpy.ops.object.bake(**kwargs)
