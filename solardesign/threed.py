"""Mô phỏng 3D (three.js, HTML tự chứa, xoay được bằng cảm ứng trên điện thoại).

Hai cảnh: (1) bố trí inverter + pin lưu trữ + PCCC trong phòng thiết bị; (2) tấm pin trên mái + hướng + đường đi mặt trời.
three.js được nhúng thẳng vào file nên mở được offline.
"""
from __future__ import annotations

import html
import json
import math
from pathlib import Path
from typing import Optional

from .models import Project

DATA = Path(__file__).parent / "data"
THREE = DATA / "vendor" / "three.r128.min.js"
LEGAL = DATA / "templates" / "legal_vn.json"
e = html.escape

CSS = """
:root{--navy:#1B2A56;--blue:#4A8BC2;--light:#EAF2F9;--ink:#22293a;--green:#1F7A3D;--red:#C0392B;--amber:#E0A92E}
*{margin:0;padding:0;box-sizing:border-box}
html,body{height:100%;font-family:Arial,'Segoe UI',sans-serif;background:#0e1730;overflow:hidden}
#app{position:relative;width:100%;height:100%}
canvas{display:block;touch-action:none}
header{position:absolute;top:0;left:0;right:0;z-index:10;background:linear-gradient(90deg,rgba(27,42,86,.96),rgba(27,42,86,.82));border-bottom:2px solid var(--blue);padding:10px 16px;display:flex;align-items:center;gap:12px;color:#fff}
.mark{width:34px;height:34px;border-radius:50%;background:#fff;display:flex;align-items:center;justify-content:center;font-weight:bold;color:var(--navy);font-size:13px;letter-spacing:-1px;flex:0 0 auto}
header h1{font-size:14px;letter-spacing:.4px}header p{font-size:11px;color:#bcd3ea;margin-top:2px}
.panel{position:absolute;z-index:10;background:rgba(255,255,255,.94);border:1px solid #c8d8ea;border-radius:10px;box-shadow:0 6px 24px rgba(10,20,50,.25);padding:12px 14px;color:var(--ink)}
#legend{left:14px;bottom:14px;max-width:310px;font-size:11.5px;line-height:1.55}
#legend h2{font-size:12px;color:var(--navy);margin-bottom:6px;letter-spacing:.5px}
#legend .row{display:flex;gap:8px;align-items:flex-start;margin-bottom:4px}
.sw{width:11px;height:11px;border-radius:3px;margin-top:3px;flex:0 0 auto}
#ctrl{position:absolute;z-index:10;right:14px;bottom:14px;display:flex;flex-direction:column;gap:8px}
#ctrl button{font:600 12px Arial;border:1px solid var(--blue);border-radius:8px;cursor:pointer;background:#fff;color:var(--navy);padding:8px 12px;text-align:left;min-width:170px}
#ctrl button.on{background:var(--navy);color:#fff;border-color:var(--navy)}
#hint{position:absolute;top:64px;right:14px;z-index:10;font-size:11px;color:#cfe0f2;background:rgba(27,42,86,.55);padding:6px 10px;border-radius:8px}
#note{left:14px;top:64px;max-width:330px;font-size:11.5px;line-height:1.5;border-left:4px solid var(--amber)}
#note b{color:var(--navy)}#note{cursor:pointer}#note.min{max-height:30px;overflow:hidden}
#warn{margin-top:6px;color:#9a5b00;font-size:11px}
#sunp{left:50%;transform:translateX(-50%);bottom:14px;width:min(430px,92vw);font-size:12px}
#sunp label{display:flex;gap:8px;align-items:center;margin:3px 0}
#sunp input[type=range]{flex:1}#sunp select{font-size:12px}
#sunp .ro{color:var(--navy);font-weight:700}
@media (max-width:640px){
 #legend,#hint{display:none}#note{max-width:250px;font-size:10.5px;top:76px}header h1{font-size:12px}
 #ctrl{bottom:150px}#ctrl button{min-width:130px;padding:7px 9px}
 #sunp{bottom:10px}header p{display:none}
}
"""

