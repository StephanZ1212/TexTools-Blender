import bpy
import bmesh

from . import utilities_color
from . import utilities_bake


gamma = 2.2



class op(bpy.types.Operator):
	bl_idname = "uv.textools_color_convert_to_vertex_colors"
	bl_label = "Pack Texture"
	bl_description = "Pack ID Colors into single texture and UVs"
	bl_options = {'REGISTER', 'UNDO'}
	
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
		convert_vertex_colors(self, context)
		return {'FINISHED'}



def convert_vertex_colors(self, context):
	obj = bpy.context.active_object

	if obj.mode != 'OBJECT':
		bpy.ops.object.mode_set(mode='OBJECT')

	colors = {}
	for i, slot in enumerate(obj.material_slots):
		if slot.material:
			# Fix Gamma
			colors[i] = [pow(c, 1/gamma) for c in utilities_color.get_color(i)[:3]]

	utilities_bake.set_face_colors(obj, [colors.get(p.material_index, (0, 0, 0)) for p in obj.data.polygons])

	bpy.ops.object.mode_set(mode='VERTEX_PAINT')
	obj.data.use_paint_mask = False

	# Switch Properties Tab
	for area in bpy.context.screen.areas:
		if area.type == 'PROPERTIES':
			for space in area.spaces:
				if space.type == 'PROPERTIES':
					space.context = 'DATA'

	# Switch textured shading
	for area in bpy.context.screen.areas:
		if area.type == 'VIEW_3D':
			for space in area.spaces:
				if space.type == 'VIEW_3D':
					space.shading.type = 'SOLID'
					space.shading.color_type = 'VERTEX'

	# Clear materials?
	#bpy.ops.uv.textools_color_clear()

	bpy.ops.ui.textools_popup('INVOKE_DEFAULT', message="Vertex colors assigned")
