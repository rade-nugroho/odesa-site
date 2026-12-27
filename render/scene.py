"""Renders the landing page's scroll film with Blender Cycles.

  Blender -b --factory-startup --python site/render/scene.py -- --out DIR [--portrait] [--frames 0,60,120] [--scale 100] [--samples 96]

Every block is one character of crates/odesa-core/tests/samples/ReentrancyBank.sol, cast as a piece of metal type. A frame is a
position of the page's scroll: s runs from 0 (hero) to LAST, one unit per chapter. Positions are written y-up, like the page's
own labels, and turned into Blender's z-up at the end.
"""
import argparse, json, math, os, sys, time
import bpy, bmesh
import numpy as np
from mathutils import Matrix, Quaternion, Vector, Euler

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--out', required=True); ap.add_argument('--portrait', action='store_true'); ap.add_argument('--frames')
ap.add_argument('--scale', type=int, default=100); ap.add_argument('--samples', type=int, default=40)
ap.add_argument('--count', type=int, default=240)
args = ap.parse_args(sys.argv[sys.argv.index('--') + 1:])

LAST, TAU, FOV = 5.41, math.tau, math.radians(28)
SPAN = 2 * math.tan(FOV / 2)
UP = Matrix.Rotation(math.pi / 2, 4, 'X')   # y-up to z-up
CRIMSON = (.76, .012, .065)
rng = np.random.default_rng(17)
CODE = open(os.path.join(HERE, '../../crates/odesa-core/tests/samples/ReentrancyBank.sol')).read().rstrip('\n').split('\n')
NODES = [((0, 2.5, -.6), (1, 4)), ((0, -.2, .4), (5, 5)), ((-2.4, 1.3, 0), (7, 9)), ((1.3, 1.15, .9), (11, 18)), ((2.9, 2.2, -.8), (20, 25)), ((3.5, .5, -.4), (27, 30)), ((2.1, -.45, -.9), (32, 34))]
LINKS = [(3, 1), (0, 1), (0, 2), (0, 3), (0, 4), (0, 5), (0, 6), (2, 1), (4, 1), (6, 1), (4, 5), (4, 6)]   # the first is withdraw.writesAfterCall
QUOTES = {15: 'msg.sender.call{value: amount}("")', 17: 'balances[msg.sender] = 0;'}
MARK = [(7.5, 1), (13.5, 7.5), (10.5, 17), (7.5, 19), (4, 16), (1.5, 8)]   # the stone the film and the step markers use

# s, look at, yaw, pitch, height in view, width in view, side of the subject: -1 left, 1 right
CAMERA = [
    (0, (0, -.42, 0), 0, .02, 2.75, 1.5, 0), (.28, (0, -.1, 0), .1, .03, 2.1, 1.3, 0),
    (.92, (0, .95, 0), -.24, .02, 6, 5.8, -1), (1.4, (.55, 1, 0), .2, .05, 5, 7.5, -1), (1.62, (.55, 1, 0), .34, .07, 4.9, 7.5, -1),
    (2.04, (.7, .68, .6), -.42, .06, 3.2, 2.8, 1), (2.5, (.7, .68, .6), -.1, .1, 3.1, 2.8, 1),
    (3.02, (-.6, 1.2, .1), .2, .03, 2.5, 3.7, -1), (3.42, (-.6, 1.2, .1), -.08, .0, 2.35, 3.6, -1),
    (4, (0, .12, 0), -.34, .06, 2.3, 1.3, 1), (4.42, (0, .12, 0), .12, .12, 2.1, 1.25, 1),
    (5, (0, .1, 0), 0, .1, 2.6, 2.0, -1), (5.45, (0, .1, 0), .26, .2, 2.4, 2.0, -1),
]
# start, end, shape: the blocks move into the shape over this stretch
SHAPES = [(-1, -1, 'mark'), (.2, .88, 'page'), (1.04, 1.4, 'graph'), (1.64, 2.02, 'path'), (2.53, 3, 'quote'), (3.44, 3.94, 'proof'), (4.44, 4.97, 'data')]


