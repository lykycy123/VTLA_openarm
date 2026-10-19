from pathlib import Path
import hashlib
import json
import math

import cadquery as cq
import numpy as np
import trimesh
from PIL import Image
import vtk
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.gp import gp_Pnt
from OCP.TopAbs import TopAbs_IN, TopAbs_ON

from build_mount import HERE, OUTPUT, ROOT, PARAMETERS, bounds, load_visual, box_between


def inside_checker(shape):
    classifier = BRepClass3d_SolidClassifier(shape.wrapped)
    def inside(point):
        classifier.Perform(gp_Pnt(*point), 1e-6)
        return classifier.State() in (TopAbs_IN, TopAbs_ON)
    return inside


def verify():
    manifest = json.loads((OUTPUT / 'manifest.json').read_text())
    report = {'status': 'RUNNING', 'parts': {}, 'sides': {}, 'motion': {}, 'limitations': [
        'CAD validation is not physical fit or proof of load capacity.',
        'Original DAE is not watertight: finger checks use sampled surface evidence, not a solid collision certificate.',
        'Cable and connector envelope, screw heads on the sensor, liner friction and material strength are not verified.',
        'q=0 is unsafe with this mount. Controller settings have NOT been changed.',
    ]}
    for relative, expected in manifest['input_sha256'].items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    for name in manifest['parts']:
        mesh = trimesh.load(OUTPUT / 'print' / f'{name}.stl', force='mesh')
        shape = cq.importers.importStep(str(OUTPUT / 'cad' / f'{name}_print.step')).val()
        record = {'watertight': bool(mesh.is_watertight), 'winding_consistent': bool(mesh.is_winding_consistent),
                  'components': len(mesh.split(only_watertight=False)), 'step_solids': len(shape.Solids()),
                  'step_valid': bool(shape.isValid()), 'mesh_volume_mm3': float(mesh.volume),
                  'step_volume_mm3': shape.Volume(), 'bounds_mm': mesh.bounds.tolist(),
                  'stl_step_bounds_delta_mm': float(np.abs(mesh.bounds-bounds(shape)).max()),
                  'sha256': hashlib.sha256((OUTPUT / 'print' / f'{name}.stl').read_bytes()).hexdigest()}
        report['parts'][name] = record
        reader = vtk.vtkSTLReader()
        reader.SetFileName(str(OUTPUT / 'print' / f'{name}.stl'))
        reader.Update()
        assert reader.GetErrorCode() == 0
        edges = vtk.vtkFeatureEdges()
        edges.SetInputConnection(reader.GetOutputPort())
        edges.BoundaryEdgesOn()
        edges.NonManifoldEdgesOn()
        edges.FeatureEdgesOff()
        edges.ManifoldEdgesOff()
        edges.Update()
        record['vtk_boundary_or_nonmanifold_edges'] = edges.GetOutput().GetNumberOfCells()
        assert record['vtk_boundary_or_nonmanifold_edges'] == 0, name
        mass = vtk.vtkMassProperties()
        mass.SetInputConnection(reader.GetOutputPort())
        mass.Update()
        record['vtk_volume_mm3'] = mass.GetVolume()
        assert abs(mass.GetVolume()-shape.Volume())/shape.Volume() < 0.015
        assert record['watertight'] and record['winding_consistent'], (name, record)
        assert record['components'] == record['step_solids'] == 1, (name, record)
        assert record['step_valid'] and mesh.volume > 0, (name, record)
        assert record['stl_step_bounds_delta_mm'] < 0.06, (name, record)
        assert abs(mesh.volume-shape.Volume())/shape.Volume() < 0.015, (name, record)
        assert abs(mesh.bounds[0,2]) < 0.001, (name, 'not on print bed')
    sensor = cq.importers.importStep(str(OUTPUT / 'cad' / 'sensor_left_finger_local.step')).val()
    finger = load_visual(ROOT / PARAMETERS['finger_dae'], np.array([0, -50, -673.001]))
    hand = load_visual(ROOT / PARAMETERS['hand_dae'], np.array([0, 0, -658.5]))
    all_local = {}
    for side in ['left', 'right']:
        sign = 1 if side == 'left' else -1
        parts = {kind: cq.importers.importStep(str(OUTPUT / 'cad' / f'{side}_{kind}_finger_local.step')).val()
                 for kind in ['saddle','cap']}
        local_sensor = sensor if side == 'left' else sensor.mirror('XZ')
        parts['sensor'] = local_sensor
        all_local[side] = parts
        intersections = {}
        for first, second in [('saddle','cap'), ('sensor','saddle'), ('sensor','cap')]:
            volume = parts[first].intersect(parts[second]).Volume()
            intersections[f'{first}__{second}_mm3'] = volume
            assert volume < 0.001, (side, first, second, volume)
        local_mesh = finger.copy()
        local_mesh.vertices[:,1] *= sign
        points = np.vstack([local_mesh.vertices, local_mesh.triangles_center])
        inside_counts = {}
        minimum_clearances = []
        classifiers = {kind:inside_checker(shape) for kind,shape in parts.items()}
        for kind in ['saddle','cap','sensor']:
            shape = parts[kind]
            shape_bounds = bounds(shape)
            candidates = points[np.all(points >= shape_bounds[0]-0.001,axis=1) & np.all(points <= shape_bounds[1]+0.001,axis=1)]
            inside = sum(classifiers[kind](point) for point in candidates)
            inside_counts[kind] = {'sample_count':len(candidates),'inside_count':inside}
            assert inside == 0, (side,kind,inside)
        for height in np.arange(PARAMETERS['tongue_z_range'][0],80.5,0.1):
            lines = trimesh.intersections.mesh_plane(local_mesh, [0,0,1], [0,0,height])
            samples = lines.reshape(-1,3)
            if not len(samples):
                raise AssertionError(('missing finger section',side,height))
            minimum_clearances.append(float(samples[:,0].min()))
            for kind in ['saddle','cap','sensor']:
                shape = parts[kind]
                for point in samples[::max(1,len(samples)//12)]:
                    assert not classifiers[kind](point), (side,kind,'section',height,point)
        flange_alignment = []
        for center in PARAMETERS['sensor_hole_centers_step']:
            center_x = center[2]
            center_z = center[0] + PARAMETERS['sensor_origin_left_finger'][2]
            positions = [cq.Vector(center_x,sign*position,center_z)
                         for position in np.linspace(PARAMETERS['tongue_y_range'][0]-0.05,PARAMETERS['tongue_y_range'][1]+0.05,30)]
            clear = all(not parts['saddle'].isInside(point,1e-6) for point in positions)
            assert clear, (side,'flange axis blocked')
            flange_alignment.append(clear)
        report['sides'][side] = {'cad_intersection_volume_mm3':intersections,
                                  'finger_surface_samples':inside_counts,
                                  'finger_sections_checked':len(minimum_clearances),
                                  'sensor_flange_axes_clear':flange_alignment}
        hand_clearances = {kind:float(bounds(shape)[0,2]+PARAMETERS['joint_base_z']-hand.bounds[1,2])
                           for kind,shape in parts.items()}
        assert all(clearance>0 for clearance in hand_clearances.values())
        report['sides'][side]['vertical_gap_from_hand_envelope_mm'] = hand_clearances
    left_minimum = min(bounds(shape)[0,1] for shape in all_local['left'].values())
    right_maximum = max(bounds(shape)[1,1] for shape in all_local['right'].values())
    threshold = (PARAMETERS['minimum_opposed_envelope_gap'] - 2*PARAMETERS['joint_base_y'] - left_minimum + right_maximum)/2
    safe_q = math.ceil(threshold)
    for displacement in [0.0] + list(np.arange(safe_q,PARAMETERS['joint_upper_limit']+0.01,0.25)):
        gap = 2*(PARAMETERS['joint_base_y']+displacement)+left_minimum-right_maximum
        report['motion'][str(displacement)] = {'opposed_envelope_gap_mm':float(gap),'safe':bool(gap >= PARAMETERS['minimum_opposed_envelope_gap'])}
        if displacement >= safe_q:
            assert gap >= PARAMETERS['minimum_opposed_envelope_gap']
    report['recommended_q_min_mm'] = safe_q
    report['geometric_zero_gap_q_mm'] = threshold-PARAMETERS['minimum_opposed_envelope_gap']/2
    report['maximum_opposed_envelope_gap_mm'] = 2*(PARAMETERS['joint_base_y']+PARAMETERS['joint_upper_limit'])+left_minimum-right_maximum
    report['status'] = 'PASS_DIGITAL_FIT_PROTOTYPE_ONLY'
    assembly = cq.importers.importStep(str(OUTPUT / 'assembly_mounts_and_sensors.step')).val()
    assert len(assembly.Solids()) == 8, ('assembly solids',len(assembly.Solids()))
    report['assembly_step_valid'] = bool(assembly.isValid())
    assert report['assembly_step_valid']
    scene = trimesh.load(OUTPUT / 'assembly_preview.glb',force='scene')
    assert len(scene.geometry) == 9, len(scene.geometry)
    report['glb_geometry_count'] = len(scene.geometry)
    (OUTPUT / 'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'status':report['status'],'q_min_mm':safe_q,'max_gap_mm':report['maximum_opposed_envelope_gap_mm'],'parts':len(report['parts'])}))


if __name__ == '__main__':
    raise SystemExit('已作废：抱箍验收不适用于滑块直连WS，见 slider_adapter_plan.md。')
