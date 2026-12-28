import contextlib
import math
import bmesh
import bpy
import mathutils
from mathutils import Vector

from . import settings
from . import utilities_ui

precision = 5
multi_object_loop_stop = False


def _sync():
    return bpy.context.scene.tool_settings.use_uv_select_sync


def _sync_from_mesh(bm):
    """True when, in Sync Selection mode, the mesh selection is the only valid source"""
    return _sync() and (bm is None or not bm.uv_select_sync_valid)


def get_loop_selection(loop, uv_layers, bm=None):
    if _sync_from_mesh(bm):
        return loop.vert.select and not loop.face.hide
    return loop.uv_select_vert


def set_loop_selection(loop, uv_layers, value, bm=None):
    loop.uv_select_vert = value
    if value:
        loop.face.uv_select = all(l.uv_select_vert for l in loop.face.loops)
    else:
        loop.uv_select_edge = False
        loop.link_loop_prev.uv_select_edge = False
        loop.face.uv_select = False


def get_loop_edge_selection(loop, uv_layers, bm=None):
    if _sync_from_mesh(bm):
        return loop.edge.select and not loop.face.hide
    return loop.uv_select_edge


def set_loop_edge_selection(loop, uv_layers, value):
    loop.uv_select_edge = value
    if value:
        loop.uv_select_vert = True
        loop.link_loop_next.uv_select_vert = True


def set_face_selection(face, value):
    """Set the UV selection of a whole face"""
    for loop in face.loops:
        loop.uv_select_vert = value
        loop.uv_select_edge = value
    face.uv_select = value


def is_face_selected(face, bm=None):
    """Is the face fully selected, as seen by the UV Editor"""
    if face.hide or not face.select:
        return False
    if _sync():
        if bm is None or not bm.uv_select_sync_valid:
            return True
    return all(loop.uv_select_vert for loop in face.loops)


def is_face_touched(face, bm=None):
    """Has the face at least one selected UV"""
    if face.hide:
        return False
    if _sync():
        if bm is None or not bm.uv_select_sync_valid:
            return face.select
        return any(loop.uv_select_vert for loop in face.loops)
    return face.select and any(loop.uv_select_vert for loop in face.loops)


def is_face_visible(face):
    """Is the face shown in the UV Editor"""
    return not face.hide and (_sync() or face.select)


def _edit_meshes():
    return [ob.data for ob in bpy.context.objects_in_mode_unique_data if ob.type == 'MESH']


@contextlib.contextmanager
def uv_unsynced():
    """Run a UV tool with Sync Selection temporarily disabled.
    All mesh faces get selected (so all UVs are visible), the UV selection mirrors the previous one.
    The mesh selection and the Sync option are restored afterwards."""
    tool_settings = bpy.context.scene.tool_settings
    if not tool_settings.use_uv_select_sync or bpy.context.mode != 'EDIT_MESH':
        yield
        return

    stored = {}
    for me in _edit_meshes():
        bm = bmesh.from_edit_mesh(me)
        if not bm.uv_select_sync_valid:
            bm.uv_select_sync_from_mesh()
        uv_flags = [[(l.uv_select_vert, l.uv_select_edge) for l in f.loops] for f in bm.faces]
        stored[me.name] = (
            [v.select for v in bm.verts],
            [e.select for e in bm.edges],
            [f.select for f in bm.faces],
        )
        for f in bm.faces:
            if not f.hide:
                f.select_set(True)
        for f, flags in zip(bm.faces, uv_flags):
            for l, (vert, edge) in zip(f.loops, flags):
                l.uv_select_vert = vert
                l.uv_select_edge = edge
            f.uv_select = all(vert for vert, _ in flags)
        bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

    tool_settings.use_uv_select_sync = False
    try:
        yield
    finally:
        tool_settings.use_uv_select_sync = True
        if bpy.context.mode == 'EDIT_MESH':
            for me in _edit_meshes():
                if me.name not in stored:
                    continue
                bm = bmesh.from_edit_mesh(me)
                _restore_mesh_selection(bm, *stored[me.name])
                bm.uv_select_sync_valid = False
                bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)


def _restore_mesh_selection(bm, verts, edges, faces):
    for seq, flags in ((bm.faces, faces), (bm.edges, edges), (bm.verts, verts)):
        if len(seq) == len(flags):
            for elem, flag in zip(seq, flags):
                elem.select = flag


