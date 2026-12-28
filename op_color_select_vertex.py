import bpy
import bmesh
from mathutils import Color

from . import utilities_color
from .settings import prefs


class op(bpy.types.Operator):
	bl_idname = "uv.textools_color_select_vertex"
	bl_label = "Select by Vertex Color"
	bl_description = "Select faces by this vertex color"
	bl_options = {'UNDO'}
	
	index : bpy.props.IntProperty(description="Color Index", default=0)

	@classmethod
	def poll(cls, context):
		if bpy.context.area.ui_type != 'UV':
			return False
		if not bpy.context.active_object:
			return False
		if bpy.context.active_object not in bpy.context.selected_objects:
			return False
		if len(bpy.context.selected_objects) != 1:
			return False
		if bpy.context.active_object.type != 'MESH':
			return False
		return True
	

	def execute(self, context):
		select_color(self, context, self.index)
		return {'FINISHED'}



def select_color(self, context, index):
	obj = bpy.context.active_object

	if obj.mode != 'OBJECT':
		bpy.ops.object.mode_set(mode='OBJECT')

	mesh = obj.data
	attribute = mesh.color_attributes.active_color
	if not attribute:
		self.report({'ERROR_INVALID_INPUT'}, "Object has no vertex colors")
		return

	color = utilities_color.get_color(index).copy()
	# Colors are stored gamma corrected, either as linear (Color Assign) or as display values (Convert)
	gamma = 2.2
	target_display = [pow(c, 1 / gamma) for c in color[:3]]
	use_gamma = prefs().bool_color_id_vertex_color_gamma
	target_linear = target_display if use_gamma else list(color[:3])

	# Due the averaging color calculation we need to have a threshold.
	# Depending on the colors this might need to be adjusted by the user
	threshold = bpy.context.scene.texToolsSettings.vertex_color_threshold

	def matches(indices, key, target):
		values = [getattr(attribute.data[i], key) for i in indices]
		return all(abs(sum(v[c] for v in values) / len(values) - target[c]) < threshold for c in range(3))

	selected = []
	for p in mesh.polygons:
		indices = p.loop_indices if attribute.domain == 'CORNER' else p.vertices
		selected.append(matches(indices, 'color', target_linear) or matches(indices, 'color_srgb', target_display))

	bpy.ops.object.mode_set(mode='EDIT')
	bpy.ops.mesh.select_mode(use_extend=False, use_expand=False, type='FACE')
	bpy.ops.mesh.select_all(action='DESELECT')
	bm = bmesh.from_edit_mesh(mesh)
	for face, state in zip(bm.faces, selected):
		if state:
			face.select_set(True)
	bm.select_flush_mode()
	bmesh.update_edit_mesh(mesh)
