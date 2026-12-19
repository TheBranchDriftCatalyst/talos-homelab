// Rebuild with node build.cjs. Uses only Node built-ins and the zip command.
const fs = require('node:fs')
const path = require('node:path')
const os = require('node:os')
const {execFileSync} = require('node:child_process')
const {crc32,deflateSync} = require('node:zlib')
const {projects,pixels16} = require('./pixel-studies.js')
const tmp = fs.mkdtempSync(path.join(os.tmpdir(),'tablab-'))
function uint(n){
  const b = Buffer.alloc(4)
  b.writeUInt32BE(n)
  return b
}
function chunk(type,data){
  const body = Buffer.concat([Buffer.from(type),data])
  return Buffer.concat([uint(data.length),body,uint(crc32(body))])
}
function png(colors,size){
  const row = size*4+1, bytes = Buffer.alloc(size*row)
  for(let y=0;y<size;y++) for(let x=0;x<size;x++){
    const col=colors[Math.floor(y*16/size)*16+Math.floor(x*16/size)]
    if(col) bytes.write(col.slice(1)+'ff',y*row+1+x*4,'hex')
  }
  const header=Buffer.concat([uint(size),uint(size),Buffer.from([8,6,0,0,0])])
  return Buffer.concat([Buffer.from('89504e470d0a1a0a','hex'),chunk('IHDR',header),chunk('IDAT',deflateSync(bytes)),chunk('IEND',Buffer.alloc(0))])
}
function ico(images){
  const head=Buffer.alloc(6+16*images.length)
  head.writeUInt16LE(1,2)
  head.writeUInt16LE(images.length,4)
  let offset=head.length
  images.forEach((image,i)=>{
    const start=6+i*16
    head[start]=head[start+1]=image.readUInt32BE(16)
    head.writeUInt16LE(1,start+4)
    head.writeUInt16LE(32,start+6)
    head.writeUInt32LE(image.length,start+8)
    head.writeUInt32LE(offset,start+12)
    offset+=image.length
  })
  return Buffer.concat([head,...images])
}
const files=[]
try {
  for(const r of projects){
    if(!/^\d+$/.test(r.id)) throw Error('Expected numeric ID')
    const dir=r.id+'-'+r.name.toLowerCase().replace(/[^a-z0-9]+/g,'-')
    r.pixels.forEach((grid,j)=>{
      const variant=dir+'/'+String.fromCharCode(65+j)
      fs.mkdirSync(path.join(tmp,variant),{recursive:true})
      const colors=pixels16(grid)
      const write=(name,b)=>{
        const f=variant+'/'+name
        fs.writeFileSync(path.join(tmp,f),b,{flag:'wx'})
        fs.utimesSync(path.join(tmp,f),new Date('2026-01-01T00:00:00'),new Date('2026-01-01T00:00:00'))
        files.push(f)
      }
      const images=[16,32].map(n=>{
        const b=png(colors,n)
        write('favicon-'+n+'.png',b)
        return b
      })
      write('favicon.ico',ico(images))
    })
  }
  execFileSync('zip',['-Xq','icons.zip',...files],{cwd:tmp,env:{...process.env,TZ:'UTC'}})
  fs.copyFileSync(path.join(tmp,'icons.zip'),path.join(__dirname,'icons.zip'))
  console.log(files.length+' files built')
} finally {
  fs.rmSync(tmp,{recursive:true,force:true})
}