def lerp(a, b, t): return a + (b - a) * t
def step(x, a, b):
    t = min(1, max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- the characters and the shapes they take
chars = []
for n, text in enumerate(CODE):
    line, q = n + 1, text.find(QUOTES[n + 1]) if n + 1 in QUOTES else -1
    node = next((i for i, (_, (a, b)) in enumerate(NODES) if a <= line <= b), 0)
    chars += [(ch, line, col, node, q >= 0 and q <= col < q + len(QUOTES[line])) for col, ch in enumerate(text) if ch != ' ']
N = len(chars)
count = [sum(c[3] == i for c in chars) for i in range(len(NODES))]
radius = [.05 + .036 * math.sqrt(c) for c in count]


def ball(i, n):
    y = 1 - 2 * (i + .5) / n; r = math.sqrt(1 - y * y); a = i * 2.39996
    return Vector((math.cos(a) * r, y, math.sin(a) * r))


def facing(d, roll=0):   # +z towards d with +y up: a block's printed face, or the back of a camera or lamp
    z = d.normalized(); x = Vector((0, 1, 0)).cross(z); x = x.normalized() if x.length > 1e-4 else Vector((1, 0, 0))
    return Matrix((x, z.cross(x), z)).transposed().to_quaternion() @ Quaternion((0, 0, 1), roll)


shapes = {k: [] for k in ('mark', 'page', 'graph', 'path', 'quote', 'proof', 'data')}
seen = [0] * len(NODES)
order = rng.permutation(N)
for i, (ch, line, col, node, quoted) in enumerate(chars):
    r = rng.random(8); inner = r[0] < .22; e = int(r[1] * 6); (x1, y1), (x2, y2) = MARK[e], MARK[(e + 1) % 6]
    fill = .33 * math.sqrt(r[3]) if inner else 1 + (r[3] - .5) * .15
    size = .04 + r[4] ** 2 * (.03 if inner else .06)
    shapes['mark'].append((Vector(((lerp(x1, x2, r[2]) - 7.5) * .1 * fill, (10 - lerp(y1, y2, r[2])) * .094 * fill, (r[5] - .5) * (.2 if inner else .24))),
                           Euler(((r[6] - .5) * .5, (r[7] - .5) * .5, math.atan2(y1 - y2, x2 - x1) + (r[0] * 9 % 1 - .5) * .35 + math.pi / 2 * (i % 2))).to_quaternion(),
                           size, 1 if inner else float(r[7] > .3) * (.6 + .4 * r[6]), .75 if inner else .12))
    flat = Vector(((col - 37) * .075, .95 + (18 - line) * .15, 0))
    shapes['page'].append((flat, Quaternion(), .068, .04, 1))
    d = ball(seen[node], count[node]); seen[node] += 1
    at = Vector(NODES[node][0]) + d * radius[node]
    shapes['graph'].append((at, facing(d), .054, .3, .85))
    hot = node in (1, 3)
    shapes['path'].append((at, facing(d), .054, 1 if hot else 0, .8 if hot else .05))
    shapes['quote'].append((flat + Vector((0, 0, .13 if quoted else -.12)), Quaternion(), .068, 1 if quoted else 0, 1 if quoted else .1))
    d = ball(i, N); d.y *= 1.5; f = (math.floor(math.atan2(d.z, d.x) / (TAU / 6)) + .5) * (TAU / 6)
    face = Vector((math.cos(f) / .36, math.copysign(1, d.y) / .8, math.sin(f) / .36))
    shapes['proof'].append((d / face.dot(d) + Vector((0, .12, 0)), facing(face, r[2] * TAU), .05, 1, .2))
    k = int(order[i]); hot = r[5] ** 2
    shapes['data'].append((Vector(((k % 10 - 4.5) * .15, (k // 100 - N // 100 / 2 + .5) * .19 + .1, (k // 10 % 10 - 4.5) * .15)), Quaternion(), .082 if k < N // 100 * 100 else 0, 1 if hot > .5 else 0, .7 if hot > .5 else .08))
jitter = rng.random((N, 6))
HUB = Vector((0, .1, 0))


def turn(name, s):   # the solid shapes turn as one body
    return {'mark': Euler((.02, -.32 + s * 1.5, 0)), 'proof': Euler((0, s * 2.2, 0)), 'data': Euler((.4, .62 + (s - 5) * 2.2, 0))}.get(name, Euler()).to_quaternion()


def pose(name, i, q):
    p, r, size, heat, ink = shapes[name][i]
    return (q @ (p - HUB) + HUB if name in ('mark', 'proof', 'data') else p, q @ r, size, heat, ink)


def blocks_at(s):
    n = max(i for i, sh in enumerate(SHAPES) if s >= sh[0]); start, end, name = SHAPES[n]; before = SHAPES[max(0, n - 1)][2]
    t = min(1, (s - start) / (end - start)) if n else 1
    qa, qb = turn(before, s), turn(name, s)
    out = []
    for i in range(N):
        j = jitter[i]; b = pose(name, i, qb)
        if t >= 1: out.append(b); continue
        a = pose(before, i, qa)
        # a wave from left to right with some blocks early and some late; each leaves slowly, arcs, tumbles and locks in
        late = .55 * j[0] + .45 * min(1, max(0, (b[0].x + 3) / 6)); k = min(1, max(0, t * 1.6 - late * .6)); e = k * k * k * (k * (6 * k - 15) + 10)
        swell = 0 if name == 'path' else math.sin(math.pi * e) * (.95 if name in ('page', 'graph', 'quote') else .55)
        p = a[0].lerp(b[0], e) + Vector((j[1] - .5, j[2] - .35, (j[3] - .3) * 1.2)) * swell
        tumble = Quaternion(Vector((j[4] - .5, j[5] - .5, j[1] - .5)).normalized(), 0 if name == 'path' else TAU * e * (1 if j[2] > .5 else -1))
        out.append((p, a[1].slerp(b[1], e) @ tumble, lerp(a[2], b[2], e), lerp(a[3], b[3], step(e, .2, .9)), lerp(a[4], b[4], step(e, .5, 1))))
    # the proof is one solid stone: the blocks sink into it and break out of it again
    gone = step(s, 3.93, 4.03) * (1 - step(s, 4.42, 4.5))
    if gone: out = [(HUB.lerp(p, 1 - .3 * gone), q, size * (1 - gone), heat, ink) for p, q, size, heat, ink in out]
    return out


def camera_at(s, aspect):
    i = max(n for n in range(len(CAMERA) - 1) if s >= CAMERA[n][0]); A, B = CAMERA[i], CAMERA[i + 1]; t = step(s, A[0], B[0])
    look = Vector(A[1]).lerp(Vector(B[1]), t); yaw, pitch, h, w, side = (lerp(A[n], B[n], t) for n in range(2, 7))
    tall = max(h, w / (aspect * (.86 if args.portrait else .55))); far = tall / SPAN
    if args.portrait: side = 0; look = look + Vector((0, .42 * (1 - step(s, 0, .28)), 0))
    eye = look + Vector((math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch))) * far
    eye.y = max(-1.2, eye.y)
    return eye, look, tall, far, side


# ---------------------------------------------------------------- materials
class Nodes:
    def __init__(self, name):
        self.mat = bpy.data.materials.new(name); self.mat.use_nodes = True; self.t = self.mat.node_tree; self.t.nodes.clear()
    def add(self, kind, inputs=None, **props):
        n = self.t.nodes.new(kind)
        for k, v in props.items(): setattr(n, k, v)
        for k, v in (inputs or {}).items():
            if isinstance(v, bpy.types.NodeSocket): self.t.links.new(v, n.inputs[k])
            else: n.inputs[k].default_value = v
        return n
    def math(self, op, a, b=0.0, c=0.0, clamp=False): return self.add('ShaderNodeMath', {0: a, 1: b, 2: c}, operation=op, use_clamp=clamp).outputs[0]
    def ramp(self, x, lo, hi, to=(0.0, 1.0)): return self.add('ShaderNodeMapRange', {0: x, 1: lo, 2: hi, 3: to[0], 4: to[1]}, interpolation_type='SMOOTHSTEP').outputs[0]
    def mix(self, t, a, b):
        n = self.t.nodes.new('ShaderNodeMix'); n.data_type = 'RGBA'
        for sock, v in ((n.inputs[0], t), (n.inputs[6], a), (n.inputs[7], b)):
            if isinstance(v, bpy.types.NodeSocket): self.t.links.new(v, sock)
            else: sock.default_value = v
        return n.outputs[2]
    def noise(self, vec, scale, detail=6.0, rough=.6): return self.add('ShaderNodeTexNoise', {'Vector': vec, 'Scale': scale, 'Detail': detail, 'Roughness': rough}).outputs[0]
    def stretch(self, vec, scale, loc=(0, 0, 0)): return self.add('ShaderNodeMapping', {'Vector': vec, 'Scale': scale, 'Location': loc}).outputs[0]
    def out(self, shader, volume=None):
        o = self.add('ShaderNodeOutputMaterial', {'Surface': shader} if shader else {})
        if volume: self.t.links.new(volume, o.inputs['Volume'])
        return self.mat


def rgba(c, a=1.0): return (*c, a)


def type_metal():   # cast type: gunmetal or crimson anodised, scratched, smudged, worn bright at the edges
    n = Nodes('type metal'); info = n.add('ShaderNodeObjectInfo'); ch = n.add('ShaderNodeSeparateColor', {0: info.outputs['Color']}); heat = ch.outputs[0]
    shift = n.add('ShaderNodeCombineXYZ', {0: n.math('MULTIPLY', info.outputs['Random'], 91.0), 1: n.math('MULTIPLY', info.outputs['Random'], 37.0), 2: 0.0}).outputs[0]
    local = n.add('ShaderNodeVectorMath', {0: n.add('ShaderNodeTexCoord').outputs['Object'], 1: shift}, operation='ADD').outputs[0]
    smudge, grain = n.noise(local, 2.6, 8.0), n.noise(local, 46.0, 4.0)
    scratch = n.ramp(n.noise(n.stretch(local, (5.0, 140.0, 9.0)), 1.0, 3.0), .62, .72)
    edge = n.add('ShaderNodeNewGeometry').outputs['Pointiness']
    wear = n.math('MULTIPLY', n.ramp(edge, .52, .6), n.ramp(n.noise(local, 7.0, 6.0), .38, .6), clamp=True)
    tone = n.mix(heat, rgba((.095, .09, .098)), rgba((.5, .006, .028)))
    dirty = n.mix(n.ramp(smudge, .35, .75), tone, n.mix(heat, rgba((.04, .038, .042)), rgba((.3, .002, .014))))
    color = n.mix(wear, dirty, n.mix(heat, rgba((.62, .6, .6)), rgba((.95, .32, .36))))
    rough = n.math('ADD', n.math('ADD', n.math('MULTIPLY_ADD', smudge, .28, .14), n.math('MULTIPLY', scratch, .2)), n.math('MULTIPLY', n.noise(local, 260.0, 1.0), .1), clamp=True)
    bump = n.add('ShaderNodeBump', {'Strength': .16, 'Distance': .02, 'Height': n.math('ADD', grain, n.math('MULTIPLY', scratch, -1.4))}).outputs[0]
    return n.out(n.add('ShaderNodeBsdfPrincipled', {'Base Color': color, 'Metallic': 1.0, 'Roughness': rough, 'Normal': bump, 'Coat Weight': 0.0,
                                                   'Emission Color': rgba(CRIMSON), 'Emission Strength': n.math('MULTIPLY', heat, .12)}).outputs[0])


def type_face():   # the raised character, lit from inside as far as it has to be read
    n = Nodes('type face'); info = n.add('ShaderNodeObjectInfo'); ch = n.add('ShaderNodeSeparateColor', {0: info.outputs['Color']}); heat, ink = ch.outputs[0], ch.outputs[1]
    glow = n.mix(heat, rgba((1, .84, .8)), rgba((1, .62, .6)))
    return n.out(n.add('ShaderNodeBsdfPrincipled', {'Base Color': n.mix(heat, rgba((.5, .48, .48)), rgba((.9, .25, .28))), 'Metallic': 1.0, 'Roughness': .28, 'Emission Color': glow,
                                                   'Emission Strength': n.math('MULTIPLY', n.math('POWER', ink, 1.5), n.math('MULTIPLY_ADD', heat, 3.2, 1.5))}).outputs[0])


def concrete(wet=False):   # board-formed concrete: panel seams, tie holes, run-off stains, pits; the floor holds shallow water
    n = Nodes('wet concrete' if wet else 'concrete'); pos = n.add('ShaderNodeNewGeometry').outputs['Position']; xyz = n.add('ShaderNodeSeparateXYZ', {0: pos})
    cloud, fine = n.noise(pos, .55, 10.0, .62), n.noise(pos, 9.0, 10.0, .7)
    pits = n.ramp(n.add('ShaderNodeTexVoronoi', {'Vector': pos, 'Scale': 11.0}).outputs['Distance'], .0, .13)
    if wet:
        stones = n.add('ShaderNodeTexVoronoi', {'Vector': pos, 'Scale': 38.0, 'Randomness': 1.0})
        aggregate = n.ramp(stones.outputs['Distance'], .05, .3)                        # exposed gravel, polished flat
        tint = n.ramp(stones.outputs['Color'], .2, .8)
        cracks = n.add('ShaderNodeTexVoronoi', {'Vector': pos, 'Scale': 1.6, 'Detail': 3.0}, feature='DISTANCE_TO_EDGE')
        crack = n.ramp(n.math('ADD', cracks.outputs['Distance'], n.math('MULTIPLY', n.noise(pos, 9.0, 4.0), .012)), .0, .006, (1.0, 0.0))
        lay = n.math('ADD', n.noise(pos, .38, 6.0, .55), n.math('MULTIPLY', n.noise(pos, 3.0, 4.0), .06))
        pool = n.ramp(lay, .545, .555)                                                   # water has an edge, not a blur
        damp = n.ramp(lay, .49, .545)                                                    # concrete around it stays dark and wet
        grain = n.noise(pos, 140.0, 2.0)
        dry = n.mix(n.math('MULTIPLY', aggregate, .7), n.mix(cloud, rgba((.034, .031, .033)), rgba((.085, .079, .08))), n.mix(tint, rgba((.05, .046, .045)), rgba((.12, .112, .108))))
        dry = n.mix(n.math('MULTIPLY', grain, .18), dry, rgba((.02, .018, .019))); dry = n.mix(crack, dry, rgba((.006, .005, .005)))
        color = n.mix(pool, n.mix(n.math('MULTIPLY', damp, .65), dry, rgba((.016, .014, .015))), rgba((.004, .0035, .004)))
        rough = n.math('ADD', n.math('MULTIPLY', n.math('SUBTRACT', 1.0, n.math('MAXIMUM', pool, n.math('MULTIPLY', damp, .6))), n.math('MULTIPLY_ADD', fine, .25, .38)), .02)
        ripple = n.math('MULTIPLY', n.math('ADD', n.noise(n.stretch(pos, (1.0, 3.0, 1.0)), 7.0, 2.0), n.math('MULTIPLY', n.noise(pos, 30.0, 1.0), .5)), .02)
        h = n.math('ADD', n.math('MULTIPLY', n.math('ADD', n.math('MULTIPLY', grain, .4), n.math('ADD', n.math('MULTIPLY', pits, .6), n.math('MULTIPLY', crack, -1.2))), n.math('SUBTRACT', 1.0, pool)), n.math('MULTIPLY', ripple, pool))
        bump = n.add('ShaderNodeBump', {'Strength': .55, 'Distance': .012, 'Height': h}).outputs[0]
        return n.out(n.add('ShaderNodeBsdfPrincipled', {'Base Color': color, 'Roughness': rough, 'Normal': bump, 'Specular IOR Level': .55}).outputs[0])
    seam = lambda axis, pitch: n.ramp(n.math('ABSOLUTE', n.math('SUBTRACT', n.math('FRACT', n.math('DIVIDE', axis, pitch)), .5)), .0, .012)
    seams = n.math('MULTIPLY', seam(xyz.outputs[2], 1.35), seam(xyz.outputs[0], 1.1))
    boards = n.noise(n.stretch(pos, (.4, .4, 14.0)), 1.0, 3.0); runs = n.ramp(n.noise(n.stretch(pos, (3.2, 3.2, .16)), 1.0, 6.0), .42, .72)
    color = n.mix(cloud, rgba((.045, .04, .043)), rgba((.17, .155, .16))); color = n.mix(n.math('MULTIPLY', runs, .62), color, rgba((.018, .014, .016))); color = n.mix(seams, rgba((.008, .006, .007)), color)
    h = n.math('ADD', n.math('ADD', n.math('MULTIPLY', fine, .5), n.math('MULTIPLY', pits, .35)), n.math('ADD', n.math('MULTIPLY', boards, .5), n.math('MULTIPLY', seams, 1.6)))
    return n.out(n.add('ShaderNodeBsdfPrincipled', {'Base Color': color, 'Roughness': n.ramp(runs, 0, 1, (.82, .42)), 'Normal': n.add('ShaderNodeBump', {'Strength': .6, 'Distance': .05, 'Height': h}).outputs[0]}).outputs[0])


def glow(name, color, strength):
    n = Nodes(name); return n.out(n.add('ShaderNodeEmission', {'Color': rgba(color), 'Strength': strength}).outputs[0])


def ruby():
    n = Nodes('ruby'); pos = n.add('ShaderNodeTexCoord').outputs['Object']
    flaw = n.ramp(n.noise(pos, 5.0, 8.0), .56, .74, (.0, .07))
    bump = n.add('ShaderNodeBump', {'Strength': .05, 'Distance': .01, 'Height': n.noise(pos, 24.0, 3.0)}).outputs[0]
    glass = n.add('ShaderNodeBsdfPrincipled', {'Base Color': rgba((1, .72, .74)), 'Roughness': flaw, 'IOR': 1.76, 'Transmission Weight': 1.0, 'Normal': bump}).outputs[0]
    return n.out(glass, n.add('ShaderNodeVolumeAbsorption', {'Color': rgba((.86, .012, .05)), 'Density': 1.35}).outputs[0])


# ---------------------------------------------------------------- the set
scene = bpy.context.scene
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
def link(o): scene.collection.objects.link(o); return o
def obj(name, data, matrix=None):
    o = link(bpy.data.objects.new(name, data))
    if matrix is not None: o.matrix_world = UP @ matrix
    return o


def finish(bm, name, mats, smooth=.6):
    me = bpy.data.meshes.new(name); bm.normal_update(); bm.to_mesh(me); bm.free(); me.shade_smooth(); me.set_sharp_from_angle(angle=smooth)
    for m in mats: me.materials.append(m)
    return me


def box(bm, size, at=(0, 0, 0), bevel=0, segments=3, mat=0):
    made = bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation(at) @ Matrix.Diagonal((*size, 1)))['verts']
    if bevel: bmesh.ops.bevel(bm, geom=list({e for v in made for e in v.link_edges}), offset=bevel, segments=segments, profile=.6, affect='EDGES')
    if mat:
        for f in {f for v in made if v.is_valid for f in v.link_faces}: f.material_index = mat


font = bpy.data.fonts.load('/System/Library/Fonts/Menlo.ttc')
metal, letter = type_metal(), type_face()
def sort(ch):   # one piece of type: 1 wide, 1.55 high, 1.1 deep, its character raised on +z
    cu = bpy.data.curves.new('t', 'FONT'); cu.font = font; cu.body = ch; cu.size = 1.5; cu.extrude = .035; cu.bevel_depth = .012; cu.bevel_resolution = 1; cu.resolution_u = 5
    tmp = link(bpy.data.objects.new('t', cu)); bpy.context.view_layer.update()
    glyph = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get())); bpy.data.objects.remove(tmp)
    bm = bmesh.new(); bm.from_mesh(glyph); bpy.data.meshes.remove(glyph)
    xs = [v.co.x for v in bm.verts]; bmesh.ops.translate(bm, verts=bm.verts, vec=(-(min(xs) + max(xs)) / 2, -.42, .565))
    for f in bm.faces: f.material_index = 1
    box(bm, (1, 1.55, 1.1), bevel=.055)
    box(bm, (.5, 1.57, .1), at=(0, 0, -.2), bevel=.02, segments=1)   # the nick that real type carries
    return finish(bm, 'sort ' + ch, (metal, letter))
sorts = {ch: sort(ch) for ch in {c[0] for c in chars}}
blocks = [obj(f'b{i}', sorts[c[0]]) for i, c in enumerate(chars)]
for o in blocks: o.rotation_mode = 'QUATERNION'
STEP = LAST / (args.count - 1)

wall = concrete()
n = Nodes('diffuser'); across = n.add('ShaderNodeLayerWeight', {'Blend': .5}).outputs['Facing']
lamp = n.out(n.add('ShaderNodeEmission', {'Color': rgba((1, .02, .07)), 'Strength': n.ramp(across, 0, 1, (3.2, .7))}).outputs[0])
n = Nodes('profile'); profile = n.out(n.add('ShaderNodeBsdfPrincipled', {'Base Color': rgba((.32, .31, .31)), 'Metallic': 1.0, 'Roughness': n.ramp(n.noise(n.add('ShaderNodeTexCoord').outputs['Object'], 60.0), 0, 1, (.3, .55))}).outputs[0])
rs = np.random.default_rng(4)
def rail(bm, size, at):   # the profile sits proud of the wall; the diffuser is set back inside it
    w, h = size; x, y, z = at; thin = min(w, h)
    box(bm, (w + .03 * (w <= thin + 1e-6), h + .03 * (h <= thin + 1e-6), .035), at=(x, y, z - .01), bevel=.004, segments=1)
    box(bm, (w if w > thin else .02, h if h > thin else .02, .02), at=(x, y, z + .004), mat=1)
def tower(x, z, w, h, d):
    bm = bmesh.new(); box(bm, (w, h, d), bevel=.035, segments=2)
    for _ in range(int(rs.integers(1, 4))):   # setbacks and fins, so that edges catch light
        fw, fh = w * rs.uniform(.15, .5), h * rs.uniform(.2, .7); box(bm, (fw, fh, .5), at=(rs.uniform(-.5, .5) * (w - fw), rs.uniform(-.5, .5) * (h - fh), d / 2), bevel=.03, segments=2)
    obj('tower', finish(bm, 'tower', (wall,)), Matrix.Translation((x, h / 2 - 1.5, z)))
    bm = bmesh.new()
    for _ in range(int(rs.integers(1, 3))):   # a light channel runs up the front and steps sideways
        cx, y, front = rs.uniform(-.38, .38) * w, -h / 2, d / 2 + .262
        while y < h / 2 - .3:
            run = rs.uniform(.8, 3.4); top = min(h / 2, y + run); rail(bm, (.022, top - y), (cx, (y + top) / 2, front)); nx = max(-.45 * w, min(.45 * w, cx + rs.uniform(-.5, .5)))
            rail(bm, (abs(nx - cx) + .022, .022), ((cx + nx) / 2, top, front)); cx, y = nx, top
    obj('channel', finish(bm, 'channel', (profile, lamp)), Matrix.Translation((x, h / 2 - 1.5, z)))
for i in range(26):
    side = -1 if i % 2 else 1; tower(side * (3.9 + rs.uniform(0, 1) ** 1.4 * 10), -7.5 - i // 2 * 2.2 - rs.uniform(0, 1.4), rs.uniform(1.3, 3), rs.uniform(8, 22), rs.uniform(1.3, 2.6))
for i in range(9): tower((i - 4) * 2.3 + rs.uniform(-.5, .5), -38 - rs.uniform(0, 9), rs.uniform(1.6, 2.4), rs.uniform(6, 15), 2)
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=90, matrix=Matrix.Rotation(-math.pi / 2, 4, 'X')); obj('floor', finish(bm, 'floor', (concrete(wet=True),)), Matrix.Translation((0, -1.46, 0)))

# the stone: a table, a crown, a girdle and a pavilion, six-sided like MARK
bm = bmesh.new()
for rad, y, off in ((.15, .8, 0), (.265, .57, .5), (.345, .3, 0), (.378, .06, .5), (.345, -.17, 0), (.245, -.46, .5), (.115, -.7, 0)):
    for k in range(6): bm.verts.new((math.cos((k + off) * TAU / 6) * rad, y, math.sin((k + off) * TAU / 6) * rad))
bm.verts.new((0, -.83, 0)); bmesh.ops.convex_hull(bm, input=bm.verts); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bmesh.ops.bevel(bm, geom=list(bm.edges), offset=.004, segments=2, affect='EDGES'); stone = obj('stone', finish(bm, 'stone', (ruby(),), smooth=.12))

# a glowing card that only light passing through the stone can see, as a jeweller would place behind it
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=1); card = obj('card', finish(bm, 'card', (glow('card', (1, .06, .09), .75),)))
card.visible_camera = card.visible_diffuse = card.visible_glossy = card.visible_shadow = card.visible_volume_scatter = False

def rod(name, mat):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=1, radius2=1, depth=1, matrix=Matrix.Translation((0, 0, .5))); return finish(bm, name, (mat,))
n = Nodes('cable'); cable = n.out(n.add('ShaderNodeBsdfPrincipled', {'Base Color': rgba((.4, .1, .13)), 'Metallic': 1.0, 'Roughness': .3, 'Emission Color': rgba(CRIMSON), 'Emission Strength': .9}).outputs[0])
cold_rod, hot_rod = rod('cable', cable), rod('live cable', glow('live', (1, .03, .09), 7))
cables = [obj(f'link{i}', hot_rod if i == 0 else cold_rod) for i in range(len(LINKS))] + [obj('link0 idle', cold_rod)]

