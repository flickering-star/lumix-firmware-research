"""Decode/encode the bounded native type11/type7 profile-icon asset form.

These assets contain OpenVG segment bytes and float32 coordinates, not a
compressed pixel bitmap. Optional previews rasterize those paths on the host;
they are asset previews, not a native LCD/GPU emulation result.
"""
from dataclasses import dataclass
import math
from pathlib import Path
import struct

ARITY = {0:0,2:2,4:2,6:1,8:1,10:4,12:6,14:2,16:4}
SVG = {0:'Z',2:'M',4:'L',6:'H',8:'V',10:'Q',12:'C',14:'T',16:'S'}


@dataclass(frozen=True)
class Icon:
    width: int
    height: int
    commands: bytes
    coordinates: tuple

    def validate(self):
        if not 1<=self.width<=2048 or not 1<=self.height<=2048 or not 1<=len(self.commands)<=65536:
            raise ValueError('Icon dimensions/segment count out of bounds')
        if any(c&~1 not in ARITY for c in self.commands):
            raise ValueError('Unreviewed OpenVG segment in icon')
        if len(self.coordinates)!=sum(ARITY[c&~1] for c in self.commands):
            raise ValueError('Icon segment/coordinate counts differ')
        if any(not math.isfinite(v) or abs(v)>32768 for v in self.coordinates):
            raise ValueError('Nonfinite or out-of-range icon coordinate')
        return self


def decode(raw, base, address):
    def read(at, size):
        if not base<=at<=at+size<=base+len(raw):raise ValueError('Icon pointer escapes owned image')
        return raw[at-base:at-base+size]
    kind,width,height,reserved,count,children=struct.unpack('<4H2I',read(address,16))
    if (kind,reserved,count)!=(11,0,1):raise ValueError('Only observed single-child type11 icons are supported')
    child=struct.unpack('<I',read(children,4))[0]
    kind,geometry=struct.unpack('<2I',read(child,8))
    if kind!=7:raise ValueError('Only observed type7 path children are supported')
    count,segments,coordinates=struct.unpack('<3I',read(geometry,12))
    if not 1<=count<=65536:raise ValueError('Unbounded path segment count')
    commands=read(segments,count)
    if any(c&~1 not in ARITY for c in commands):raise ValueError('Unreviewed path segment')
    scalars=sum(ARITY[c&~1] for c in commands)
    values=struct.unpack('<'+'f'*scalars,read(coordinates,4*scalars))
    return Icon(width,height,commands,values).validate()


def encode(icon, address):
    """Build complete pointer-bearing resource+path storage at an owned ROM VA."""
    icon.validate()
    segments=address+16
    coordinates=(segments+len(icon.commands)+3)&~3
    geometry=coordinates+len(icon.coordinates)*4
    child=geometry+12
    children=child+8
    data=bytearray(children+8-address)
    struct.pack_into('<4H2I',data,0,11,icon.width,icon.height,0,1,children)
    data[16:16+len(icon.commands)]=icon.commands
    struct.pack_into('<'+'f'*len(icon.coordinates),data,coordinates-address,*icon.coordinates)
    struct.pack_into('<3I',data,geometry-address,len(icon.commands),segments,coordinates)
    struct.pack_into('<2I',data,child-address,7,geometry)
    struct.pack_into('<2I',data,children-address,child,0)
    canonical=decode(bytes(data),address,address)
    if canonical.commands!=icon.commands or canonical.coordinates!=struct.unpack(
            '<'+'f'*len(icon.coordinates),struct.pack('<'+'f'*len(icon.coordinates),*icon.coordinates)):
        raise ValueError('Native asset roundtrip differs')
    return bytes(data)


def svg(icon, path, *, scale=8):
    icon.validate();parts=[];at=0
    for c in icon.commands:
        n=ARITY[c&~1];args=icon.coordinates[at:at+n];at+=n
        name=SVG[c&~1];name=name.lower() if c&1 else name
        parts.append(name+' '.join('%.7g'%v for v in args))
    Path(path).write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{icon.width*scale}" height="{icon.height*scale}" '
        f'viewBox="0 0 {icon.width} {icon.height}"><rect width="{icon.width}" height="{icon.height}" '
        'fill="#222"/><path d="'+' '.join(parts)+'" fill="white" fill-rule="nonzero"/></svg>\n')


def preview(icons, output):
    """Host-only path previews, using optional preinstalled matplotlib."""
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    from matplotlib.path import Path as PlotPath
    from matplotlib.patches import PathPatch
    rows=list(icons)
    fig,axes=plt.subplots(len(rows),1,figsize=(8,1.4*len(rows)),squeeze=False)
    fig.patch.set_facecolor('#222222')
    for axis,(name,icon) in zip(axes[:,0],rows):
        icon.validate();vertices=[];codes=[];at=0;point=(0.,0.);start=point;control=None;previous=None
        for command in icon.commands:
            op=command&~1;n=ARITY[op];values=icon.coordinates[at:at+n];at+=n
            def xy(i):
                p=(values[i],values[i+1])
                return (p[0]+point[0],p[1]+point[1]) if command&1 else p
            if op==0:
                vertices.append(start);codes.append(PlotPath.CLOSEPOLY);point=start;control=None
            elif op in (2,4):
                point=xy(0);vertices.append(point);codes.append(PlotPath.MOVETO if op==2 else PlotPath.LINETO)
                if op==2:start=point
                control=None
            elif op in (6,8):
                value=values[0]+(point[0] if op==6 else point[1]) if command&1 else values[0]
                point=(value,point[1]) if op==6 else (point[0],value)
                vertices.append(point);codes.append(PlotPath.LINETO);control=None
            elif op in (10,12):
                points=[xy(i) for i in range(0,n,2)]
                vertices.extend(points);codes.extend([PlotPath.CURVE3 if op==10 else PlotPath.CURVE4]*len(points))
                point=points[-1];control=points[-2]
            elif op in (14,16):
                first=(2*point[0]-control[0],2*point[1]-control[1]) if control and previous in (
                    (10,14) if op==14 else (12,16)) else point
                points=[first,*[xy(i) for i in range(0,n,2)]]
                vertices.extend(points);codes.extend([PlotPath.CURVE3 if op==14 else PlotPath.CURVE4]*len(points))
                point=points[-1];control=points[-2]
            previous=op
        axis.set_facecolor('#222222');axis.add_patch(PathPatch(PlotPath(vertices,codes),facecolor='white',edgecolor='none'))
        axis.set_xlim(0,icon.width);axis.set_ylim(icon.height,0);axis.set_aspect('equal');axis.axis('off')
        axis.set_title(name,color='white',fontsize=10,loc='left')
    fig.tight_layout();fig.savefig(output,dpi=160,facecolor=fig.get_facecolor());plt.close(fig)
