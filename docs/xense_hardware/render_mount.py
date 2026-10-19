import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np
import trimesh

from build_mount import OUTPUT, PARAMETERS


COLORS = {'saddle':'#35a0c6','cap':'#2c5d79','sensor':'#e6a045','finger':'#baa784','hand':'#959ca6'}


def entries():
    scene = trimesh.load(OUTPUT/'assembly_preview.glb',force='scene')
    result = {}
    for node in scene.graph.nodes_geometry:
        transform, geometry = scene.graph[node]
        mesh = scene.geometry[geometry].copy()
        mesh.apply_transform(transform)
        result[node] = mesh
    return result


def color_for(name):
    return next(color for key,color in COLORS.items() if key in name)


def add_mesh(axis, mesh, color, stride=1):
    axis.add_collection3d(Poly3DCollection(mesh.triangles[::stride],facecolors=color,linewidths=0,
                         shade=True,lightsource=matplotlib.colors.LightSource(azdeg=120,altdeg=45)))


def setup(axis, title, limits):
    axis.set(title=title,xlabel='X / mm',ylabel='Y / mm',zlabel='Z / mm',
             xlim=limits[0],ylim=limits[1],zlim=limits[2])
    axis.set_box_aspect([upper-lower for lower,upper in limits])
    axis.view_init(25,-53)


def render():
    meshes = entries()
    validation = json.loads((OUTPUT/'validation.json').read_text())
    figure = plt.figure(figsize=(16,10),facecolor='#f5f8fb')
    figure.suptitle('OpenArm V10 + WS | Split-clamp mounting prototype A1\nReal exported geometry - not an AI illustration',fontsize=17)
    assembled = figure.add_subplot(121,projection='3d')
    for name,mesh in meshes.items():
        add_mesh(assembled,mesh,color_for(name))
    setup(assembled,'Paired installation | each joint q = 40 mm',[(-40,40),(-90,90),(-16,110)])
    exploded = figure.add_subplot(122,projection='3d')
    for name,mesh in meshes.items():
        if 'left' not in name:
            continue
        mesh = mesh.copy()
        mesh.apply_translation([0,-(PARAMETERS['joint_base_y']+PARAMETERS['preview_joint_q']),-PARAMETERS['joint_base_z']])
        if 'sensor' in name:
            mesh.apply_translation([0,-28,0])
        if 'cap' in name:
            mesh.apply_translation([0,25,0])
        add_mesh(exploded,mesh,color_for(name))
    setup(exploded,'One finger exploded | sensor / saddle / original finger / cap',[(-34,34),(-60,55),(-5,90)])
    figure.text(0.5,0.045,'CYAN: printed saddle   BLUE: printed cap   GOLD: WS sensor   TAN: retained original finger',ha='center',fontsize=11)
    figure.text(0.5,0.018,f'FIT PROTOTYPE ONLY | q = 0 forbidden | proposed q >= {validation["recommended_q_min_mm"]} mm per joint | cables and fasteners omitted',ha='center',color='#a23e22',fontsize=11)
    figure.tight_layout(rect=(0,0.07,1,0.90))
    figure.savefig(OUTPUT/'assembly_preview.png',dpi=160)

    figure,axes = plt.subplots(2,2,figsize=(15,11),facecolor='#f5f8fb')
    figure.suptitle('A1 manufacture / fit reference | all dimensions mm | STL is 1:1',fontsize=17)
    manifest = json.loads((OUTPUT/'manifest.json').read_text())
    for axis,name in zip(axes.flat,['left_saddle','left_cap','fit_coupon_saddle','fit_coupon_cap']):
        mesh = trimesh.load(OUTPUT/'print'/f'{name}.stl',force='mesh')
        axis.add_collection(PolyCollection(mesh.triangles[:,:,[0,1]],facecolor=color_for(name),edgecolor='none'))
        minimum,maximum = mesh.bounds
        width,depth,height = maximum-minimum
        axis.set_xlim(-5,width+7);axis.set_ylim(-5,depth+10)
        axis.annotate('',xy=(0,depth+3),xytext=(width,depth+3),arrowprops={'arrowstyle':'<->'})
        axis.text(width/2,depth+4,f'{width:.2f}',ha='center')
        axis.annotate('',xy=(width+3,0),xytext=(width+3,depth),arrowprops={'arrowstyle':'<->'})
        axis.text(width+4,depth/2,f'{depth:.2f}',rotation=90,va='center')
        axis.set_title(f'{name} | print Z height {height:.2f}',fontsize=11)
        axis.set_xlabel('Print X / mm');axis.set_ylabel('Print Y / mm');axis.set_aspect('equal');axis.grid(alpha=0.2)
    figure.text(0.5,0.02,'Clamp: 4 x M3 at X = +/-22, finger Z = 44 / 50 (44 x 6 pattern). Sensor: 2 x M3 clearance, pitch 10.00. Mirror parts supplied.',ha='center',fontsize=10)
    figure.tight_layout(rect=(0,0.045,1,0.94))
    figure.savefig(OUTPUT/'dimensions.png',dpi=170)

    figure,axes = plt.subplots(1,2,figsize=(14,6),facecolor='#f5f8fb')
    for name,mesh in meshes.items():
        if 'left' not in name:
            continue
        points = mesh.triangles.copy()
        points[:,:,1] -= PARAMETERS['joint_base_y']+PARAMETERS['preview_joint_q']
        points[:,:,2] -= PARAMETERS['joint_base_z']
        for axis,columns in zip(axes,[[1,2],[0,2]]):
            axis.add_collection(PolyCollection(points[:,:,columns],facecolor=color_for(name),edgecolor='none',alpha=0.8))
    axes[0].set(xlim=(-30,35),ylim=(-8,95),xlabel='Finger Y / mm',ylabel='Finger Z / mm',title='Side section projection | no cable clearance claim')
    axes[1].set(xlim=(-35,35),ylim=(-8,95),xlabel='Finger X / mm',ylabel='Finger Z / mm',title='Front projection | 54 mm clamp width')
    for axis in axes:
        axis.set_aspect('equal');axis.grid(alpha=0.2)
    figure.tight_layout();figure.savefig(OUTPUT/'fit_projection.png',dpi=170)
    print('PNG previews exported')


if __name__ == '__main__':
    raise SystemExit('已作废：抱箍预览不适用于滑块直连WS，见 slider_adapter_plan.md。')