# ---------------------------------------------------------------- light, air, camera, render
def area(name, w, h, color):
    L = bpy.data.lights.new(name, 'AREA'); L.shape = 'RECTANGLE'; L.size, L.size_y, L.color = w, h, color; return obj(name, L)
# direction, size and power at the hero's scale: a cool-white key from high front left, two crimson rims from behind, a white hair light above, a faint fill low right
RIG = [(area('key', 2.2, 1.1, (1, .95, .92)), (-3.1, 3.0, 3.6), 210), (area('rim left', .7, 4, (1, .03, .09)), (-3.0, .9, -2.6), 330), (area('rim right', .7, 4, (1, .03, .09)), (3.2, 1.1, -2.3), 330),
       (area('hair', 2.4, .5, (1, .86, .84)), (.4, 3.8, -1.9), 120), (area('fill', 2.5, 2.5, (1, .5, .5)), (3.4, -.2, 3.6), 14)]
shaft = bpy.data.lights.new('shaft', 'SPOT'); shaft.spot_size, shaft.spot_blend, shaft.shadow_soft_size, shaft.color, shaft.energy = math.radians(26), .8, .5, (1, .3, .32), 2600
shaft = obj('shaft', shaft, Matrix.Translation((-2.5, 13, -15)) @ facing(Vector((-2.5, 13, -12))).to_matrix().to_4x4())
subject = bpy.data.collections.new('subject')
for o in blocks + cables + [stone]: subject.objects.link(o)
for o, _, _ in RIG: o.light_linking.receiver_collection = subject
def fixed(o, at, to, power): at, to = Vector(at), Vector(to); o.matrix_world = UP @ Matrix.Translation(at) @ facing(at - to).to_matrix().to_4x4(); o.data.energy = power
fixed(area('skylight', 7, 2, (.86, .9, 1)), (-13, 17, -4), (2, 1, -17), 7500)
fixed(area('wash', 2, 9, (1, .03, .08)), (15, 5, -9), (-4, 3, -22), 2600)
W = bpy.data.worlds.new('night'); scene.world = W; W.use_nodes = True; W.node_tree.nodes['Background'].inputs[0].default_value = (.012, .003, .005, 1); W.node_tree.nodes['Background'].inputs[1].default_value = .35
n = Nodes('haze'); haze = n.out(None, n.add('ShaderNodeVolumePrincipled', {'Color': rgba((1, .86, .86)), 'Density': .0055, 'Anisotropy': .45}).outputs[0])
bm = bmesh.new(); box(bm, (60, 30, 66)); air = obj('haze', finish(bm, 'haze', (haze,)), Matrix.Translation((0, 13.4, -18)))

