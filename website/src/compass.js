// Revolve a machined cross-section around Z. The face and needle turn independently.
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
    uniform float t;
    varying vec3 local, n, point;
    varying float material;
    mat2 rot(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
    void main(){
      local=position; material=metal;
      vec3 v=position, s=normal;
      mat2 spin=rot(-.12-2.85*t+(metal>3.5?4.8*t:0.));
      mat2 tilt=rot(.47-.55*t), yaw=rot(-.30+.54*t);
      v.xy=spin*v.xy; s.xy=spin*s.xy;
      v.yz=tilt*v.yz; s.yz=tilt*s.yz;
      v.xz=yaw*v.xz; s.xz=yaw*s.xz;
      n=s; point=v;
      gl_Position=vec4(v.xy*.88,-v.z*.5,1.-v.z*.22);
    }`);
  shader(gl.FRAGMENT_SHADER, `
    precision highp float;
    varying vec3 local,n,point;
    varying float material;
    uniform sampler2D face;
    float noise(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
    void main(){
      float r=length(local.xy), a=atan(local.y,local.x);
      vec3 N=normalize(n), V=normalize(vec3(0.,0.,4.5)-point);
      vec3 R=reflect(-V,N);
      float rings=noise(vec2(floor(r*670.),1.));
      float sheen=pow(abs(cos(a+.64+point.y*.26)),14.)+.5*pow(abs(cos(a-1.08)),24.);
      float stripe=pow(abs(sin(R.x*4.+R.z*2.)),12.);
      float light=.55+.45*dot(N,normalize(vec3(-.6,.65,1.)));
      float grain=noise(floor(local.xy*620.));
      vec3 base=vec3(.113,.102,.098);
      if(material>1.5)base=vec3(.30,.26,.23);
      if(material>2.5)base=vec3(.72,.33,.105);
      vec3 c=base*(light*(.6+.58*rings+.22*grain)+sheen*(.42+rings)+stripe*.62);
      if(abs(n.z)<.71 && r>.97)c*=.52+.48*sin(195.*a);
      c+=vec3(.95,.44,.17)*pow(1.-max(0.,dot(N,V)),3.)*.72;
      if(material<.5){
        vec4 mark=texture2D(face,vec2(.5)+local.xy*vec2(.5,-.5));
        c=mix(c*.58,mark.rgb,mark.a);
      }
      if(material>3.5){
        vec4 star=texture2D(face,vec2(.5)+local.xy*vec2(.5,-.5));
        if(star.a<.12)discard;
        c=star.rgb*(.9+.3*sheen);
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
    const step=Math.PI*2/256;
    for(let i=0;i<256;i++){
      const a=i*step,b=a+step;
      vertex(a,r,z);vertex(a,end,h);vertex(b,r,z);
      vertex(b,r,z);vertex(a,end,h);vertex(b,end,h);
    }
  }
  // Hub, copper inlays, recessed scale, beveled rim and fluted barrel.
  const profile=[[0,.12],[.50,.12,1],[.52,.107,2],[.53,.08,3],[.54,.02,1],
    [.56,.02,3],[.57,.045,2],[.90,.045,0],[.91,.068,3],[.93,.095,1],
    [.96,.095,2],[.98,.08,3],[1,.04,2],[1,-.14,2],[.985,-.16,3],
    [.985,-.23,1],[.96,-.26,2]];
  profile.slice(1).forEach(([r,z,k],i)=>ring(...profile[i].slice(0,2),r,z,k));
  ring(0,.134,.49,.134,4);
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
  ctx.drawImage(logo,-465,-465,930,930);
  ctx.font="500 68px Segoe UI, sans-serif";
  ctx.textAlign="center";
  for(let i=0;i<120;i++){
    ctx.save();
    ctx.rotate(i*Math.PI/60);
    ctx.fillStyle=i%10 ? "#bda995" : "#ffa247";
    if(i%10===0){ctx.shadowBlur=22;ctx.shadowColor="#ff6500";}
    ctx.fillRect(i%10?-2:-6,-744,i%10?4:12,i%10?36:116);
    ctx.restore();
  }
  for(const [text,angle] of [["Saved",-1.38],["Applied",0],["Interview",1.38],["Offer",Math.PI]]){
    ctx.save();ctx.rotate(angle);ctx.fillStyle="#f6e5d1";
    if(text==='Offer'){ctx.rotate(Math.PI);ctx.fillText(text,0,855);}
    else ctx.fillText(text,0,-799);ctx.restore();
  }
  gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,map);
  gl.generateMipmap(gl.TEXTURE_2D);
  gl.enable(gl.DEPTH_TEST);
  const time=gl.getUniformLocation(program,"t");
  let previous=-1;
  return progress=>{
    const size=Math.round(canvas.clientWidth*Math.min(devicePixelRatio,1.65));
    if(size===canvas.width && progress===previous)return;
    previous=progress;
    if(size!==canvas.width)canvas.width=canvas.height=size;
    gl.viewport(0,0,size,size);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.uniform1f(time,progress);
    gl.drawArrays(gl.TRIANGLES,0,vertices.length/7);
  };
}