# ---- chung: cảnh, camera xoay (chuột + cảm ứng 1 ngón xoay, 2 ngón zoom), tiện ích ----
RUNTIME_JS = r"""
const P=__PARAMS__;
const NAVY=0x1b2a56,BLUE=0x4a8bc2;
const scene=new THREE.Scene();
const camera=new THREE.PerspectiveCamera(50,innerWidth/innerHeight,.1,200);
const renderer=new THREE.WebGLRenderer({antialias:true});
renderer.setPixelRatio(Math.min(devicePixelRatio,2));
renderer.setSize(innerWidth,innerHeight);
renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;
document.getElementById('app').appendChild(renderer.domElement);
function box(w,h,d,color,opt){const m=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),new THREE.MeshStandardMaterial(Object.assign({color:color,roughness:.6,metalness:.15},opt||{})));m.castShadow=true;m.receiveShadow=true;return m;}
function canvasTex(draw,w,h){const c=document.createElement('canvas');c.width=w;c.height=h;draw(c.getContext('2d'),w,h);const t=new THREE.CanvasTexture(c);t.anisotropy=4;return t;}
function rrect(g,w,h,r){g.beginPath();g.moveTo(r,0);g.lineTo(w-r,0);g.quadraticCurveTo(w,0,w,r);g.lineTo(w,h-r);g.quadraticCurveTo(w,h,w-r,h);g.lineTo(r,h);g.quadraticCurveTo(0,h,0,h-r);g.lineTo(0,r);g.quadraticCurveTo(0,0,r,0);}
function makeLabel(text,sub,pos,anchor,scale){
  const H=sub?130:84;
  const t=canvasTex((g,w,h)=>{g.fillStyle='rgba(255,255,255,.95)';rrect(g,w,h,18);g.fill();g.strokeStyle='#4A8BC2';g.lineWidth=4;g.stroke();
    g.fillStyle='#1B2A56';g.textAlign='center';g.font='bold 38px Arial';g.fillText(text,w/2,sub?52:h/2+13);
    if(sub){g.font='30px Arial';g.fillStyle='#3a4a63';g.fillText(sub,w/2,98);}},560,H);
  const sp=new THREE.Sprite(new THREE.SpriteMaterial({map:t,depthTest:false}));
  const s=scale||.0016;sp.scale.set(560*s,H*s,1);sp.position.set(pos[0],pos[1],pos[2]);
  const grp=new THREE.Group();grp.add(sp);
  if(anchor){const g2=new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(pos[0],pos[1]-(sub?.10:.07)*(s/.0016),pos[2]),new THREE.Vector3(anchor[0],anchor[1],anchor[2])]);
    grp.add(new THREE.Line(g2,new THREE.LineBasicMaterial({color:BLUE})));}
  return grp;
}
function tube(points,r,color,parent){const curve=new THREE.CatmullRomCurve3(points.map(p=>new THREE.Vector3(p[0],p[1],p[2])));
  const m=new THREE.Mesh(new THREE.TubeGeometry(curve,32,r,10,false),new THREE.MeshStandardMaterial({color:color,roughness:.5}));m.castShadow=true;(parent||scene).add(m);return m;}
/* camera xoay quanh mục tiêu */
let target=new THREE.Vector3(),theta=.6,phi=1.15,dist=5,dmin=2,dmax=40,auto=false;
function applyCam(){phi=Math.max(.2,Math.min(1.5,phi));dist=Math.max(dmin,Math.min(dmax,dist));
  camera.position.set(target.x+dist*Math.sin(phi)*Math.sin(theta),target.y+dist*Math.cos(phi),target.z+dist*Math.sin(phi)*Math.cos(theta));camera.lookAt(target);}
const el=renderer.domElement,ptrs=new Map();let lastPinch=0;
el.addEventListener('pointerdown',ev=>{el.setPointerCapture(ev.pointerId);ptrs.set(ev.pointerId,{x:ev.clientX,y:ev.clientY});lastPinch=0;});
function endp(ev){ptrs.delete(ev.pointerId);lastPinch=0;}
el.addEventListener('pointerup',endp);el.addEventListener('pointercancel',endp);
el.addEventListener('pointermove',ev=>{const p=ptrs.get(ev.pointerId);if(!p)return;
  if(ptrs.size===1){theta-=(ev.clientX-p.x)*.005;phi-=(ev.clientY-p.y)*.005;p.x=ev.clientX;p.y=ev.clientY;applyCam();}
  else if(ptrs.size===2){p.x=ev.clientX;p.y=ev.clientY;const a=[...ptrs.values()];const d=Math.hypot(a[0].x-a[1].x,a[0].y-a[1].y);
    if(lastPinch)dist*=lastPinch/d;lastPinch=d;applyCam();}});
el.addEventListener('wheel',ev=>{ev.preventDefault();dist*=(1+Math.sign(ev.deltaY)*.08);applyCam();},{passive:false});
function bindToggle(id,onChange,labelOn,labelOff,initial){const b=document.getElementById(id);if(!b)return;let on=initial;
  const set=()=>{b.classList.toggle('on',on);b.textContent=on?labelOn:labelOff;onChange(on);};
  b.addEventListener('click',()=>{on=!on;set();});set();}
addEventListener('resize',()=>{camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();renderer.setSize(innerWidth,innerHeight);});
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
const _nt=document.getElementById('note');if(_nt)_nt.addEventListener('click',()=>_nt.classList.toggle('min'));
function run(){(function loop(){requestAnimationFrame(loop);if(auto&&!reduced){theta+=.0035;applyCam();}renderer.render(scene,camera);})();}
"""