cam = obj('camera', bpy.data.cameras.new('camera')); scene.camera = cam; c = cam.data
c.sensor_fit, c.sensor_height, c.angle_y, c.clip_start, c.clip_end = 'VERTICAL', 24, FOV, .05, 200
c.dof.use_dof, c.dof.aperture_fstop, c.dof.aperture_blades, c.dof.aperture_rotation = True, 1.2, 9, .3

r = scene.render; r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = (720, 900) if args.portrait else (1600, 900); r.resolution_percentage = args.scale
aspect = r.resolution_x / r.resolution_y; r.use_persistent_data = True; r.image_settings.file_format = 'PNG'; r.image_settings.color_mode = 'RGB'; r.film_transparent = False
cy = scene.cycles; prefs = bpy.context.preferences.addons['cycles'].preferences; prefs.compute_device_type = 'METAL'; prefs.get_devices()
for d in prefs.devices: d.use = d.type == 'METAL'
cy.device = 'GPU'; cy.samples = args.samples; cy.use_adaptive_sampling = True; cy.adaptive_threshold = .045; cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'; cy.denoising_use_gpu = True
cy.denoising_prefilter, cy.denoising_quality = 'FAST', 'BALANCED'   # the accurate mode took half of every frame's time for no visible gain
cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transmission_bounces, cy.volume_bounces, cy.sample_clamp_indirect, cy.blur_glossy = 10, 2, 4, 10, 0, 4, .4
cy.caustics_reflective = cy.caustics_refractive = False; cy.seed = 3
scene.view_settings.view_transform = 'AgX'
for look in ('AgX - Medium High Contrast', 'Medium High Contrast'):
    try: scene.view_settings.look = look; break
    except TypeError: pass
