import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from matplotlib.collections import PolyCollection
import trimesh
import numpy as np
from pathlib import Path
import xml.etree.ElementTree as ET
here=Path(__file__).resolve().parent
repository=here.parents[1]
root=ET.parse(repository/'openarm_ws/src/arm/openarm_description/meshes/ee/openarm_hand/visual/finger.dae').getroot()
namespace={'c':root.tag.split('}')[0][1:]}
geometry=root.find('.//c:geometry/c:mesh',namespace)
source=next(item for item in geometry.findall('c:source',namespace) if 'positions' in item.attrib['id'])
vertices=np.fromstring(source.find('c:float_array',namespace).text,sep=' ').reshape(-1,3)+[0,-50,-673.001]
face_groups=[]
for triangles in geometry.findall('c:triangles',namespace):
 inputs=triangles.findall('c:input',namespace)
 stride=max(int(item.attrib['offset']) for item in inputs)+1
 offset=next(int(item.attrib['offset']) for item in inputs if item.attrib['semantic']=='VERTEX')
 face_groups.append(np.fromstring(triangles.find('c:p',namespace).text,sep=' ',dtype=int).reshape(-1,stride)[:,offset].reshape(-1,3))
mesh=trimesh.Trimesh(vertices,np.vstack(face_groups),process=True)
components=[part for part in mesh.split(only_watertight=False) if len(part.faces)>30]
figure=plt.figure(figsize=(14,9))
for index,view in enumerate([(35,-60),(65,35)]):
 axis=figure.add_subplot(2,2,index+1,projection='3d')
 for number,part in enumerate(components):
  axis.add_collection3d(Poly3DCollection(part.triangles,facecolors='#9bb8cb' if number==0 else '#d99c42',linewidths=0,shade=True))
 axis.set(xlim=(-12,12),ylim=(-5,30),zlim=(-5,10),xlabel='X mm',ylabel='Y mm',zlabel='Z mm',title='Retained slider candidate from actual DAE')
 axis.set_box_aspect((24,35,15));axis.view_init(*view)
for index,cols in enumerate([[0,1],[1,2]]):
 axis=figure.add_subplot(2,2,index+3)
 for number,part in enumerate(components):
  axis.add_collection(PolyCollection(part.triangles[:,:,cols],facecolor='#9bb8cb' if number==0 else '#d99c42',edgecolor='none',alpha=0.7))
 axis.autoscale();axis.axis('equal');axis.grid(alpha=.2);axis.set(xlabel=['X mm','Y mm'][index],ylabel=['Y mm','Z mm'][index])
 if index==0:
  for center_x in [-7.499,7.501]:
   for center_y in [7.5,17.5]:
    axis.plot(center_x,center_y,'r+');axis.text(center_x,center_y,f'({center_x:.3f},{center_y:.1f})',fontsize=8)
figure.tight_layout();figure.savefig(here/'slider_interface_investigation.png',dpi=150)
