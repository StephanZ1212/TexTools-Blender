import bpy
import bmesh

from . import utilities_ui
from . import utilities_uv
from .services.rectify_service import align_uv_rectify
from . import settings



class op(bpy.types.Operator):
	bl_idname = "uv.textools_unwrap_edge_peel"
	bl_label = "Edge Peel"
	bl_description = "Unwrap as a pipe along the edges selected in 3D Space"
	bl_options = {'REGISTER', 'UNDO'}

	@classmethod
	def poll(cls, context):
		if not bpy.context.active_object:
			return False
		if bpy.context.active_object.type != 'MESH':
			return False
		if bpy.context.active_object.mode != 'EDIT':
			return False
		if tuple(bpy.context.scene.tool_settings.mesh_select_mode)[1] == False:
			return False
		return True


	def execute(self, context):
		selection_mode = bpy.context.scene.tool_settings.uv_select_mode
		is_sync = bpy.context.scene.tool_settings.use_uv_select_sync
		context_override = utilities_ui.GetContextViewUV()
		if not context_override:
			self.report({'ERROR_INVALID_INPUT'}, "This tool requires an available UV/Image view")
			return {'CANCELLED'}

		padding = utilities_ui.get_padding()
		utilities_uv.multi_object_loop(unwrap_edges_pipe, self, context, padding)

		bpy.ops.uv.average_islands_scale()
		bpy.ops.uv.pack_islands(rotate=False, margin=padding)

		# Move to active UDIM Tile TODO pack if not {'CANCELLED'} in the active UDIM Tile when implemented in Blender master (watch out for versioning)
		udim_tile, column, row = utilities_uv.get_UDIM_tile_coords(bpy.context.active_object)
		if udim_tile != 1001:
			if settings.bversion >= 3.2:
				with bpy.context.temp_override(**context_override):
					bpy.ops.transform.translate(value=(column, row, 0), mirror=False, use_proportional_edit=False)
			else:
				bpy.ops.transform.translate(context_override, value=(column, row, 0), mirror=False, use_proportional_edit=False)

		# Workaround for selection not flushing properly from loops to EDGE Selection Mode, apparently since UV edge selection support was added to the UV space
		if settings.bversion >= 3.2:
			with bpy.context.temp_override(**context_override):
				bpy.ops.uv.select_mode(type='VERTEX')
		bpy.context.scene.tool_settings.uv_select_mode = selection_mode
		if is_sync:
			bpy.context.scene.tool_settings.use_uv_select_sync = True

		return {'FINISHED'}



def unwrap_edges_pipe(self, context, padding):
	me = bpy.context.active_object.data
	bm = bmesh.from_edit_mesh(me)
	uv_layers = bm.loops.layers.uv.verify()

	# Verify that no faces are selected
	for face in bm.faces:
		if face.select:
			bpy.ops.mesh.select_all(action='DESELECT')
			self.report({'INFO'}, "No faces should be selected, only edge rings")
			return

	# Extend loop selection
	bpy.ops.mesh.select_edge_loop_multi()
	selected_edges = {edge for edge in bm.edges if edge.select}

	if len(selected_edges) == 0:
		bpy.ops.mesh.select_all(action='DESELECT')
		#self.report({'ERROR_INVALID_INPUT'}, "No edges selected in the view" )
		return

	bpy.ops.mesh.select_linked(delimit=set())
	bpy.ops.mesh.mark_seam(clear=True)
	selected_faces = {face for face in bm.faces if face.select}

	if not selected_faces:
		bpy.ops.mesh.select_all(action='DESELECT')
		self.report({'INFO'}, "It's not possible to perform the unwrap on loose edges" )
		return

	for edge in selected_edges:
		edge.seam = True

	# "Follow active quad" kind of unwrap
	bpy.context.scene.tool_settings.use_uv_select_sync = False

	bpy.ops.mesh.select_all(action='DESELECT')
	bpy.ops.uv.select_all(action='DESELECT')
	for face in selected_faces:
		face.select_set(True)
		utilities_uv.set_face_selection(face, True)

	bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=padding)
	bmesh.update_edit_mesh(me)

	# Rectify the quads of every unwrapped island
	islands = [[f.index for f in island] for island in utilities_uv.getAllIslands(bm, uv_layers, faces=selected_faces)]
	uv_name = me.uv_layers.active.name
	face_indices = [f.index for f in selected_faces]

	for island in islands:
		bm = bmesh.from_edit_mesh(me)
		bm.faces.ensure_lookup_table()
		quads = [bm.faces[i] for i in island if len(bm.faces[i].verts) == 4]
		if not quads:
			continue
		bpy.ops.mesh.select_all(action='DESELECT')
		for face in quads:
			face.select_set(True)
		bm.faces.active = quads[0]
		align_uv_rectify(bpy.context.active_object, bm, uv_name, keep_bounds=True)

	bm = bmesh.from_edit_mesh(me)
	bm.faces.ensure_lookup_table()
	uv_layers = bm.loops.layers.uv.verify()
	selected_faces = [bm.faces[i] for i in face_indices]

	# Restore selection
	for face in selected_faces:
		face.select_set(True)
		utilities_uv.set_face_selection(face, True)
	bmesh.update_edit_mesh(me)