def multi_object_loop(func, *args, need_results=False, **kwargs):
    selected_obs = [ob for ob in bpy.context.selected_objects if ob.type == 'MESH']
    preactiv_name = None
    if bpy.context.view_layer.objects.active:
        preactiv_name = bpy.context.view_layer.objects.active.name
    if not selected_obs:
        if bpy.data.objects[preactiv_name] not in selected_obs:
            selected_obs.append(bpy.data.objects[preactiv_name])

    if len(selected_obs) == 1:
        bpy.context.view_layer.objects.active = selected_obs[0]
        if not need_results:
            func(*args, **kwargs)
            if bpy.data.objects[preactiv_name]:
                bpy.context.view_layer.objects.active = bpy.data.objects[preactiv_name]
        else:
            result = func(*args, **kwargs)
            results = [result]
            if bpy.data.objects[preactiv_name]:
                bpy.context.view_layer.objects.active = bpy.data.objects[preactiv_name]
            return results

    else:
        global multi_object_loop_stop
        multi_object_loop_stop = False
        premode = bpy.context.active_object.mode

        bpy.ops.object.mode_set(mode='EDIT', toggle=False)
        unique_selected_obs = [ob for ob in bpy.context.objects_in_mode_unique_data if
                               ob.type == 'MESH' and ob.select_get()]
        bpy.ops.object.mode_set(mode='OBJECT', toggle=False)
        bpy.ops.object.select_all(action='DESELECT')

        if need_results:
            results = []

        for ob in unique_selected_obs:
            if multi_object_loop_stop:
                break
            bpy.context.view_layer.objects.active = ob
            bpy.ops.object.mode_set(mode='EDIT', toggle=False)
            if "ob_num" in kwargs:
                print("Operating on object " + str(kwargs["ob_num"]))
            if need_results:
                result = func(*args, **kwargs)
                results.append(result)
            else:
                func(*args, **kwargs)
            if "ob_num" in kwargs:
                kwargs["ob_num"] += 1
            bpy.ops.object.mode_set(mode='OBJECT', toggle=False)
            bpy.ops.object.select_all(action='DESELECT')

        for ob in selected_obs:
            ob.select_set(True)

        bpy.context.view_layer.objects.active = bpy.data.objects[preactiv_name]
        bpy.ops.object.mode_set(mode=premode)

        if need_results:
            return results


def selection_store(bm=None, uv_layers=None, return_selected_UV_faces=False, return_selected_faces_edges=False,
                    return_selected_faces_loops=False):
    if bm is None:
        bm = bmesh.from_edit_mesh(bpy.context.active_object.data)
        uv_layers = bm.loops.layers.uv.verify()

    tool_settings = bpy.context.scene.tool_settings
    settings.use_uv_sync = tool_settings.use_uv_select_sync
    settings.selection_uv_mode = tool_settings.uv_select_mode
    settings.selection_mode = tuple(tool_settings.mesh_select_mode)

    contextViewUV = utilities_ui.GetContextViewUV()
    if contextViewUV:
        settings.selection_uv_pivot = contextViewUV['area'].spaces[0].pivot_point
        settings.selection_uv_pivot_pos = contextViewUV['area'].spaces[0].cursor_location.copy()

    settings.selection_vert_indexies = [v.select for v in bm.verts]
    settings.selection_edge_indexies = [e.select for e in bm.edges]
    settings.selection_face_indexies = [f.select for f in bm.faces]
    settings.selection_uv_loops = [[(l.uv_select_vert, l.uv_select_edge) for l in f.loops] for f in bm.faces]
    settings.selection_uv_faces = [f.uv_select for f in bm.faces]
    settings.selection_uv_valid = bm.uv_select_sync_valid
    settings.seam_edges = {e.index for e in bm.edges if e.seam}

    if return_selected_UV_faces:
        return {f for f in bm.faces if is_face_selected(f, bm)}
    if return_selected_faces_edges or return_selected_faces_loops:
        result = {}
        for f in bm.faces:
            loops = [l for l in f.loops if is_face_visible(f) and get_loop_selection(l, uv_layers, bm=bm)]
            if loops:
                result[f] = loops
        return result


def selection_restore(bm=None, uv_layers=None, restore_seams=False):
    mode = bpy.context.object.mode
    if mode != 'EDIT':
        bpy.ops.object.mode_set(mode='EDIT')
    me = bpy.context.active_object.data
    bm = bmesh.from_edit_mesh(me)

    tool_settings = bpy.context.scene.tool_settings
    tool_settings.use_uv_select_sync = settings.use_uv_sync
    tool_settings.uv_select_mode = settings.selection_uv_mode
    tool_settings.mesh_select_mode = settings.selection_mode

    contextViewUV = utilities_ui.GetContextViewUV()
    if contextViewUV:
        space = contextViewUV['area'].spaces[0]
        space.pivot_point = settings.selection_uv_pivot
        space.cursor_location = settings.selection_uv_pivot_pos

    if restore_seams:
        for e in bm.edges:
            e.seam = e.index in settings.seam_edges

    _restore_mesh_selection(bm, settings.selection_vert_indexies, settings.selection_edge_indexies,
                            settings.selection_face_indexies)
    if len(bm.faces) == len(settings.selection_uv_loops):
        for f, flags, face_flag in zip(bm.faces, settings.selection_uv_loops, settings.selection_uv_faces):
            for l, (vert, edge) in zip(f.loops, flags):
                l.uv_select_vert = vert
                l.uv_select_edge = edge
            f.uv_select = face_flag
        bm.uv_select_sync_valid = settings.selection_uv_valid

    bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
    bpy.ops.object.mode_set(mode=mode)


