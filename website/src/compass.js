// Revolve a machined cross-section around Z. The face and needle turn independently.
function createCompass(canvas) {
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
      mat2 spin=rot(-.12-2.85*t+(metal==4.?4.8*t:0.));
      mat2 tilt=rot(-.50+.59*t), yaw=rot(-.21+.38*t);
      v.xy=spin*v.xy; s.xy=spin*s.xy;
      v.yz=tilt*v.yz; s.yz=tilt*s.yz;
      v.xz=yaw*v.xz; s.xz=yaw*s.xz;
      n=s; point=v;
      gl_Position=vec4(v.xy*.855,-v.z*.5,1.-v.z*.22);
    }`);
  shader(gl.FRAGMENT_SHADER, `
    precision highp float;
    varying vec3 local,n,point;
    varying float material;
    uniform sampler2D face;
    uniform float resolution;
    float lobe(float x, float width) {
      return exp(-x*x*width);
    }
    void main(){
      float r=length(local.xy), a=atan(local.y,local.x);
      vec3 N=normalize(n), V=normalize(vec3(0.,0.,4.5)-point);
      vec3 R=reflect(-V,N);
      // The reflection follows the world lights while the radial brushing
      // follows the lathe. Fade fine grooves before they alias on small screens.
      float angle=atan(point.y,point.x)+.22*point.y;
      float brush=.982+.018*sin(r*450.)+
        smoothstep(800.,1650.,resolution)*(.026*sin(r*1330.)+.017*sin(r*1910.));
      float key=lobe(sin(angle+.69),11.);
      float rim=lobe(sin(angle-1.08),28.);
      float softbox=lobe(R.x+.19*R.y+.28,32.)+.6*lobe(R.x-.77,52.);
      vec3 warm=vec3(1.,.58,.26), white=vec3(1.,.94,.83);
      float depth=clamp(.65+.45*N.z+.26*N.y,0.,1.);
      vec3 c=vec3(.078,.073,.071)+white*(.055*softbox+.13*key+.046*rim);
      if(material>1.5 && material<3.5){
        c=vec3(.09,.074,.065)+white*(.49*key+.28*rim+.37*softbox)+warm*.08;
        if(material>2.5) c=warm*(.34+.63*softbox+.68*key+.27*rim)+white*.24*key;
      }
      if(material>4.5){
        float flute=.5+.5*sin(172.*a+local.z*8.);
        float sparkle=pow(flute,5.)*smoothstep(470.,1050.,resolution);
        c=vec3(.062,.047,.039)+(.16*flute+.72*sparkle)*(.22+key+softbox+rim)*warm;
      }
      c*=brush*depth;
      if(material<.5){
        vec4 mark=texture2D(face,vec2(.5)+local.xy*vec2(.5,-.5));
        float ao=smoothstep(.566,.64,r)*(1.-smoothstep(.866,.907,r));
        c=mix(c*.62*ao,mark.rgb,mark.a);
      }else if(material>3.5 && material<4.5){
        vec4 star=texture2D(face,vec2(.5)+local.xy*vec2(.5,-.5));
        vec3 hub=vec3(.075,.067,.062)+white*(.22*key+.086*rim+.044*softbox)
          +warm*(.08*rim+.085*pow(key,5.));
        hub*=brush*brush*(1.-.66*smoothstep(.46,.492,r));
        c=mix(hub,star.rgb*(.96+.12*key),star.a);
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
    [.517,.126,3],[.517,.048,1],[.527,.032,1],[.55,.032,3],[.56,.04,2],
    [.568,.063,1],[.904,.063,0],[.912,.088,1],[.918,.102,3],
    [.929,.105,2],[.934,.098,1],[.961,.098,1],[.974,.094,2],
    [.992,.075,2],[1,.055,1],[1,.042,3],[1,-.148,5],[.994,-.161,2],
    [.98,-.172,3],[.98,-.187,1],[.986,-.193,2],[.986,-.23,1],[.96,-.26,2]];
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
  // Vector inlay instead of upscaling the small header icon.
  const emblem = new Path2D("M-402 45 Q-102 21 -70 -310 Q-48 -152 -26 -135 L380 -335 L-90 2 L-260 36 L-98 23 L266 -220 L65 -19 Q98 22 306 45 Q-18 65 -70 343 Q-110 75 -402 45 Z M160 -47 l34 -44 36 44 -36 38 Z");
  const copper = ctx.createLinearGradient(-165,-230,90,246);
  for(const [at,color] of [[0,"#ff690b"],[.37,"#ffb334"],[.57,"#ffde72"],[.76,"#ff8b17"],[1,"#e84d04"]])
    copper.addColorStop(at,color);
  ctx.save();
  ctx.shadowBlur=18; ctx.shadowOffsetY=9; ctx.shadowColor="#000";
  ctx.fillStyle=copper;
  ctx.fill(emblem);
  ctx.restore();
  ctx.font="500 68px Segoe UI, sans-serif";
  ctx.textAlign="center";
  for(let i=0;i<120;i++){
    ctx.save();
    ctx.rotate(i*Math.PI/60);
    ctx.fillStyle=i%10 ? "#bda995" : "#ffa247";
    if(i%10===0){ctx.shadowBlur=34;ctx.shadowColor="#ff6500";}
    ctx.beginPath();
    ctx.roundRect(i%10?-2:-8,-747,i%10?4:16,i%10?34:116,3);
    ctx.fill();
    ctx.restore();
  }
  for(const [text,angle] of [["Saved",-1.38],["Applied",0],["Interview",1.38],["Offer",Math.PI]]){
    ctx.save();ctx.rotate(angle);ctx.fillStyle="#f6e5d1";
    if(text==='Offer'){ctx.rotate(Math.PI);ctx.fillText(text,0,855);}
    else ctx.fillText(text,0,-799);ctx.restore();
  }
  gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,map);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  gl.generateMipmap(gl.TEXTURE_2D);
  gl.enable(gl.DEPTH_TEST);
  const time=gl.getUniformLocation(program,"t");
  const resolution=gl.getUniformLocation(program,"resolution");
  const limit=Math.min(gl.getParameter(gl.MAX_RENDERBUFFER_SIZE),2240);
  let previous=-1;
  return progress=>{
    const size=Math.min(limit, Math.round(canvas.clientWidth*Math.min(3,Math.max(2,devicePixelRatio*1.35))));
    if(size===canvas.width && progress===previous)return;
    previous=progress;
    if(size!==canvas.width)canvas.width=canvas.height=size;
    gl.viewport(0,0,size,size);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.uniform1f(resolution,size);
    gl.uniform1f(time,progress);
    gl.drawArrays(gl.TRIANGLES,0,vertices.length/7);
  };
}