PLACEMENT_JS = r"""
scene.background=new THREE.Color(0x101b38);scene.fog=new THREE.Fog(0x101b38,9,22);
scene.add(new THREE.HemisphereLight(0xeaf2f9,0x33415e,.75));
const sunL=new THREE.DirectionalLight(0xfff4e0,.85);sunL.position.set(5,7,4);sunL.castShadow=true;sunL.shadow.mapSize.set(2048,2048);
Object.assign(sunL.shadow.camera,{left:-5,right:5,top:6,bottom:-3});scene.add(sunL);
const fill=new THREE.PointLight(0xbcd5ee,.45,12);fill.position.set(P.room.x*.45,2.6,P.room.z*.9);scene.add(fill);
const RX=P.room.x,RZ=P.room.z,RH=P.room.h;
const floorTex=canvasTex((g,w,h)=>{g.fillStyle='#d9d4c9';g.fillRect(0,0,w,h);g.strokeStyle='#b9b2a4';g.lineWidth=4;
  for(let i=0;i<=8;i++){g.beginPath();g.moveTo(i*w/8,0);g.lineTo(i*w/8,h);g.stroke();g.beginPath();g.moveTo(0,i*h/8);g.lineTo(w,i*h/8);g.stroke();}},512,512);
const floor=new THREE.Mesh(new THREE.PlaneGeometry(RX,RZ),new THREE.MeshStandardMaterial({map:floorTex,roughness:.9}));
floor.rotation.x=-Math.PI/2;floor.position.set(RX/2,0,RZ/2);floor.receiveShadow=true;scene.add(floor);
const wallMat=new THREE.MeshStandardMaterial({color:0xe8edf3,roughness:.95});
const wallB=new THREE.Mesh(new THREE.PlaneGeometry(RX,RH),wallMat);wallB.position.set(RX/2,RH/2,0);wallB.receiveShadow=true;scene.add(wallB);
const wallL=new THREE.Mesh(new THREE.PlaneGeometry(RZ,RH),wallMat.clone());wallL.rotation.y=Math.PI/2;wallL.position.set(0,RH/2,RZ/2);wallL.receiveShadow=true;scene.add(wallL);
let s1=box(RX,.1,.02,0xb9c3cf);s1.position.set(RX/2,.05,.012);scene.add(s1);
let s2=box(.02,.1,RZ,0xb9c3cf);s2.position.set(.012,.05,RZ/2);scene.add(s2);
const ceil=new THREE.Mesh(new THREE.PlaneGeometry(RX,RZ),new THREE.MeshStandardMaterial({color:0xf2f4f7,side:THREE.DoubleSide,roughness:1}));
ceil.rotation.x=Math.PI/2;ceil.position.set(RX/2,RH,RZ/2);scene.add(ceil);
const doorZ=Math.min(RZ-.55,P.room.door_z);
const door=new THREE.Mesh(new THREE.PlaneGeometry(.9,2.2),new THREE.MeshStandardMaterial({color:0xcfd9e4,roughness:.8}));
door.rotation.y=Math.PI/2;door.position.set(.012,1.1,doorZ);scene.add(door);
const dfr=new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(.9,2.2)),new THREE.LineBasicMaterial({color:NAVY}));
dfr.rotation.y=Math.PI/2;dfr.position.copy(door.position);scene.add(dfr);
/* inverter */
const I=P.inv,cx=I.cx,ih=I.h,iw=I.w,id=I.d;
const invG=new THREE.Group();
const body=box(iw,ih,id,0x2b3f63,{metalness:.45,roughness:.35});body.position.set(0,0,id/2);invG.add(body);
const face=new THREE.Mesh(new THREE.PlaneGeometry(iw*.68,ih*.26),new THREE.MeshStandardMaterial({color:0x0c1322,emissive:0x1f6db0,emissiveIntensity:.9}));
face.position.set(0,ih*.22,id+.005);invG.add(face);
const heat=box(iw,ih*.32,.05,0x22334f);heat.position.set(0,-ih*.58,.05);invG.add(heat);
invG.position.set(cx,I.bottom+ih/2,0);scene.add(invG);
/* pin lưu trữ */
const batG=new THREE.Group(),B=P.bat;
if(B){const pl=box(B.w+.06,B.plinth,B.d+.04,0x8d99a8,{roughness:.7});pl.position.set(0,B.plinth/2,(B.d+.04)/2);batG.add(pl);
  for(let i=0;i<B.n;i++){const m=box(B.w,B.mh,B.d,0x17324e,{metalness:.4,roughness:.4});m.position.set(0,B.plinth+B.mh/2+i*(B.mh+.01),(B.d+.04)/2);batG.add(m);
    const led=new THREE.Mesh(new THREE.PlaneGeometry(.05,.05),new THREE.MeshStandardMaterial({color:0x06121f,emissive:0x35c46a,emissiveIntensity:1.2}));
    led.position.set(B.w/2-.1,B.plinth+B.mh/2+i*(B.mh+.01),(B.d+.04)/2+B.d/2+.001);batG.add(led);}
  batG.position.set(B.cx,0,0);scene.add(batG);}
const ac=box(.30,.40,.14,0x9aa7b8,{metalness:.3,roughness:.5});ac.position.set(P.ac.cx,P.ac.cy,.07);scene.add(ac);
/* ống dẫn */
const conduits=new THREE.Group();scene.add(conduits);
tube([[cx,RH,.07],[cx,RH-.8,.07],[cx,I.bottom+ih+.06,.07]],.022,0xE0A92E,conduits);
const invBat=B?tube([[cx-iw/2+.08,I.bottom+.2,.06],[cx-.6,I.bottom-.15,.05],[B.cx+B.w/2-.1,B.plinth+B.n*B.mh-.1,.2]],.018,0x394b66,conduits):null;
tube([[cx+iw/2,I.bottom+ih/2,.06],[P.ac.cx-.15,P.ac.cy,.06]],.016,0x6c7d92,conduits);
tube([[P.ac.cx+.15,P.ac.cy+.05,.06],[Math.min(RX-.05,P.ac.cx+.45),P.ac.cy+.3,.06],[RX-.05,RH-.9,.06]],.016,0x6c7d92,conduits);
/* bình chữa cháy, đầu báo khói, biển cảnh báo */
const ext=new THREE.Group();ext.add(new THREE.Mesh(new THREE.CylinderGeometry(.07,.07,.42,18),new THREE.MeshStandardMaterial({color:0xC0392B,roughness:.35,metalness:.3})));
const nk=new THREE.Mesh(new THREE.CylinderGeometry(.02,.02,.08,10),new THREE.MeshStandardMaterial({color:0x222222}));nk.position.y=.25;ext.add(nk);
ext.position.set(.08,1.0,.55);scene.add(ext);
const det=new THREE.Mesh(new THREE.CylinderGeometry(.07,.09,.04,20),new THREE.MeshStandardMaterial({color:0xffffff,roughness:.6}));det.position.set(cx-.45,RH-.02,Math.min(.7,RZ-.3));scene.add(det);
const signTex=canvasTex((g,w,h)=>{g.fillStyle='#F4C20D';g.fillRect(0,0,w,h);g.strokeStyle='#1b2a56';g.lineWidth=10;g.strokeRect(6,6,w-12,h-12);g.fillStyle='#1b2a56';g.textAlign='center';
  g.font='bold 46px Arial';g.fillText(P.sign[0],w/2,70);g.font='bold 34px Arial';g.fillText(P.sign[1],w/2,125);g.font='30px Arial';g.fillText(P.sign[2],w/2,170);},520,210);
const sign=new THREE.Mesh(new THREE.PlaneGeometry(.52,.21),new THREE.MeshBasicMaterial({map:signTex}));sign.position.set(cx,Math.min(RH-.5,I.bottom+ih+.45),.012);scene.add(sign);
/* vùng an toàn */
const zones=new THREE.Group(),batZone=new THREE.Group();scene.add(zones);zones.add(batZone);
function zone(w,h,d,x,y,z,color,grp){const m=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),new THREE.MeshBasicMaterial({color:color,transparent:true,opacity:.14,depthWrite:false}));m.position.set(x,y,z);grp.add(m);
  const ed=new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry),new THREE.LineBasicMaterial({color:color,transparent:true,opacity:.55}));ed.position.copy(m.position);grp.add(ed);}
const C=P.clear;
zone(iw+2*C.side,ih+2*C.vert,id+C.front,cx,I.bottom+ih/2,(id+C.front)/2,BLUE,zones);
if(B)zone(B.w+.06,B.plinth+B.n*B.mh+.02,B.d+.04+C.bfront,B.cx,(B.plinth+B.n*B.mh)/2,(B.d+.04+C.bfront)/2,0x35c46a,batZone);
const stripTex=canvasTex((g,w,h)=>{g.strokeStyle='#E0A92E';g.lineWidth=14;for(let i=-h;i<w;i+=44){g.beginPath();g.moveTo(i,h);g.lineTo(i+h,0);g.stroke();}},256,128);
stripTex.wrapS=stripTex.wrapT=THREE.RepeatWrapping;stripTex.repeat.set(3,1);
const sw=Math.max(1.2,Math.min(2.0,RX-.8));
const strip=new THREE.Mesh(new THREE.PlaneGeometry(sw,.45),new THREE.MeshBasicMaterial({map:stripTex,transparent:true,opacity:.5}));
strip.rotation.x=-Math.PI/2;strip.position.set(Math.min(RX/2,1.0+sw/2-.2),.005,doorZ);scene.add(strip);
/* nhãn */
const labels=new THREE.Group();scene.add(labels);
const invLab=makeLabel(P.inv.label,'tâm '+(I.bottom+ih/2).toFixed(2).replace('.',',')+' m · cách thiết bị khác ≥'+Math.round(C.side*1000)+' mm',[cx,Math.min(RH-.45,I.bottom+ih+.85),.6],[cx,I.bottom+ih,id/2]);labels.add(invLab);
let batLab=null;if(B){batLab=makeLabel('PIN LFP '+B.kwh+' kWh',B.n+' module · đế kê '+Math.round(B.plinth*1000)+' mm',[B.cx,B.plinth+B.n*B.mh+.55,1.0],[B.cx,B.plinth+B.n*B.mh*.6,B.d]);labels.add(batLab);}
labels.add(makeLabel('TỦ AC/DC + CT ZERO EXPORT','→ tủ điện tổng (TDT)',[P.ac.cx+.1,P.ac.cy+.85,.55],[P.ac.cx,P.ac.cy+.2,.1]));
labels.add(makeLabel('ỐNG DC TỪ MÁI','chống UV',[cx-.35,RH-.15,.45],[cx,RH-.6,.08]));
labels.add(makeLabel('LỐI ĐI — GIỮ THÔNG THOÁNG','không đặt vật cản (lối thoát nạn)',[Math.min(RX/2,1.2),.55,doorZ],[Math.min(RX/2,1.2),.03,doorZ]));
labels.add(makeLabel('BÌNH CHỮA CHÁY',P.ext,[.5,1.75,.9],[.1,1.12,.55]));
target.set(RX*.45,1.05,RZ*.23);dist=Math.max(6.2,RX*2.2);dmin=2.2;dmax=9;applyCam();
bindToggle('bDim',on=>labels.visible=on,'📏 Kích thước: BẬT','📏 Kích thước: TẮT',true);
bindToggle('bZone',on=>zones.visible=on,'🛡️ Vùng an toàn: BẬT','🛡️ Vùng an toàn: TẮT',true);
bindToggle('bRot',on=>auto=on,'🔄 Tự xoay: BẬT','🔄 Tự xoay: TẮT',false);
function setStorage(on){if(P.bat){batG.visible=on;batZone.visible=on;if(batLab)batLab.visible=on;if(invBat)invBat.visible=on;}
  document.querySelectorAll('.st-only').forEach(x=>x.style.display=on?'':'none');
  document.getElementById('invname').textContent=on?P.inv.label:P.inv.label_ng;
  document.getElementById('subt').textContent=on?P.title_st:P.title_ng;}
if(P.bat)bindToggle('bSt',setStorage,'🔋 Pin lưu trữ: CÓ','🔋 Pin lưu trữ: KHÔNG',P.storage_default);else setStorage(false);
run();
"""

