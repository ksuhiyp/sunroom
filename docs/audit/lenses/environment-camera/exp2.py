import sys; sys.path.insert(0,'.')
FILT="BOX"; FW=1.0
exec(open('exp1.py').read().split("fwd = (0, 1, 0)")[0].replace('FILT="BOX"; FW=1.0',''))
fwd=(0,1,0); up=(0,0,1)
right,nup,f=basis(fwd,up)
W,H=64,32; fov=90.0
cam={"scene.camera.type":"perspective","scene.camera.lookat.orig":[float(x) for x in O],"scene.camera.lookat.target":[float(x) for x in (O+np.array(fwd))],"scene.camera.up":list(map(float,up)),"scene.camera.fieldofview":fov}
P=run(cam,W,H,64)
d=P-O
cx=(d*right).sum(-1); cy=(d*nup).sum(-1); cz=(d*f).sum(-1)
nx=cx/cz; ny=cy/cz   # tangent coords
t=np.tan(np.radians(fov/2))
ys,xs=np.mgrid[0:H,0:W]
# ideal: x window [-1,1]*t over W px; y window [-H/W,H/W]*t over H px; row index bottom-up (ys)
ideal_x=((xs+0.5)/W*2-1)*t
ideal_y=((ys+0.5)/H*2-1)*t*(H/W)
px=t*2/W   # tangent units per pixel
dx=(nx-ideal_x)/px; dy=(ny-ideal_y)/(px)
sl=(slice(4,H-4),slice(8,W-8))
print("perspective CPU, BOX 1.0: x offset (px) mean",dx[sl].mean().round(3),"y offset (px, +up) mean",dy[sl].mean().round(3))
np.save("pos_persp.npy",P)
