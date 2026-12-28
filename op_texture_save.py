import bpy
import os


FILE_FORMATS = {'.png': 'PNG', '.tga': 'TARGA', '.jpg': 'JPEG', '.jpeg': 'JPEG', '.tif': 'TIFF', '.tiff': 'TIFF',
				'.exr': 'OPEN_EXR'}


class op(bpy.types.Operator):
	bl_idname = "uv.textools_texture_save"
	bl_label = "Save Texture"
	bl_description = "Save the texture to a file"

	name: bpy.props.StringProperty(name="Image name", default="")
	filepath: bpy.props.StringProperty(name="File Path", subtype='FILE_PATH', options={'SKIP_SAVE'})
	filter_folder: bpy.props.BoolProperty(default=True, options={'HIDDEN'})
	filter_image: bpy.props.BoolProperty(default=True, options={'HIDDEN'})

	def invoke(self, context, event):
		image = bpy.data.images.get(self.name)
		if not image:
			return {'CANCELLED'}
		extension = '.exr' if image.is_float else '.png'
		self.filepath = os.path.join(os.path.dirname(bpy.data.filepath), bpy.path.clean_name(image.name) + extension)
		context.window_manager.fileselect_add(self)
		return {'RUNNING_MODAL'}

	def execute(self, context):
		image = bpy.data.images.get(self.name)
		if not image:
			self.report({'ERROR'}, f"Image '{self.name}' not found")
			return {'CANCELLED'}

		path = bpy.path.abspath(self.filepath)
		extension = os.path.splitext(path)[1].lower()
		if extension not in FILE_FORMATS:
			extension = '.png'
			path += extension
		if image.source == 'TILED' and '<UDIM>' not in path:
			base = os.path.splitext(path)[0]
			path = base + '.<UDIM>' + extension

		image.filepath_raw = path
		image.file_format = FILE_FORMATS[extension]
		try:
			image.save()
		except RuntimeError as error:
			self.report({'ERROR'}, str(error))
			return {'CANCELLED'}
		self.report({'INFO'}, f"Saved {path}")
		return {'FINISHED'}