ROOF_JS = r"""
scene.background=new THREE.Color(0x9cc8ec);scene.fog=new THREE.Fog(0x9cc8ec,40,120);
const hemi=new THREE.HemisphereLight(0xdcecff,0x4a5a44,.65);scene.add(hemi);
const sun=new THREE.DirectionalLight(0xfff1d6,1.0);sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);
Object.assign(sun.shadow.camera,{left:-14,right:14,top:14,bottom:-14,near:1,far:80});scene.add(sun);scene.add(sun.target);
const sunBall=new THREE.Mesh(new THREE.SphereGeometry(.7,20,20),new THREE.MeshBasicMaterial({color:0xffd24a}));scene.add(sunBall);
const gnd=new THREE.Mesh(new THREE.CircleGeometry(40,64),new THREE.MeshStandardMaterial({color:0x7aa36b,roughness:1}));gnd.rotation.x=-Math.PI/2;gnd.receiveShadow=true;scene.add(gnd);
const grid=new THREE.GridHelper(40,40,0x5d8a52,0x6b985f);grid.position.y=.01;scene.add(grid);
const Bd=P.b,L=Bd.L,W=Bd.W,H=Bd.H;
const house=new THREE.Group();scene.add(house);   /* cục bộ: mặt PV hướng +z (phương vị 180°) */
house.rotation.y=(180-P.az)*Math.PI/180;
const wallM=new THREE.MeshStandardMaterial({color:0xf0ead9,roughness:.95});
const walls=new THREE.Mesh(new THREE.BoxGeometry(L,H,W),wallM);walls.position.y=H/2;walls.castShadow=true;walls.receiveShadow=true;house.add(walls);
const roofM=new THREE.MeshStandardMaterial({color:0xa6492f,roughness:.85,side:THREE.DoubleSide});
const pr=Bd.pitch*Math.PI/180;let ridgeY=H;let slopeLen=0;
if(Bd.shape==='gable'){
  const ov=.3,hw=W/2;slopeLen=hw/Math.cos(pr);ridgeY=H+hw*Math.tan(pr);
  for(const sgn of [1,-1]){const slab=new THREE.Mesh(new THREE.BoxGeometry(L+2*ov,.07,slopeLen+ov),roofM);slab.castShadow=true;slab.receiveShadow=true;
    slab.position.set(0,H+hw*Math.tan(pr)/2-.02,sgn*hw/2+sgn*ov*Math.cos(pr)/2);slab.rotation.x=sgn*pr;house.add(slab);}
  const tri=new THREE.Shape();tri.moveTo(-hw,0);tri.lineTo(hw,0);tri.lineTo(0,hw*Math.tan(pr));
  for(const sx of [-1,1]){const g=new THREE.Mesh(new THREE.ShapeGeometry(tri),wallM);g.rotation.y=Math.PI/2;g.position.set(sx*(L/2+.005),H,0);g.castShadow=true;house.add(g);}
}else{const slab=new THREE.Mesh(new THREE.BoxGeometry(L+.2,.15,W+.2),new THREE.MeshStandardMaterial({color:0xb9b9b9,roughness:.9}));slab.position.y=H+.07;slab.castShadow=true;slab.receiveShadow=true;house.add(slab);ridgeY=H+.15;}
/* mặt tiền: cửa + cửa sổ (đơn giản) */
const doorM=new THREE.Mesh(new THREE.PlaneGeometry(1.1,2.2),new THREE.MeshStandardMaterial({color:0x5b4636}));doorM.position.set(-L*.18,1.1,W/2+.01);house.add(doorM);
for(const fx of [-.34,.05,.3]){const w=new THREE.Mesh(new THREE.PlaneGeometry(1.4,1.3),new THREE.MeshStandardMaterial({color:0x7fb2d9,roughness:.2,metalness:.4}));w.position.set(L*fx+(fx>0?L*.1:0),1.6,W/2+.01);house.add(w);}
/* tấm pin */
const MD=P.mod;const panelTex=canvasTex((g,w,h)=>{g.fillStyle='#10244a';g.fillRect(0,0,w,h);g.strokeStyle='#5f86c4';g.lineWidth=2;
  const cols=12,rows=6;for(let i=1;i<cols;i++){g.beginPath();g.moveTo(i*w/cols,0);g.lineTo(i*w/cols,h);g.stroke();}
  for(let j=1;j<rows;j++){g.beginPath();g.moveTo(0,j*h/rows);g.lineTo(w,j*h/rows);g.stroke();}
  g.strokeStyle='#c7d3e6';g.lineWidth=6;g.strokeRect(0,0,w,h);},256,256);
const panelM=new THREE.MeshStandardMaterial({map:panelTex,roughness:.25,metalness:.55});
const frameM=new THREE.MeshStandardMaterial({color:0xaab4c2,roughness:.5,metalness:.7});
const variants={};
function buildVariant(key){const V=P.variants[key];const grp=new THREE.Group();house.add(grp);
  for(const p of V.panels){const pg=new THREE.Group();
    const m=new THREE.Mesh(new THREE.BoxGeometry(p.w,.04,p.d),panelM);m.castShadow=true;m.receiveShadow=true;pg.add(m);
    const fr=new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry),new THREE.LineBasicMaterial({color:0xd5dbe5}));pg.add(fr);
    pg.position.set(p.x,p.y,p.z);pg.rotation.x=p.rx;grp.add(pg);
    if(p.leg){const leg=box(.05,p.leg,.05,0x8a94a3);leg.position.set(p.x,p.y-p.leg/2-.02,p.z);grp.add(leg);}}
  /* nhãn kích thước dàn pin */
  const lab=makeLabel(V.label,V.sub,V.lab,V.anchor,.0055);grp.add(lab);grp.userData.lab=lab;
  variants[key]=grp;return grp;}
buildVariant('storage');buildVariant('no_storage');
/* la bàn + hướng */
const comp=new THREE.Group();scene.add(comp);
const ring=new THREE.Mesh(new THREE.RingGeometry(9.0,9.15,96),new THREE.MeshBasicMaterial({color:0xffffff,side:THREE.DoubleSide}));ring.rotation.x=-Math.PI/2;ring.position.y=.03;comp.add(ring);
function compassTxt(t,x,z,color){const tx=canvasTex((g,w,h)=>{g.fillStyle=color;g.font='bold 90px Arial';g.textAlign='center';g.fillText(t,w/2,h*.72);},128,128);
  const s=new THREE.Sprite(new THREE.SpriteMaterial({map:tx,depthTest:false}));s.scale.set(1.6,1.6,1);s.position.set(x,.8,z);comp.add(s);}
compassTxt('B',0,-9.9,'#c0392b');compassTxt('N',0,9.9,'#1B2A56');compassTxt('Đ',9.9,0,'#1B2A56');compassTxt('T',-9.9,0,'#1B2A56');
const azA=P.az*Math.PI/180;const dir=new THREE.Vector3(Math.sin(azA),0,-Math.cos(azA));
const arrow=new THREE.ArrowHelper(dir,new THREE.Vector3(0,.05,0).addScaledVector(dir,W/2+.8),4.2,0xf5a623,.9,.6);comp.add(arrow);
const azLab=makeLabel('MẶT PV HƯỚNG '+Math.round(P.az)+'° ('+P.az_name+')','độ dốc mái '+P.tilt+'°',[dir.x*(W/2+5.6),2.6,dir.z*(W/2+5.6)],[dir.x*(W/2+5),.2,dir.z*(W/2+5)],.0055);comp.add(azLab);
/* mặt trời: công thức Cooper + phương trình thời gian rút gọn, giờ mặt trời */
const D2R=Math.PI/180;
function sunPos(lat,n,h){const dec=23.45*Math.sin(D2R*360*(284+n)/365)*D2R,ph=lat*D2R,w=15*(h-12)*D2R;
  const se=Math.sin(ph)*Math.sin(dec)+Math.cos(ph)*Math.cos(dec)*Math.cos(w);const el=Math.asin(Math.max(-1,Math.min(1,se)));
  let az=Math.atan2(Math.sin(w),Math.cos(w)*Math.sin(ph)-Math.tan(dec)*Math.cos(ph))+Math.PI;return [el/D2R,((az/D2R)%360+360)%360];}
const MID=[17,47,75,105,135,162,198,228,258,288,318,344];
const pathLine=new THREE.Group();scene.add(pathLine);
function drawPath(n){pathLine.clear();const pts=[];for(let h=4;h<=20;h+=.25){const [el,az]=sunPos(P.lat,n,h);if(el<0)continue;const r=22,a=az*D2R,e=el*D2R;
  pts.push(new THREE.Vector3(r*Math.cos(e)*Math.sin(a),r*Math.sin(e),-r*Math.cos(e)*Math.cos(a)));}
  if(pts.length>1)pathLine.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),new THREE.LineBasicMaterial({color:0xffd24a})));}
const sl=document.getElementById('hour'),ms=document.getElementById('month'),ro=document.getElementById('sunro');
function updSun(){const n=MID[+ms.value],h=+sl.value;const [el,az]=sunPos(P.lat,n,h);drawPath(n);
  const r=22,a=az*D2R,e=Math.max(el,-5)*D2R;const v=new THREE.Vector3(r*Math.cos(e)*Math.sin(a),r*Math.sin(e),-r*Math.cos(e)*Math.cos(a));
  sunBall.position.copy(v);sun.position.copy(v);sun.intensity=el>2?1.0*Math.min(1,el/12+.25):0;hemi.intensity=el>0?.65:.25;
  const hh=Math.floor(h),mm=Math.round((h-hh)*60);ro.textContent=hh+':'+String(mm).padStart(2,'0')+' · cao độ '+el.toFixed(0)+'° · phương vị '+az.toFixed(0)+'°'+(el<=0?' (ban đêm)':'');
  document.getElementById('hlab').textContent=hh+':'+String(mm).padStart(2,'0');}
sl.addEventListener('input',updSun);ms.addEventListener('change',updSun);
function setVariant(on){const k=on?'storage':'no_storage';variants.storage.visible=on;variants.no_storage.visible=!on;
  document.getElementById('subt').textContent=P.variants[k].title;
  document.getElementById('npan').textContent=P.variants[k].n+' tấm · '+P.variants[k].kwp+' kWp';}
target.set(0,H*.9,0);dist=Math.max(28,L*2.1);dmin=6;dmax=70;theta=.9;phi=1.05;applyCam();
bindToggle('bDim',on=>{for(const k in variants)variants[k].userData.lab.visible=on;comp.visible=on;},'📏 Kích thước & la bàn: BẬT','📏 Kích thước & la bàn: TẮT',true);
bindToggle('bRot',on=>auto=on,'🔄 Tự xoay: BẬT','🔄 Tự xoay: TẮT',false);
bindToggle('bSt',setVariant,'🔋 Pin lưu trữ: CÓ (nhiều tấm)','🔋 Pin lưu trữ: KHÔNG (ít tấm)',P.storage_default);
ms.value=String(P.month_default);sl.value=String(P.hour_default);updSun();
run();
"""