def selected_unique_objects_in_mode_with_uv():
    return [obj for obj in bpy.context.objects_in_mode_unique_data if obj.type == 'MESH' and obj.data.uv_layers]


def get_UDIM_tile_coords(obj):
    udim_tile = 1001
    column = row = 0

    if bpy.context.scene.texToolsSettings.UDIMs_source == 'OBJECT':
        if obj and obj.type == 'MESH' and obj.data.uv_layers:
            for i in range(len(obj.material_slots)):
                slot = obj.material_slots[i]
                if slot.material:
                    if slot.material.use_nodes:
                        nodes = slot.material.node_tree.nodes
                        if nodes:
                            for node in nodes:
                                if (node.type == 'TEX_IMAGE') and node.image and (node.image.source == 'TILED'):
                                    udim_tile = node.image.tiles.active.number
                                    break
                else:
                    continue
                break
    else:
        image = bpy.context.space_data.image
        if image:
            udim_tile = image.tiles.active.number

    if udim_tile != 1001:
        column = int(str(udim_tile - 1)[-1])
        if udim_tile > 1010:
            row = int(str(udim_tile - 1001)[0:-1])

    return udim_tile, column, row


def get_UDIM_tiles(objs):
    tiles = set()
    for obj in objs:
        for i in range(len(obj.material_slots)):
            slot = obj.material_slots[i]
            if slot.material:
                if slot.material.use_nodes:
                    nodes = slot.material.node_tree.nodes
                    if nodes:
                        for node in nodes:
                            if node.type == 'TEX_IMAGE' and node.image and node.image.source == 'TILED':
                                tiles.update({tile.number for tile in node.image.tiles})
    return tiles


def translate_island(island, uv_layer, delta):
    for face in island:
        for loop in face.loops:
            loop[uv_layer].uv += delta


def rotate_island(island, uv_layer=None, angle=0, pivot=None):
    """Rotate a list of faces by angle (in radians) around a center"""
    if abs(angle) < 1e-05:
        return False

    rot_matrix = mathutils.Matrix.Rotation(-angle, 2)
    if uv_layer is None:
        me = bpy.context.active_object.data
        bm = bmesh.from_edit_mesh(me)
        uv_layer = bm.loops.layers.uv.verify()
    if pivot:
        for face in island:
            for loop in face.loops:
                uv = loop[uv_layer]
                uv.uv = rot_matrix @ (uv.uv - pivot) + pivot
        return True

    for face in island:
        for loop in face.loops:
            uv = loop[uv_layer]
            uv.uv = uv.uv @ rot_matrix
    return True


def scale_island(island, uv_layer, scale, pivot):
    """Scale a list of faces by 'scale_x, scale_y'. """
    for face in island:
        for loop in face.loops:
            loop[uv_layer].uv = (loop[uv_layer].uv - pivot) * scale + pivot


def set_selected_faces(faces, bm, uv_layers):
    for face in faces:
        set_face_selection(face, True)


def get_selected_uvs(bm, uv_layers):
    """Returns selected mesh vertices of selected UV's"""
    uvs = set()
    for face in bm.faces:
        if face.select:
            for loop in face.loops:
                if get_loop_selection(loop, uv_layers, bm=bm):
                    uvs.add(loop[uv_layers])
    return uvs


def get_selected_uv_verts(bm, uv_layers, selected=None):
    """Returns selected mesh vertices of selected UV's"""
    verts = set()
    if selected is None:
        for face in bm.faces:
            if face.select:
                for loop in face.loops:
                    if get_loop_selection(loop, uv_layers, bm=bm):
                        verts.add(loop.vert)
    else:
        for loop in selected:
            verts.add(loop.vert)
    return verts


def get_selected_uv_edges(bm, uv_layers, selected=None):
    """Returns selected mesh edges of selected UV's"""
    verts = get_selected_uv_verts(bm, uv_layers, selected)
    edges = set()
    for edge in bm.edges:
        if edge.verts[0] in verts and edge.verts[1] in verts:
            edges.add(edge)
    return edges


def get_selected_uv_faces(bm, uv_layers, rtype: 'list | set | iter' = list):
    """Returns selected mesh faces of selected UV's"""
    faces = (f for f in bm.faces if is_face_selected(f, bm))
    if rtype is list:
        return list(faces)
    if rtype is set:
        return set(faces)
    if rtype is iter:
        return faces

    raise NotImplementedError(
        f'{rtype} is an invalid keyword argument for get_selected_uv_faces(), expect: list, set, iter')