# lens bloom, added after the render as a real lens would
try:
    tree = bpy.data.node_groups.new('lens', 'CompositorNodeTree'); scene.compositing_node_group = tree; tree.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    rl, gl, go = tree.nodes.new('CompositorNodeRLayers'), tree.nodes.new('CompositorNodeGlare'), tree.nodes.new('NodeGroupOutput')
    for k, v in {'Type': 'Bloom', 'Quality': 'High', 'Threshold': 1.2, 'Strength': .3, 'Size': .55, 'Saturation': 1.0}.items():
        if k in gl.inputs: gl.inputs[k].default_value = v
    lens = tree.nodes.new('CompositorNodeLensdist')   # a real lens: dispersion towards the edges, then fall-off into the corners
    for k, v in {'Distortion': -.012, 'Dispersion': .002, 'Jitter': False, 'Fit': True}.items():
        if k in lens.inputs: lens.inputs[k].default_value = v
    shade = tree.nodes.new('CompositorNodeEllipseMask'); veil = tree.nodes.new('CompositorNodeBlur'); dim = tree.nodes.new('ShaderNodeMix'); dim.data_type = 'RGBA'; dim.blend_type = 'MULTIPLY'
    if 'Size' in shade.inputs: shade.inputs['Size'].default_value = (1.25, 1.05)
    if 'Size' in veil.inputs: veil.inputs['Size'].default_value = (420, 420)
    tree.links.new(rl.outputs['Image'], gl.inputs['Image']); tree.links.new(gl.outputs[0], lens.inputs[0]); tree.links.new(shade.outputs[0], veil.inputs[0])
    ramp = tree.nodes.new('ShaderNodeMapRange'); ramp.inputs[3].default_value, ramp.inputs[4].default_value = .62, 1.0; tree.links.new(veil.outputs[0], ramp.inputs[0])
    tree.links.new(lens.outputs[0], dim.inputs[6]); tree.links.new(ramp.outputs[0], dim.inputs[7]); dim.inputs[0].default_value = 1.0; tree.links.new(dim.outputs[2], go.inputs[0])