def _legal() -> dict:
    return json.loads(LEGAL.read_text(encoding="utf-8"))


def _page(title: str, h1: str, sub: str, body: str, params: dict, scene_js: str) -> str:
    three = THREE.read_text(encoding="utf-8")
    js = RUNTIME_JS.replace("__PARAMS__", json.dumps(params, ensure_ascii=False)) + scene_js
    return f"""<!DOCTYPE html><html lang="vi"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0,maximum-scale=1.0,user-scalable=no">
<title>{e(title)}</title><style>{CSS}</style></head><body><div id="app">
<header><div class="mark">N&amp;L</div><div><h1>{e(h1)}</h1><p id="subt">{e(sub)}</p></div></header>
<div id="hint">Kéo để xoay · chụm 2 ngón / lăn chuột để phóng to</div>
{body}
</div><script>{three}</script><script>
(function(){{"use strict";
{js}
}})();</script></body></html>"""


def _wh(dims, default):
    d = dims or default
    return [x / 1000 for x in d]


def placement_params(project: Project, cat, inv, battery, legal: dict, storage_default: bool = True):
    from .models import EquipmentRoom
    room = project.room or EquipmentRoom()
    clr = legal["clearances"]
    side, vert, bfront = clr["inv_side_mm"] / 1000, clr["inv_vert_mm"] / 1000, clr["battery_front_mm"] / 1000
    iw, ih, idp = _wh(inv.dims_mm, [500, 620, 240])
    RX, RZ, RH = room.width_m, room.depth_m, room.height_m
    cx = 0.52 * RX
    warns = []
    bottom = 1.10
    if bottom + ih + vert > RH:
        warns.append("Phòng thấp: không đủ vùng trống 500 mm phía trên inverter.")
    ac_cx = cx + iw / 2 + 0.40 + 0.15
    if ac_cx + 0.15 > RX - 0.05:
        warns.append("Phòng hẹp: tủ AC/DC + CT sát/ra ngoài tường phải.")
    bat = None
    if battery is not None:
        n = battery.modules
        bw, bh, bd = _wh(battery.module_dims_mm, [600, 300, 360])
        plinth = clr["battery_plinth_mm"] / 1000
        bcx = cx - iw / 2 - side - (bw + 0.06) / 2 - 0.12
        if bcx - bw / 2 < 0.08:
            warns.append("Phòng hẹp: pin không đủ chỗ giữ khoảng trống ≥300 mm với inverter.")
            bcx = max(bcx, bw / 2 + 0.08)
        if bd + 0.04 + bfront > RZ - 0.1:
            warns.append("Phòng nông: không đủ vùng trống ≥600 mm phía trước pin.")
        bat = {"cx": bcx, "w": bw, "mh": bh, "d": bd, "n": n, "plinth": plinth, "kwh": f"{battery.nominal_kwh:g}"}
    door_z = room.door_x_m if room.door_x_m is not None else RZ - 0.55
    return {
        "room": {"x": RX, "z": RZ, "h": RH, "door_z": door_z},
        "inv": {"cx": cx, "bottom": bottom, "w": iw, "h": ih, "d": idp,
                "label": f"INVERTER HYBRID {inv.pac_kw:g} kW", "label_ng": f"INVERTER ON-GRID {inv.pac_kw:g} kW"},
        "bat": bat, "ac": {"cx": ac_cx, "cy": 1.50},
        "clear": {"side": side, "vert": vert, "front": 0.0, "bfront": bfront},
        "ext": legal["extinguisher"], "sign": legal["warning_sign"], "storage_default": storage_default,
        "title_st": "Hybrid có pin lưu trữ", "title_ng": "On-grid không lưu trữ", "_warn": warns,
    }, warns