def get_vert_to_uv(bm, uv_layers):
    vert_to_uv = {}
    for face in bm.faces:
        for loop in face.loops:
            vert = loop.vert
            uv = loop[uv_layers]
            if vert not in vert_to_uv:
                vert_to_uv[vert] = [uv]
            else:
                vert_to_uv[vert].append(uv)
    return vert_to_uv


def get_uv_to_vert(bm, uv_layers):
    uv_to_vert = {}
    for face in bm.faces:
        for loop in face.loops:
            vert = loop.vert
            uv = loop[uv_layers]
            if uv not in uv_to_vert:
                uv_to_vert[uv] = vert
    return uv_to_vert


def get_center(group, bm, uv_layers, are_loops=False):
    n = 0
    total = Vector((0.0, 0.0))

    if not are_loops:
        for face in group:
            for loop in face.loops:
                total += loop[uv_layers].uv
                n += 1
    else:
        for loop in group:
            total += loop[uv_layers].uv
            n += 1

    return total / n


def split_islands(faces, uv_layers):
    """Group the given faces into UV islands (connected in UV space), deterministic order"""
    ordered = sorted(faces, key=lambda f: f.index)
    pending = set(ordered)
    islands = []
    for seed in ordered:
        if seed not in pending:
            continue
        pending.remove(seed)
        island = {seed}
        stack = [seed]
        while stack:
            face = stack.pop()
            for l in face.loops:
                uv_a = l[uv_layers].uv
                uv_b = l.link_loop_next[uv_layers].uv
                for other in l.edge.link_loops:
                    if other.face not in pending:
                        continue
                    if other.vert == l.vert:
                        same = other[uv_layers].uv == uv_a and other.link_loop_next[uv_layers].uv == uv_b
                    else:
                        same = other[uv_layers].uv == uv_b and other.link_loop_next[uv_layers].uv == uv_a
                    if same:
                        pending.remove(other.face)
                        island.add(other.face)
                        stack.append(other.face)
        islands.append(island)
    return islands


def get_selected_islands(bm, uv_layers, selected=True, extend_selection_to_islands=False):
    bm.faces.index_update()
    if selected:
        return split_islands([f for f in bm.faces if is_face_selected(f, bm)], uv_layers)

    islands = split_islands([f for f in bm.faces if is_face_visible(f)], uv_layers)
    if extend_selection_to_islands:
        islands = [island for island in islands if any(is_face_touched(f, bm) for f in island)]
    return islands


def getAllIslands(bm, uv_layers, faces=None):
    bm.faces.index_update()
    if faces is None:
        faces = [f for f in bm.faces if f.select]
    return split_islands(faces, uv_layers)


def getSelectionIslands(bm, uv_layers, extend_selection_to_islands=False, selected_faces=None, need_faces_selected=True,
                        restore_selected=True):
    bm.faces.index_update()
    if selected_faces is None:
        if need_faces_selected:
            selected_faces = get_selected_uv_faces(bm, uv_layers, rtype=set)
        else:
            selected_faces = {f for f in bm.faces if is_face_touched(f, bm)}
    if not selected_faces:
        return []

    if extend_selection_to_islands:
        visible = [f for f in bm.faces if is_face_visible(f) or f in selected_faces]
        return [island for island in split_islands(visible, uv_layers) if not island.isdisjoint(selected_faces)]

    return split_islands(selected_faces, uv_layers)


def getSelectedUnselectedIslands(bm, uv_layers, selected_faces=None, target_faces=None, restore_selected=False):
    if selected_faces is None:
        return [], []

    bm.faces.index_update()
    islands = split_islands([f for f in bm.faces if is_face_visible(f)], uv_layers)
    selected_islands = [i for i in islands if not i.isdisjoint(selected_faces)]
    if target_faces is None:
        return selected_islands, []

    target_islands = [i for i in islands if i not in selected_islands and not i.isdisjoint(target_faces)]
    return selected_islands, target_islands


def find_min_rotate_angle(angle):
    angle = math.degrees(angle)
    x = math.fmod(angle, 90)
    if angle > 45:
        y = 90 - x
        angle = -y if y < x else x
    elif angle < -45:
        y = -90 - x
        angle = -y if y > x else x

    return math.radians(angle)


def calc_min_align_angle(selected_faces, uv_layers):
    points = [l[uv_layers].uv for f in selected_faces for l in f.loops]
    align_angle_pre = mathutils.geometry.box_fit_2d(points)
    return find_min_rotate_angle(align_angle_pre)


def calc_min_align_angle_pt(points):
    align_angle_pre = mathutils.geometry.box_fit_2d(points)
    return find_min_rotate_angle(align_angle_pre)
