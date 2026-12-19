/* All drawing is a function of the requested time. Positions are in 1080p design units. */
const canvas = document.querySelector('canvas'), g = canvas.getContext('2d');
const paper='#fdf9e9', ink='#23241f', orange='#ee6019', green='#08765d', dark='#123937', white='#fffffe';
const clamp=x=>Math.min(1,Math.max(x,0)), out=(t,d=.48)=>1-(1-clamp(t/d))**4;
const pi=Math.PI, assets={};
let C,V,W,H,back,canCompare,swatch;
function group(x,y,z,alpha,draw,rot=0){
  g.save();g.translate(x,y);g.rotate(rot);g.scale(z,z);g.globalAlpha*=clamp(alpha);draw();g.restore();
}
function box(x,y,w,h,r,color,shadow=false){
  g.save();if(shadow){g.shadowBlur=36;g.shadowOffsetY=16;g.shadowColor='#50391032'}
  g.beginPath();g.roundRect(x-w/2,y-h/2,w,h,r);g.fillStyle=color;g.fill();g.restore();
}
function text(s,x,y,size,color=ink,align='center',width=W){
  g.font='bold '+size+'px "Microsoft YaHei","Noto Sans SC",sans-serif';
  g.textAlign=align;g.textBaseline='middle';g.fillStyle=color;g.fillText(s,x,y,width);
}
function pill(s,x,y,bg=ink,sz=34){
  const w=s.length*sz+sz*1.72;box(x,y,w,sz*1.75,sz,bg);text(s,x,y-2,sz,white,'center',w-sz*.85);
}
function line(x,y,w,p,col=orange){
  if(p<=0)return;
  group(x,y,1,1,()=>{
    g.beginPath();g.rect(-5,-25,(w+10)*p,40);g.clip();
    g.beginPath();g.moveTo(0,0);g.bezierCurveTo(w*.16,-15,w*.8,-17,w,-7);
    g.quadraticCurveTo(w*.63,-10,10,3);g.fillStyle=col;g.fill();
  });
}
function crop(img,x,y,w,h,r){
  g.save();g.beginPath();g.roundRect(x-w/2,y-h/2,w,h,r);g.clip();
  let q=Math.max(w/img.width,h/img.height);
  g.drawImage(img,x-img.width*q/2,y-img.height*q/2,img.width*q,img.height*q);g.restore();
}
function bg(){
  back=document.createElement('canvas');back.width=W;back.height=H;
  const c=back.getContext('2d'), fill=c.createRadialGradient(W*.49,H*.42,0,W*.5,H*.5,1150);
  fill.addColorStop(0,'#fffefa');fill.addColorStop(1,paper);c.fillStyle=fill;c.fillRect(0,0,W,H);
  let seed=19;const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
  c.fillStyle='#6744150a';for(let i=0;i<72000;i++)c.fillRect(rand()*W,rand()*H,1.5,1.5);
}
function badge(i,u){
  const x=V?84:134,y=V?190:107;
  for(let n=0;n<9;n++){
    g.globalAlpha=[.4,.96,.8,.68,.83,.48,1,.56,.85][n];
    box(x+n%3*17,y+Math.floor(n/3)*17,15,15,2,orange);
  }
  g.globalAlpha=1;text(C.chapters[i],x+62,y+16,37,'#824321','left');
  if(i===0)return;
  if(C.example)text(C.example,V?975:1780,V?1770:974,V?31:27,'#886649','right');
  let p=out(u),wide=V?630:1230;
  const sx=V?81:960,sy=V?322:227;
  group(sx+46*(1-p),sy,1,.4+.6*p,()=>{
    text(C.headlines[i],0,0,V?80:86,ink,V?'left':'center',wide);
    line(V?2:-154,69,308,out(u-.17,.63));
  });
}
function mosaic(x,y,width,h){
  if(assets.masked){crop(assets.masked,x,y,width,h,17);return}
  const shades=['#92e681','#9eec78','#82da81','#486a7d','#41617e','#699f87'];
  g.save();g.beginPath();g.roundRect(x-width/2,y-h/2,width,h,18);g.clip();
  for(let r=0;r<5;r++)for(let j=0;j<21;j++){
    const n=['000000000000000000000','012431343114230441320','023005302431030510320','014340243003312041200','000000000000000000000'][r][j];
    box(x+width*((j+.5)/21-.5),y+h*((r+.5)/5-.5),width/21+1,h/5+1,0,shades[n]);
  }
  g.restore();
}
function digits(str,x,y,w,h,u,reveal=false){
  const gap=8,step=w/str.length;
  [...str].forEach((d,j)=>{
    let p=out(u-j*.065,.33),ok=canCompare&&d!=='?'&&d===C.truth[j], hit=ok&&reveal;
    group(x+(j+.5-str.length/2)*step,y+34*(1-p),.87+.13*p,p,()=>{
      box(0,0,step-gap,h,10,hit?'#a5efd0':d==='?'?'#294b50':'#ffcf89');
      text(d,0,-2,h*.65,d==='?'?'#b4c7cb':dark,'center',step-gap-6);
    });
  });
}
function hook(u){
  const x=V?540:538,y=V?1018:483,p=out(u);
  group(x,y+30*(1-p),V?1.07:.98,.74+.26*p,()=>{
    box(0,0,798,522,30,white,true);
    for(let j=0;j<3;j++)box(-350+26*j,-210,16,16,9,['#ee7861','#fbc264','#69b674'][j]);
    text(C.source,0,-207,35);
    box(0,24,756,366,19,'#f0f1ed');mosaic(0,-22,675,158);
    text(C.labels[0],0,130,37,'#575950');
    const q=out(u-.6,1.9);
    group(-235+464*q,28+q*18,1,1,()=>{
      box(0,0,247,247,124,white,true);box(0,0,235,235,118,orange);
      g.beginPath();g.arc(0,0,112,0,pi*2);g.clip();
      mosaic(470-q*928,-66,1350,316);
    });
  },-.032);
  group(V?80:1015,V?398:437,1,1,()=>{
    text(C.headlines[0],0,0,121,ink,'left',818);
    let q=out(u-.55,.6);
    group(0,166+40*(1-q),1,q,()=>text(C.question,0,0,108,orange,'left',813));
    line(8,264,610,out(u-1,.7));
  });
}
function lab(u){
  let p=out(u-.4,.6),q=out(u-2.7,.55);
  const a=V?[532,698]:[518,575],b=V?[532,1210]:[1410,575];
  group(...a,V?.79:1,1,()=>{
    box(0,0,526,526,22,white,true);
    for(let j=0;j<11;j++)for(let i=0;i<11;i++){
      const hue=(i===5&&j===5)?swatch:(j>7?'#f1b3c6':'#b5c4e6');
      box((i-5)*45,(j-5)*45,43.5,43.5,2,hue);
    }
    g.strokeStyle=orange;g.lineWidth=6;let size=94-p*38;g.strokeRect(-size/2,-size/2,size,size);
    pill(C.labels[1],0,228);
  });
  group((a[0]+b[0])/2,(a[1]+b[1])/2,1,p,()=>text('⟶',0,-4,V?72:130,orange),V?pi/2:0);
  group(...b,(V?.79:1)*(.8+.2*q),.68+.32*q,()=>{
    box(0,0,526,526,22,white,true);box(0,0,494,494,13,swatch);
    text(C.labels[2],0,-37,42,white);text('RGB  '+C.rgb.join('  '),0,36,48,white);
  });
}
function report(u,i){
  const pair=i===3&&canCompare,orig=out(u-1.15,.66), w=V?900:1510, y=V?742:545;
  const x=V?532:960, q=pair?orig:0;
  group(x,y-(V?42:103)*q,1-.048*q,1,()=>{
    box(0,0,w,V?452:300,27,dark,true);
    if(V){
      pill(C.labels[3],0,-162,green);mosaic(0,-51,558,129);
      digits(C.report,0,111,664,116,i===3?u+1:u-1.2);
    }else{
      pill(C.labels[3],-553,-56,green);mosaic(91,-61,617,132);
      digits(C.report,0,76,764,97,i===3?u+1:u-1.2);
    }
  });
  if(!pair){pill(i===3?C.privateFallback[1]:C.source,x,V?1134:801,ink,40);return}
  group(x,V?1174:738,.95+.05*orig,orig,()=>{
    box(0,0,w*.95,V?348:200,25,white,true);
    pill(C.labels[4],V?0:-545,V?-105:0,green);
    const cx=V?0:85,cy=V?35:0;
    if(assets.original)crop(assets.original,cx,cy,677,152,14);
    else box(cx,cy,677,142,16,'#92e681');
    [...C.truth].forEach((d,j)=>{
      const center=C.originalCenters?.[j];
      if(assets.original && !(Number.isFinite(center)&&center>=0&&center<=1))return;
      const dx=cx+(assets.original?(center-.5)*677:(j+.5-C.truth.length/2)*570/C.truth.length);
      if(!assets.original)text(d,dx,cy-5,78,'#3c6577');
      const cue=C.hitTimes?.[j];
      if(C.report[j]===d&&d!=='?'&&Number.isFinite(cue))line(dx-35,cy+52,70,out(u-cue,.36),green);
    });
  });
}
function summary(u){
  const x=V?532:960;
  group(x,V?808:535,1,1,()=>{
    box(0,0,V?902:1150,346,28,dark,true);
    text(C.labels[5],0,-94,41,white);
    digits(C.report,0,52,V?774:906,148,u+1.7,true);
  });
  const p=out(u-.47,.62);
  group(x,V?1198:808,.94+.06*p,p,()=>{
    text(C.conclusion,0,0,88,green);line(-254,76,508,out(u-.82,.6),green);
    if(V)pill(C.takeaway,0,172,ink);
  });
}
function presenter(t){
  for(const [a,b] of C.presenterWindows){
    if(t<C.cuts[2]||t<a||t>=b)continue;
    const v=Math.min(out(t-a,.31),out(b-t,.31));
    group(V?854:1689,(V?283:220)+30*(1-v),(V?.826:1)*(.9+.1*v),v,()=>{
      box(0,0,310,310,155,white,true);
      if(assets.presenter){crop(assets.presenter,0,0,294,294,147);return}
      g.beginPath();g.arc(0,0,147,0,pi*2);g.clip();box(0,0,295,295,0,dark);
      box(0,-37,112,112,56,'#f8ca96');box(0,131,227,211,98,'#7cceb5');
      pill('示意',0,85,ink,31);
    });
  }
}
function sweep(t){
  for(const a of C.cuts.slice(1)){
    const q=(t-a+.15)/.35;if(q<=0||q>=1)continue;
    for(let j=0;j<Math.ceil(H/96);j++)for(let i=0;i<Math.ceil(W/96);i++){
      let p=clamp(1-Math.abs((q*1.47-(V?j:i)/26-(V?i:j)/72-((i*11+j*21)%13)/68-.16)*5.5));
      if(p)box(i*96+48*p,j*96+48*p,97*p,97*p,3,['#fa9c51','#ffcfa2','#fff8e5','#fff8e5','#ffd5a5'][(i+j*11)%5]);
    }
  }
}
function renderAt(t){
  t=Math.floor(t*C.fps+.0001)/C.fps;
  g.drawImage(back,0,0);
  const i=Math.max(0,C.cuts.filter(a=>a<=t).length-1), u=t-C.cuts[i];
  badge(i,u); [hook,lab,report,report,summary][i](u,i);
  presenter(t);sweep(t);
  const cap=C.captions.find(([a,b])=>a<=t&&t<b);
  if(cap){
    const [a,,s]=cap,x=V?524:960,y=(V?1567:981)+2*(1-out(t-a,.105));
    const fs=V?Math.min(50,Math.floor(842/s.length)):39;
    g.font='bold '+fs+'px "Microsoft YaHei","Noto Sans SC",sans-serif';
    const w=Math.min(V?842:1600,g.measureText(s).width)+(V?77:116);
    box(x,y,w,V?105:84,V?17:13,'#fffef8',true);text(s,x,y-2,fs,ink,'center',w-60);
  }
}
async function init(){
  const url=new URL(new URLSearchParams(location.search).get('content')||'example/content.json',location.href);
  C=await (await fetch(url)).json();
  canCompare=C.showOriginal===true&&!!C.truth;
  if(!canCompare){
    const [title,hidden,disclaimer,result,takeaway]=C.privateFallback;
    C.truth=''; C.slots.original=''; C.headlines[3]=title; C.headlines[4]=hidden;
    C.labels[5]=disclaimer; C.conclusion=result; C.takeaway=takeaway;
    C.captions=C.captions.filter(([a])=>a<C.cuts[3]).map(([a,b,s])=>[a,Math.min(b,C.cuts[3]),s]);
    C.captions.push([C.cuts[3],C.cuts[4],hidden],[C.cuts[4],C.duration,disclaimer]);
  }
  swatch='rgb('+C.rgb.join(',')+')';
  if((canCompare&&C.report.length!==C.truth.length)||C.captions.some(row=>row[2].length>18))throw Error('核对位数或单行字幕长度');
  W=C.width;H=C.height;V=H>W;canvas.width=W;canvas.height=H;
  for(const [key,path] of Object.entries(C.slots)){
    if(!path)continue;
    const img=new Image();img.src=new URL(path,url).href;await img.decode();assets[key]=img;
  }
  await document.fonts.ready;bg();renderAt(0);
  window.renderAt=window.seek=renderAt;window.sceneInfo={duration:C.duration};window.ready=true;
  let play=false,elapsed=0,origin=0;
  const audio=C.audio?new Audio(new URL(C.audio,url)):null;
  function tick(now){
    if(!play)return;
    elapsed=audio?audio.currentTime:(now-origin)/1000;
    if(elapsed>=C.duration||audio?.ended){play=false;elapsed=0;return}
    renderAt(elapsed);requestAnimationFrame(tick);
  }
  canvas.onclick=()=>{
    play=!play;
    if(!play){audio?.pause();return}
    origin=performance.now()-elapsed*1000;
    if(audio){audio.currentTime=elapsed;audio.play()}
    requestAnimationFrame(tick);
  };
  canvas.onkeydown=e=>{if(e.key===' ')canvas.click()};
}
init();