def placement_html(project: Project, cat, d_storage, d_nostorage=None, storage_default: bool = True) -> tuple[str, list]:
    legal = _legal()
    bid = (project.variants.get("storage") or {}).get("battery_id") or project.system.battery_id
    battery = cat.battery(bid) if cat.batteries else None
    inv = d_storage.inverter
    params, warns = placement_params(project, cat, inv, battery, legal, storage_default)
    if d_nostorage is not None:
        params["inv"]["label_ng"] = f"INVERTER ON-GRID {d_nostorage.inverter.pac_kw:g} kW"
    loc = (project.room.location if project.room else "") or ""
    bat_txt = f"{battery.nominal_kwh:g} kWh" if battery else ""
    h1 = f"BỐ TRÍ 3D — INVERTER & PIN LƯU TRỮ{(' ' + bat_txt) if bat_txt else ''} · PCCC"
    sub = f"{'Vị trí: ' + loc + ' · ' if loc else ''}Công trình {project.name}"
    st_def = "Hybrid có pin lưu trữ" if storage_default else "On-grid không lưu trữ"
    legend = f"""<div class="panel" id="legend"><h2>CHÚ GIẢI</h2>
<div class="row"><span class="sw" style="background:#2b3f63"></span><span id="invname">{e(params['inv']['label'])}</span> — treo tường, tâm máy ~{params['inv']['bottom']+params['inv']['h']/2:.2f} m</div>
<div class="row st-only"><span class="sw" style="background:#17324e"></span>Pin LFP {e(bat_txt)} — đế kê {int(legal['clearances']['battery_plinth_mm'])} mm</div>
<div class="row"><span class="sw" style="background:#9aa7b8"></span>Tủ AC/DC + CT Zero Export → đấu về TDT</div>
<div class="row"><span class="sw" style="background:#C0392B"></span>Bình chữa cháy ({e(legal['extinguisher'])})</div>
<div class="row"><span class="sw" style="background:rgba(74,139,194,.5)"></span>Vùng trống an toàn (≥{legal['clearances']['inv_side_mm']} hai bên · ≥{legal['clearances']['inv_vert_mm']} trên/dưới inverter<span class="st-only"> · ≥{legal['clearances']['battery_front_mm']} trước pin</span>)</div>
<div class="row"><span class="sw" style="background:#E0A92E"></span>Ống DC chống UV từ mái xuống</div></div>"""
    warn_html = ("<div id='warn'>⚠ " + "<br>⚠ ".join(map(e, warns)) + "</div>") if warns else ""
    body = f"""<div class="panel" id="note"><b>Nguyên tắc bố trí ({e(legal['pccc_basis'])}):</b> {e(legal['pccc_note'])}{warn_html}</div>{legend}
<div id="ctrl">{'<button id="bSt">🔋 Pin lưu trữ</button>' if battery else ''}<button id="bDim">📏 Kích thước</button><button id="bZone">🛡️ Vùng an toàn</button><button id="bRot">🔄 Tự xoay</button></div>"""
    page = _page(f"Nam Linh — Bố trí 3D Inverter & Pin — {project.name}", h1, st_def if storage_default else sub, body, params, PLACEMENT_JS)
    return page, warns