except Exception as e: print('BLOOM off:', e)


def rod_between(o, a, b, thick):
    d = b - a; o.hide_render = bool(thick <= 0 or d.length < .01)
    if not o.hide_render: o.matrix_world = UP @ Matrix.Translation(a) @ facing(d).to_matrix().to_4x4() @ Matrix.Diagonal((thick, thick, d.length, 1))


def place(s):
    for o, (p, q, size, heat, ink) in zip(blocks, blocks_at(s)):
        o.hide_render = bool(size < 1e-3)
        if not o.hide_render: o.matrix_world = UP @ Matrix.LocRotScale(p, q, Vector((size,) * 3)); o.color = (float(heat), float(ink), 0, 1)
    grown = step(s, 3.84, 4.0) * (1 - step(s, 4.44, 4.54)); spin = Euler((.06, s * 2.2, .05)).to_matrix().to_4x4()
    stone.hide_render = bool(grown < .01); stone.matrix_world = UP @ Matrix.Translation((0, .12, 0)) @ spin @ Matrix.Scale(max(.001, grown), 4)
    card.hide_render = stone.hide_render
    live = step(s, 1.7, 2.0)
    for i, o in enumerate(cables):
        a, b = LINKS[i if i < len(LINKS) else 0]; A, B = Vector(NODES[a][0]), Vector(NODES[b][0]); d = (B - A).normalized(); A, B = A + d * radius[a], B - d * radius[b]
        k = step(s, 1.22 + (i % 12) * .012, 1.4 + (i % 12) * .012) * (1 - step(s, 2.5, 2.6)); grow = live * (1 - step(s, 2.5, 2.6)) if i == 0 else k
        rod_between(o, A, A.lerp(B, grow), .017 if i == 0 else .0065 if grow > 0 else 0)
        if grow <= 0: o.hide_render = True
    eye, look, tall, far, side = camera_at(s, aspect); to = look - eye
    cam.matrix_world = UP @ Matrix.Translation(eye) @ facing(-to).to_matrix().to_4x4()
    c.shift_x = -side * .2 * aspect; c.dof.focus_distance = far - (.35 if s < .5 or s > 3.6 else 0)
    card.matrix_world = UP @ Matrix.Translation(look + to.normalized() * 1.5) @ facing(-to).to_matrix().to_4x4() @ Matrix.Diagonal((.34, .8, 1, 1))
    k = tall / 2.75   # the light rig keeps its angles and grows with the subject
    for o, at, power in RIG:
        p = look + Vector(at) * k; o.matrix_world = UP @ Matrix.Translation(p) @ facing(p - look).to_matrix().to_4x4() @ Matrix.Scale(k, 4); o.data.energy = power * k * k
    bpy.context.view_layer.update()


