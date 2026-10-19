from pathlib import Path
import hashlib
import json
import math
import xml.etree.ElementTree as ET

import cadquery as cq
import numpy as np
import trimesh
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib


ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUTPUT = HERE / 'mount_A1'
PARAMETERS = json.loads((HERE / 'mount_parameters.json').read_text())


def bounds(shape):
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape.wrapped, box, False, False)
    return np.asarray(box.Get()).reshape(2, 3)


def box_between(lower, upper):
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    return cq.Workplane('XY').box(*(upper - lower)).translate(tuple((upper + lower) / 2)).val()


def load_visual(path, offset):
    root = ET.parse(path).getroot()
    namespace = {'c': root.tag.split('}')[0][1:]}
    meshes = []
    for geometry in root.findall('.//c:geometry', namespace):
        mesh = geometry.find('c:mesh', namespace)
        source = next(item for item in mesh.findall('c:source', namespace) if 'positions' in item.attrib['id'])
        vertices = np.fromstring(source.find('c:float_array', namespace).text, sep=' ').reshape(-1, 3) + offset
        for triangles in mesh.findall('c:triangles', namespace):
            inputs = triangles.findall('c:input', namespace)
            stride = max(int(item.attrib['offset']) for item in inputs) + 1
            vertex_offset = next(int(item.attrib['offset']) for item in inputs if item.attrib['semantic'] == 'VERTEX')
            faces = np.fromstring(triangles.find('c:p', namespace).text, sep=' ', dtype=int).reshape(-1, stride)[:, vertex_offset].reshape(-1, 3)
            meshes.append(trimesh.Trimesh(vertices, faces, process=True))
    return trimesh.util.concatenate(meshes)


def sensor_transform(shape):
    origin = PARAMETERS['sensor_origin_left_finger']
    return shape.rotate((0, 0, 0), (1, 0, 1), 180).translate(tuple(origin))


def profile_cutter(finger):
    lower, upper = PARAMETERS['clamp_z_range']
    pitch = PARAMETERS['profile_station_pitch']
    stations = np.arange(lower - 1, upper + 1 + pitch / 2, pitch)
    clearance = PARAMETERS['profile_clearance']
    wires = []
    profiles = []
    for height in stations:
        lines = trimesh.intersections.mesh_plane(finger, [0, 0, 1], [0, 0, height])
        points = lines.reshape(-1, 3)
        minimum = points.min(axis=0)[:2] - clearance
        maximum = points.max(axis=0)[:2] + clearance
        corners = [(minimum[0], minimum[1], height), (maximum[0], minimum[1], height),
                   (maximum[0], maximum[1], height), (minimum[0], maximum[1], height)]
        wires.append(cq.Wire.makePolygon([cq.Vector(*point) for point in corners], close=True))
        profiles.append({'z': float(height), 'min_xy': minimum.tolist(), 'max_xy': maximum.tolist()})
    return cq.Solid.makeLoft(wires, ruled=True), profiles


def cylinder_y(center_x, center_z, start, end, radius):
    return cq.Solid.makeCylinder(radius, end - start, cq.Vector(center_x, start, center_z), cq.Vector(0, 1, 0))


def hex_y(center_x, center_z, start, end):
    radius = PARAMETERS['nut_hex_circumdiameter'] / 2
    points = [cq.Vector(center_x + radius * math.cos(angle), start, center_z + radius * math.sin(angle))
              for angle in np.arange(6) * math.pi / 3]
    wire = cq.Wire.makePolygon(points, close=True)
    return cq.Solid.extrudeLinear(wire, [], cq.Vector(0, end - start, 0))


def create_parts(finger):
    cutter, profiles = profile_cutter(finger)
    minimum_x, maximum_x = PARAMETERS['clamp_x_range']
    minimum_y, maximum_y = PARAMETERS['clamp_y_range']
    minimum_z, maximum_z = PARAMETERS['clamp_z_range']
    split = PARAMETERS['split_y']
    gap = PARAMETERS['split_gap'] / 2
    saddle = box_between([minimum_x, minimum_y, minimum_z], [maximum_x, split-gap, maximum_z])
    tongue = box_between([PARAMETERS['tongue_x_range'][0], PARAMETERS['tongue_y_range'][0], PARAMETERS['tongue_z_range'][0]],
                         [PARAMETERS['tongue_x_range'][1], PARAMETERS['tongue_y_range'][1], PARAMETERS['tongue_z_range'][1]])
    saddle = saddle.fuse(tongue).cut(cutter)
    cap = box_between([minimum_x, split+gap, minimum_z], [maximum_x, maximum_y, maximum_z]).cut(cutter)
    for center_x in PARAMETERS['clamp_bolt_x']:
        for center_z in PARAMETERS['clamp_bolt_z']:
            hole = cylinder_y(center_x, center_z, minimum_y-1, maximum_y+1, PARAMETERS['bolt_clearance_diameter']/2)
            saddle = saddle.cut(hole).cut(cylinder_y(center_x, center_z, minimum_y-0.1,
                                                    minimum_y+PARAMETERS['head_counterbore_depth'],
                                                    PARAMETERS['head_counterbore_diameter']/2))
            cap = cap.cut(hole).cut(hex_y(center_x, center_z, maximum_y-PARAMETERS['nut_trap_depth'], maximum_y+0.1))
    for center in PARAMETERS['sensor_hole_centers_step']:
        center_x = center[2]
        center_z = center[0] + PARAMETERS['sensor_origin_left_finger'][2]
        saddle = saddle.cut(cylinder_y(center_x, center_z, minimum_y-1, PARAMETERS['tongue_y_range'][1]+1,
                                        PARAMETERS['bolt_clearance_diameter']/2))
        saddle = saddle.cut(hex_y(center_x, center_z, PARAMETERS['tongue_y_range'][1]-PARAMETERS['nut_trap_depth'],
                                 PARAMETERS['tongue_y_range'][1]+0.1))
    return {'saddle': saddle.clean(), 'cap': cap.clean()}, profiles


