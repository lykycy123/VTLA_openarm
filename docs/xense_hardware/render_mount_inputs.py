from pathlib import Path
import json
import xml.etree.ElementTree as ET

import cadquery as cq
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np
import trimesh
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib

output = Path('docs/xense_hardware')
sensor_path = output / 'WS传感器模型.stp'
sensor = cq.importers.importStep(str(sensor_path)).val()
precise_bounds = Bnd_Box()
BRepBndLib.AddOptimal_s(sensor.wrapped, precise_bounds, False, False)
sensor_bounds = cq.BoundBox(precise_bounds)
sensor_vertices, sensor_faces = sensor.tessellate(0.08)
sensor_mesh = trimesh.Trimesh([vertex.toTuple() for vertex in sensor_vertices], sensor_faces, process=False)
figure = plt.figure(figsize=(16, 11), facecolor='#f8fafc')
figure.suptitle('OpenArm V10 + WS | Verified input geometry (mm)\nReference only - mount architecture not yet selected', fontsize=18)

front = figure.add_subplot(221)
front.add_collection(PolyCollection(sensor_mesh.triangles[:, :, [0, 2]], facecolor='#a8bacb', edgecolor='none'))
front.set(xlim=(-12, 52), ylim=(-20, 21), xlabel='STEP X / mm', ylabel='STEP Z / mm', title='WS front projection | 2 x diameter 3.2, pitch 10.0')
for center in [5.001246507549, -4.998753492451]:
    front.add_patch(plt.Circle((-3.25, center), 1.6, color='white', zorder=5))
    front.plot([-5.7, -0.8], [center, center], color='#c84f35', lw=0.6, zorder=6)
    front.plot([-3.25, -3.25], [center-2.4, center+2.4], color='#c84f35', lw=0.6, zorder=6)
front.annotate('', xy=(-6.5, 17.0), xytext=(46.3, 17.0), arrowprops={'arrowstyle':'<->', 'color':'#344054'})
front.text(19.9, 18.0, '52.800 overall', ha='center')
front.annotate('', xy=(49, -13.5), xytext=(49, 13.5), arrowprops={'arrowstyle':'<->'})
front.text(50, 0, '27.000', rotation=90, va='center')
front.set_aspect('equal'); front.grid(alpha=0.2)

side = figure.add_subplot(222)
side.add_collection(PolyCollection(sensor_mesh.triangles[:, :, [0, 1]], facecolor='#a8bacb', edgecolor='none'))
side.set(xlim=(-12, 52), ylim=(-5, 32), xlabel='STEP X / mm', ylabel='STEP Y / mm', title='WS side projection | wedge body, flange holes along Y')
side.annotate('', xy=(49, 0), xytext=(49, 22.0147), arrowprops={'arrowstyle':'<->'})
side.text(50, 11, '22.015 overall', rotation=90, va='center')
side.annotate('Flange: X = -3.25\nHole axes: Z = +5.001 / -4.999', xy=(-3.25, 1), xytext=(-8, 27), fontsize=9, arrowprops={'arrowstyle':'->'})
side.set_aspect('equal'); side.grid(alpha=0.2)

iso = figure.add_subplot(223, projection='3d')
iso.add_collection3d(Poly3DCollection(sensor_mesh.triangles, facecolors='#9cb3c8', linewidths=0, shade=True, lightsource=matplotlib.colors.LightSource(azdeg=130, altdeg=50)))
iso.set(xlim=(-8,48), ylim=(-2,27), zlim=(-15,15), xlabel='STEP X', ylabel='STEP Y', zlabel='STEP Z', title='WS STEP geometry | no invented mounting features')
iso.set_box_aspect((56,29,30)); iso.view_init(25,-55)

finger_axis = figure.add_subplot(224, projection='3d')
finger_path = Path('openarm_ws/src/arm/openarm_description/meshes/ee/openarm_hand/visual/finger.dae')
root = ET.parse(finger_path).getroot()
namespace = {'c': root.tag.split('}')[0][1:]}
all_vertices = []
for number, geometry in enumerate(root.findall('.//c:geometry', namespace)):
    mesh = geometry.find('c:mesh', namespace)
    source = next(item for item in mesh.findall('c:source', namespace) if 'positions' in item.attrib['id'])
    vertices = np.fromstring(source.find('c:float_array', namespace).text, sep=' ').reshape(-1, 3)
    vertices += [0, -50, -673.001]
    all_vertices.append(vertices)
    for triangles in mesh.findall('c:triangles', namespace):
        inputs = triangles.findall('c:input', namespace)
        stride = max(int(item.attrib['offset']) for item in inputs) + 1
        vertex_offset = next(int(item.attrib['offset']) for item in inputs if item.attrib['semantic'] == 'VERTEX')
        faces = np.fromstring(triangles.find('c:p', namespace).text, sep=' ', dtype=int).reshape(-1, stride)[:, vertex_offset].reshape(-1,3)
        finger_axis.add_collection3d(Poly3DCollection(vertices[faces], facecolors=['#697d93', '#e0b76e'][number], linewidths=0, shade=True, lightsource=matplotlib.colors.LightSource(azdeg=130, altdeg=50)))
finger_axis.set(xlim=(-40,40), ylim=(-20,40), zlim=(-5,85), xlabel='finger X / mm', ylabel='finger Y / mm', zlabel='finger Z / mm', title='Original left finger | DAE + URDF visual offset\nNot a precise threaded interface drawing')
finger_axis.set_box_aspect((80,60,90)); finger_axis.view_init(22,-55)
figure.text(0.5, 0.012, 'Dimensions extracted from supplied STEP and repository URDF/DAE. Cable, material and thread specification remain unverified.', ha='center', fontsize=10, color='#9a3412')
figure.tight_layout(rect=(0,0.035,1,0.92))
figure.subplots_adjust(hspace=0.40)
figure.savefig(output / 'design_input_preview.png', dpi=170)
finger_vertices = np.vstack(all_vertices)
report = {
    'status': 'input_geometry_verified_mount_decision_pending',
    'length_unit': 'mm',
    'bounds_method': 'BRepBndLib.AddOptimal(useTriangulation=False,useShapeTolerance=False)',
    'sensor_step': str(sensor_path),
    'step_solid_count': len(sensor.Solids()),
    'step_solids_valid': [solid.isValid() for solid in sensor.Solids()],
    'sensor_bounds_min': [sensor_bounds.xmin,sensor_bounds.ymin,sensor_bounds.zmin],
    'sensor_bounds_max': [sensor_bounds.xmax,sensor_bounds.ymax,sensor_bounds.zmax],
    'sensor_extent': [sensor_bounds.xlen,sensor_bounds.ylen,sensor_bounds.zlen],
    'flange_hole_diameter': 3.2,
    'flange_hole_pitch': 10.0,
    'flange_hole_axis': [0,-1,0],
    'flange_hole_centers': [[-3.25,0,5.001246507549],[-3.25,0,-4.998753492451]],
    'hole_centers_note': 'Positions on axis at STEP Y=0; not hole-depth or thread specification.',
    'left_finger_dae_with_visual_offset_bounds': [finger_vertices.min(0).tolist(),finger_vertices.max(0).tolist()],
    'printable_parts_delivered': False,
}
(output / 'input_geometry_report.json').write_text(json.dumps(report, indent=2) + '\n')
assert all(report['step_solids_valid'])
assert (output / 'design_input_preview.png').stat().st_size > 10000
print(json.dumps(report, indent=2))