AZ_NAMES = ["Bắc", "Đông Bắc", "Đông", "Đông Nam", "Nam", "Tây Nam", "Tây", "Tây Bắc"]


def az_name(az: float) -> str:
    return AZ_NAMES[int(((az % 360) + 22.5) // 45) % 8]


def _layout_panels(project: Project, mod, n: int, tilt: float, lat: float):
    """Xếp n tấm lên mái. Trả về (danh sách tấm, cảnh báo, bbox dàn trong mặt phẳng mái (u,v))."""
    from . import solar
    b = project.building
    lay = project.layout
    warns = []
    ml, mw = mod.length_mm / 1000, mod.width_mm / 1000
    portrait = lay.orientation == "portrait"
    pw, pd = (mw, ml) if portrait else (ml, mw)  # pw: dọc đường nóc, pd: dọc mái dốc
    per_row = max(1, lay.modules_per_row or math.ceil(n / 2))
    rows = math.ceil(n / per_row)
    gap = 0.02
    pr = math.radians(b.pitch_deg if b.pitch_deg is not None else tilt)
    panels = []
    arr_w = per_row * pw + (per_row - 1) * gap
    arr_d = rows * pd + (rows - 1) * gap
    if b.shape == "gable":
        hw = b.width_m / 2
        slope = hw / math.cos(pr)
        ridgeY = b.wall_height_m + hw * math.tan(pr)
        if arr_d > slope - b.ridge_margin_m - b.eave_margin_m + 1e-9:
            warns.append(f"{rows} hàng ({arr_d:.2f} m) không lọt mái dốc {slope:.2f} m với chừa nóc/mép {b.ridge_margin_m}/{b.eave_margin_m} m.")
        if arr_w > b.length_m - 2 * b.side_margin_m + 1e-9:
            warns.append(f"Dàn pin rộng {arr_w:.2f} m vượt chiều dài mái {b.length_m} m.")
        idx = 0
        for r in range(rows):
            cnt = min(per_row, n - idx)
            s0 = b.ridge_margin_m + r * (pd + gap) + pd / 2  # tâm tấm, khoảng cách dọc dốc từ nóc
            row_w = cnt * pw + (cnt - 1) * gap
            for c in range(cnt):
                u = -row_w / 2 + pw / 2 + c * (pw + gap)
                panels.append({"x": u, "y": ridgeY - s0 * math.sin(pr) + 0.11, "z": s0 * math.cos(pr),
                               "rx": pr, "w": pw, "d": pd})
            idx += cnt
        lab_y = ridgeY + 1.4
        anchor = [0, ridgeY - (b.ridge_margin_m + arr_d / 2) * math.sin(pr) + .1, (b.ridge_margin_m + arr_d / 2) * math.cos(pr)]
        used_tilt = math.degrees(pr)
    else:  # mái bằng: dàn nghiêng trên chân đỡ, cách hàng chống che bóng
        t = math.radians(tilt)
        az = project.array.azimuth_deg if project.array.azimuth_deg is not None else 180
        pitch = solar.row_pitch(lat, tilt, az, pd)
        top = b.wall_height_m + 0.15
        z_front = b.width_m / 2 - b.eave_margin_m
        if rows * pitch > b.width_m - b.eave_margin_m - b.ridge_margin_m + pd * math.cos(t):
            warns.append("Mái bằng không đủ chỗ cho số hàng với khoảng cách chống che bóng.")
        if arr_w > b.length_m - 2 * b.side_margin_m + 1e-9:
            warns.append(f"Dàn pin rộng {arr_w:.2f} m vượt chiều dài mái {b.length_m} m.")
        idx = 0
        for r in range(rows):
            cnt = min(per_row, n - idx)
            zc = z_front - r * pitch - pd * math.cos(t) / 2
            yc = top + 0.3 + pd * math.sin(t) / 2 - 0.0
            row_w = cnt * pw + (cnt - 1) * gap
            for c in range(cnt):
                u = -row_w / 2 + pw / 2 + c * (pw + gap)
                panels.append({"x": u, "y": yc, "z": zc, "rx": t, "w": pw, "d": pd, "leg": 0.3 + pd * math.sin(t) / 2})
            idx += cnt
        lab_y = top + 3.0
        anchor = [0, top + 1.0, z_front - (rows * pitch) / 2]
        used_tilt = tilt
    return panels, warns, {"arr_w": arr_w, "arr_d": arr_d, "rows": rows, "per_row": per_row, "lab_y": lab_y,
                           "anchor": anchor, "tilt": used_tilt}


def roof_html(project: Project, cat, designs: dict, hour: float = 12.0, month_idx: int = 11) -> tuple[str, list]:
    """designs: {'storage': Design, 'no_storage': Design}."""
    b = project.building
    if b is None:
        raise ValueError("Project cần mục 'building' để dựng mô hình mái.")
    if project.site.lat is None:
        raise ValueError("Cần toạ độ (site.lat) để tính vị trí mặt trời.")
    az = project.array.azimuth_deg if project.array.azimuth_deg is not None else 180.0
    tilt = b.pitch_deg if b.pitch_deg is not None else (project.array.tilt_deg if project.array.tilt_deg is not None else 15.0)
    warns, variants = [], {}
    for key, d in designs.items():
        panels, w, info = _layout_panels(project, d.module, d.n_modules, tilt, project.site.lat)
        warns += [f"[{'có lưu trữ' if key == 'storage' else 'không lưu trữ'}] {x}" for x in w]
        kwp = round(d.n_modules * d.module.pmax_w / 1000, 2)
        variants[key] = {
            "panels": panels, "n": d.n_modules, "kwp": f"{kwp:g}",
            "label": f"{d.n_modules} TẤM · {kwp:g} kWp",
            "sub": f"{info['rows']} hàng × {info['per_row']} · dàn {info['arr_w']:.1f}×{info['arr_d']:.1f} m",
            "lab": [0, info["lab_y"], info["anchor"][2]], "anchor": info["anchor"],
            "title": "Hybrid có pin lưu trữ" if key == "storage" else "On-grid không lưu trữ (Zero Export)"}
    params = {"b": {"L": b.length_m, "W": b.width_m, "H": b.wall_height_m, "pitch": tilt, "shape": b.shape},
              "az": az, "az_name": az_name(az), "tilt": f"{tilt:g}", "lat": project.site.lat, "mod": {},
              "variants": variants, "storage_default": "storage" in designs, "hour_default": hour, "month_default": month_idx}
    sub = f"Công trình {project.name} · {project.site.lat:.4f}°N, {project.site.lon:.4f}°E"
    warn_html = ("<div id='warn'>⚠ " + "<br>⚠ ".join(map(e, warns)) + "</div>") if warns else ""
    month_opts = "".join(f'<option value="{i}">Tháng {i + 1}</option>' for i in range(12))
    body = f"""<div class="panel" id="note"><b>Mô phỏng tấm pin trên mái.</b> <span id="npan"></span><br>
Mái hướng {e(az_name(az))} ({az:.0f}°), dốc {tilt:g}°. Kéo thanh giờ/tháng để xem bóng và vị trí mặt trời (giờ mặt trời, 12:00 = chính ngọ).{warn_html}</div>
<div id="ctrl"><button id="bSt">🔋 Pin lưu trữ</button><button id="bDim">📏 Kích thước</button><button id="bRot">🔄 Tự xoay</button></div>
<div class="panel" id="sunp"><label>Tháng <select id="month">{month_opts}</select> <span class="ro" id="sunro"></span></label>
<label>Giờ <input type="range" id="hour" min="5" max="19" step="0.25" value="12"> <b id="hlab">12:00</b></label></div>"""
    return _page(f"Nam Linh — Pin trên mái 3D — {project.name}", "MÔ PHỎNG TẤM PIN TRÊN MÁI · HƯỚNG & BÓNG NẮNG", sub, body, params, ROOF_JS), warns