def print_orientation(shape, side, kind):
    positive = (side == 'left' and kind == 'saddle') or (side == 'right' and kind == 'cap')
    oriented = shape.rotate((0, 0, 0), (1, 0, 0), 90 if positive else -90)
    return oriented.translate(tuple(-bounds(oriented)[0]))


def mesh_from_shape(shape):
    vertices, faces = shape.tessellate(PARAMETERS['stl_linear_tolerance'], PARAMETERS['stl_angular_tolerance'])
    return trimesh.Trimesh([vertex.toTuple() for vertex in vertices], faces, process=True)


def place_shape(shape, side, displacement):
    if side == 'right':
        shape = shape.mirror('XZ')
    sign = 1 if side == 'left' else -1
    return shape.translate((0, sign*(PARAMETERS['joint_base_y']+displacement), PARAMETERS['joint_base_z']))


def build():
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / 'print').mkdir(exist_ok=True)
    (OUTPUT / 'cad').mkdir(exist_ok=True)
    finger = load_visual(ROOT / PARAMETERS['finger_dae'], np.array([0, -50, -673.001]))
    hand = load_visual(ROOT / PARAMETERS['hand_dae'], np.array([0, 0, -658.5]))
    sensor = sensor_transform(cq.importers.importStep(str(HERE / PARAMETERS['sensor_step'])).val())
    parts, profiles = create_parts(finger)
    manifest = {'revision': PARAMETERS['revision'], 'units': 'mm', 'parts': {}, 'profiles': profiles,
                'input_sha256': {}, 'parameters': PARAMETERS, 'status': 'FIT_PROTOTYPE_NOT_LOAD_RATED'}
    for path in [HERE / PARAMETERS['sensor_step'], ROOT / PARAMETERS['finger_dae'], HERE / 'mount_parameters.json']:
        manifest['input_sha256'][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    for side in ['left', 'right']:
        for kind, left_shape in parts.items():
            name = f'{side}_{kind}'
            shape = left_shape if side == 'left' else left_shape.mirror('XZ')
            printable = print_orientation(shape, side, kind)
            cq.exporters.export(printable, str(OUTPUT / 'print' / f'{name}.stl'), tolerance=PARAMETERS['stl_linear_tolerance'],
                                angularTolerance=PARAMETERS['stl_angular_tolerance'])
            cq.exporters.export(printable, str(OUTPUT / 'cad' / f'{name}_print.step'))
            cq.exporters.export(shape, str(OUTPUT / 'cad' / f'{name}_finger_local.step'))
            manifest['parts'][name] = {'quantity': 1, 'print_bounds': bounds(printable).tolist(), 'volume_mm3': printable.Volume()}
    coupon_slice = box_between([PARAMETERS['clamp_x_range'][0]-1, PARAMETERS['clamp_y_range'][0]-1, 42],
                               [PARAMETERS['clamp_x_range'][1]+1, PARAMETERS['clamp_y_range'][1]+1, 46])
    for kind, shape in parts.items():
        coupon = print_orientation(shape.intersect(coupon_slice), 'left', kind)
        cq.exporters.export(coupon, str(OUTPUT / 'print' / f'fit_coupon_{kind}.stl'), tolerance=0.035, angularTolerance=0.08)
        cq.exporters.export(coupon, str(OUTPUT / 'cad' / f'fit_coupon_{kind}_print.step'))
        manifest['parts'][f'fit_coupon_{kind}'] = {'quantity': 1, 'print_bounds': bounds(coupon).tolist(), 'volume_mm3': coupon.Volume()}
    preview_q = PARAMETERS['preview_joint_q']
    assembly = cq.Assembly(name='OpenArm_WS_A1_mounts_and_sensors')
    scene = trimesh.Scene()
    hand.visual.face_colors = [130, 138, 149, 255]
    scene.add_geometry(hand, node_name='reference_hand')
    for side in ['left', 'right']:
        transform = np.eye(4)
        transform[1, 1] = 1 if side == 'left' else -1
        transform[1, 3] = (1 if side == 'left' else -1)*(PARAMETERS['joint_base_y']+preview_q)
        transform[2, 3] = PARAMETERS['joint_base_z']
        reference = finger.copy()
        reference.apply_transform(transform)
        reference.visual.face_colors = [185, 167, 132, 255]
        scene.add_geometry(reference, node_name=f'reference_{side}_finger')
        for kind, shape in {**parts, 'sensor': sensor}.items():
            placed = place_shape(shape, side, preview_q)
            color = {'saddle': [53, 160, 198, 255], 'cap': [44, 93, 121, 255], 'sensor': [230, 160, 69, 255]}[kind]
            assembly.add(placed, name=f'{side}_{kind}', color=cq.Color(*(channel/255 for channel in color)))
            mesh = mesh_from_shape(placed)
            mesh.visual.face_colors = color
            scene.add_geometry(mesh, node_name=f'{side}_{kind}')
    assembly.export(str(OUTPUT / 'assembly_mounts_and_sensors.step'))
    scene.export(str(OUTPUT / 'assembly_preview.glb'))
    cq.exporters.export(sensor, str(OUTPUT / 'cad' / 'sensor_left_finger_local.step'))
    (OUTPUT / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'result': 'EXPORTED', 'output': str(OUTPUT), 'parts': list(manifest['parts'])}))


if __name__ == '__main__':
    raise SystemExit('已作废：这是错误的保留原夹指抱箍方案。当前需求见 slider_adapter_plan.md；禁止用于当前安装。')