def labels():   # where the graph's names belong on the frame, as fractions of it
    from bpy_extras.object_utils import world_to_camera_view as view
    return [[round(v, 4) for v in (lambda p: (p.x, 1 - p.y))(view(scene, cam, UP @ (Vector(p) + Vector((0, r + .17, 0)))))] for (p, _), r in zip(NODES, radius)]


moving = [o for o in scene.objects if o.type == 'MESH' and o.name not in ('floor', 'haze') and not o.name.startswith(('tower', 'channel'))] + [o for o, _, _ in RIG]   # the hall's own lamps never move
for o in moving: o.rotation_mode = 'QUATERNION'
r.use_motion_blur, r.motion_blur_shutter = True, .45
def shoot(s):   # key the moving objects half a frame either side, so that the shutter sees them travel; the camera stays sharp, since a reader who stops scrolling stops it
    for o in moving: o.animation_data_clear()
    for k, ds in ((0, -STEP), (2, STEP), (1, 0)):
        place(min(LAST, max(0, s + ds)))
        for o in moving:
            for path in ('location', 'rotation_quaternion', 'scale', 'hide_render'): o.keyframe_insert(path, frame=k)
    scene.frame_set(1)


os.makedirs(args.out, exist_ok=True); frames = [int(f) for f in args.frames.split(',')] if args.frames else sorted(range(args.count), key=lambda f: (f % 16 > 0, f % 4 > 0, f)); spots = {}   # coarse first, so that a part of it can already be played
for f in range(args.count):
    s = LAST * f / (args.count - 1)
    if 1.2 < s < 2.65: place(s); spots[f] = labels()
sides = [round(camera_at(LAST * f / (args.count - 1), aspect)[4], 2) for f in range(args.count)]   # which side to keep when a screen crops the frame
json.dump({'last': LAST, 'count': args.count, 'version': time.strftime('%Y%m%d%H%M'), 'sides': sides, 'labels': spots}, open(os.path.join(args.out, 'labels.json'), 'w'), separators=(',', ':'))
for f in frames:
    path = os.path.join(args.out, f'{f:04d}.png')
    if os.path.exists(path) and not args.frames: continue   # a stopped render picks up where it left off
    t = time.time(); shoot(LAST * f / (args.count - 1)); r.filepath = path; bpy.ops.render.render(write_still=True); print(f'FRAME {f} {time.time() - t:.1f}s', flush=True)
