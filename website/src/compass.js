// Revolve the original face and inlay together around Z before applying the scroll tilt.
function createCompass(canvas, logo) {
  const gl = canvas.getContext("webgl", {alpha:true, antialias:true});
  if (!gl) return null;
  const program = gl.createProgram();
  function shader(kind, source) {
    const unit = gl.createShader(kind);
    gl.shaderSource(unit, source);
    gl.compileShader(unit);
    if (!gl.getShaderParameter(unit, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(unit));
    gl.attachShader(program, unit);
  }
  shader(gl.VERTEX_SHADER, `
    attribute vec3 position, normal;
    attribute float metal;
    uniform float t, turn;
    varying vec3 local, n, point; varying vec2 radial;
    varying float material;
    mat2 rot(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
    void main(){
      local=position; material=metal;
      vec3 v=position, s=normal;
      mat2 spin=rot(-.12 + turn);
      mat2 tilt=rot(-.50+.59*t), yaw=rot(-.21+.38*t);
      v.xy=spin*v.xy; s.xy=spin*s.xy;
      v.yz=tilt*v.yz; s.yz=tilt*s.yz;
      v.xz=yaw*v.xz; s.xz=yaw*s.xz;
      n=s; point=v; radial=spin*position.xy;
      gl_Position=vec4(v.xy*.855,-v.z*.5,1.-v.z*.115);
    }`);
  shader(gl.FRAGMENT_SHADER, `
    precision highp float;
    varying vec3 local,n,point; varying vec2 radial;
    varying float material;
    uniform sampler2D face;
    uniform float resolution;
    float lobe(float x, float width) {
      return exp(-x*x*width);
    }
    float grain(vec2 p){
      vec3 q=fract(p.xyx*vec3(.1031,.1030,.0973));
      q+=dot(q,q.yzx+33.33);
      return fract((q.x+q.y)*q.z)-.5;
    }
    void main(){
      float r=length(local.xy), a=atan(local.y,local.x);
      vec3 N=normalize(n), V=normalize(vec3(0.,0.,8.7)-point);
      vec3 R=reflect(-V,N);
      vec2 d=radial/max(r,.0001);
      vec3 warm=vec3(1.,.51,.155), white=vec3(1.,.855,.765);
      float fine=smoothstep(520.,1600.,resolution);
      // Concentric lathe cuts with short, irregular breaks in the grain.
      float grit=grain(floor(local.xy*830.));
      float cuts=grain(vec2(floor(r*398.),1.));
      float brush=1.+.23*cuts+fine*(.45*grain(vec2(floor(r*805.),2.))
        +.28*grit+.08*sin(r*3190.+a*2.));
      float left=lobe(d.y-.36,12.)*max(-d.x,0.);
      float right=lobe(d.y+.54,28.)*max(d.x,0.);
      float edge=lobe(d.y-.58,24.)*max(d.x,0.)+lobe(d.y+.63,25.)*max(-d.x,0.);
      float copper=lobe(d.y-.24,9.)*max(-d.x,0.)+lobe(d.y+.06,17.)*max(d.x,0.);
      float strip=lobe(R.x-.75,70.)+lobe(R.x+.78,42.)+.5*lobe(R.y+.92,35.);
      float depth=clamp(.24+.66*N.z+.12*N.y,.09,1.);
      vec3 c=(vec3(.082,.069,.061)+white*(.19*strip+.12*edge)+warm*.24*copper)*depth;
      if(material>1.5 && material<3.5){
        float band=lobe(d.x-.04,26.)+.9*right+.58*edge;
        float polish=.38+.62*abs(N.z);
        c=(vec3(.086,.067,.059)+white*(.56*band+.33*strip)+warm*(.22*edge+.94*copper))*polish;
        if(material>2.5)c*=vec3(1.23,.73,.36);
      }
      if(material>4.5){
        // Cross-cut knurling. Two intersecting V cuts form four angled facets.
        vec2 uv=fract(a*111./6.2831853+vec2(1.,-1.)*local.z*14.)-.5;
        float peak=1.-2.*max(abs(uv.x),abs(uv.y));
        float facet=abs(uv.x)>abs(uv.y)?sign(uv.x):-sign(uv.y);
        float side=sign(uv.x+uv.y);
        float hot=lobe(d.x+.80,25.)+lobe(d.x-.73,13.)+.5*lobe(d.y,16.);
        float sparkle=smoothstep(.02,.19,peak)*(1.-smoothstep(.19,.62,peak));
        float light=hot*(.07+.44*peak+sparkle*(.3+.68*facet-.54*side*sign(d.x)));
        c=vec3(.048,.033,.026)+warm*max(0.,light)*smoothstep(-.23,-.145,local.z)
          +white*.14*peak*(.22+hot);
        brush=1.+.24*grit;
      }
      c*=brush;
      if(material<.5){
        vec4 mark=texture2D(face,vec2(.5)+local.xy*vec2(.5,-.5));
        float ao=smoothstep(.553,.644-.046*d.y,r)*(1.-.77*smoothstep(.878,.908,r));
        c=(vec3(.085,.069,.062)+white*(.29*edge+.19*right+.124*left+.037*strip)
          +warm*(.068*copper+.047*lobe(d.x+.18,185.)))*brush*ao;
        c=mix(c,mark.rgb,mark.a);
      }else if(material>3.5 && material<4.5){
        vec4 star=texture2D(face,vec2(.5)+local.xy*vec2(.5,-.5));
        float beam=d.y+.43*d.x;
        float highlight=.21*lobe(beam,10.)+.54*lobe(beam,73.);
        vec3 hub=vec3(.085,.069,.062)+white*(highlight*(.87-.17*d.x)+.046*edge+.033*strip);
        hub*=brush*(1.-.71*smoothstep(.468,.492,r));
        c=mix(hub,star.rgb,star.a);
      }
      gl_FragColor=vec4(c,1.);
    }`);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const vertices=[];
  function ring(r,z,end,h,kind){
    const len=Math.hypot(end-r,h-z);
    function vertex(angle, radius, height){
      const x=Math.cos(angle), y=Math.sin(angle);
      vertices.push(radius*x,radius*y,height,x*(z-h)/len,y*(z-h)/len,(end-r)/len,kind);
    }
    const step=Math.PI*2/512;
    for(let i=0;i<512;i++){
      const a=i*step,b=a+step;
      vertex(a,r,z);vertex(a,end,h);vertex(b,r,z);
      vertex(b,r,z);vertex(a,end,h);vertex(b,end,h);
    }
  }
  // Hub, copper inlays, recessed scale, beveled rim and fluted barrel.
  const profile=[[0,.149],[.49,.149,4],[.502,.146,2],[.514,.132,2],
    [.517,.126,3],[.517,.048,1],[.527,.032,1],[.55,.032,1],[.56,.04,1],
    [.568,.063,1],[.904,.063,0],[.912,.088,1],[.918,.102,3],
    [.929,.105,2],[.934,.098,1],[.961,.098,1],[.974,.094,2],
    [.992,.075,2],[1,.055,1],[1,.042,3],[1,-.208,5],[.994,-.221,2],
    [.98,-.232,3],[.98,-.247,1],[.986,-.253,2],[.986,-.28,1],[.96,-.30,2]];
  profile.slice(1).forEach(([r,z,k],i)=>ring(...profile[i].slice(0,2),r,z,k));

  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(vertices),gl.STATIC_DRAW);
  for (const [name,size,offset] of [["position",3,0],["normal",3,12],["metal",1,24]]) {
    const id=gl.getAttribLocation(program,name);
    gl.enableVertexAttribArray(id);
    gl.vertexAttribPointer(id,size,gl.FLOAT,false,28,offset);
  }
  const map=document.createElement("canvas");
  map.width=map.height=2048;
  const ctx=map.getContext("2d");
  ctx.translate(1024,1024);
  // The same approved, transparent image supplies the header and inlay.
  const extent = 724;
  const scale = extent / Math.max(logo.naturalWidth, logo.naturalHeight);
  const width = logo.naturalWidth * scale, height = logo.naturalHeight * scale;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(logo, -width/2, -height/2, width, height);
  ctx.font="500 102px Segoe UI, sans-serif";
  ctx.textAlign="center";
  for(let i=0;i<48;i++){
    ctx.save();
    ctx.rotate(i*Math.PI/24);
    ctx.fillStyle=i%12 ? "#ff9e22" : "#fff2ab";
    if(i%12===0){ctx.shadowBlur=45;ctx.shadowColor="#ff6500";}
    ctx.beginPath();
    ctx.roundRect(i%12?-3:-11,-730,i%12?6:22,i%12?44:100,5);
    ctx.fill(); if(i%12===0){ctx.shadowBlur=15;ctx.fill();ctx.fill();}
    ctx.restore();
  }
  for(const [text,angle] of [["Saved",-1.56],["Applied",0],["Interview",1.56],["Offer",Math.PI]]){
    const sign=text==="Offer"?-1:1;
    const radius=sign===1?769:842;
    ctx.save();
    ctx.rotate(angle+(sign===1?0:Math.PI)-sign*ctx.measureText(text).width/(2*radius));
    ctx.fillStyle="#efdbc4";
    ctx.shadowColor="#000";ctx.shadowOffsetY=3;ctx.shadowBlur=4;
    for(const letter of text){
      const half=sign*ctx.measureText(letter).width/(2*radius);
      ctx.rotate(half);
      ctx.fillText(letter,0,-radius*sign);
      ctx.rotate(half);
    }
    ctx.restore();
  }
  gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,map);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  gl.generateMipmap(gl.TEXTURE_2D);
  gl.enable(gl.DEPTH_TEST);
  const time=gl.getUniformLocation(program,"t");
  const resolution=gl.getUniformLocation(program,"resolution");
  const limit=Math.min(gl.getParameter(gl.MAX_RENDERBUFFER_SIZE),2240);
  const rotation=gl.getUniformLocation(program,"turn");
  const vertexCount=vertices.length/7;
  let previous=-1, previousAngle=-1;
  return (progress, angle=0)=>{
    const size=Math.min(limit, Math.round(canvas.clientWidth*Math.min(3,Math.max(2,devicePixelRatio*1.35))));
    if(size===canvas.width && progress===previous && angle===previousAngle)return;
    previous=progress; previousAngle=angle;
    if(size!==canvas.width)canvas.width=canvas.height=size;
    gl.viewport(0,0,size,size);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.uniform1f(resolution,size);
    gl.uniform1f(time,progress);
    gl.uniform1f(rotation,angle);
    gl.drawArrays(gl.TRIANGLES,0,vertexCount);
  };
}
