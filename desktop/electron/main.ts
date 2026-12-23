import {app,BrowserWindow,ipcMain,dialog} from 'electron';
import {spawn,ChildProcessWithoutNullStreams} from 'node:child_process';
import {createInterface} from 'node:readline';
import {join,resolve} from 'node:path';
import {existsSync} from 'node:fs';

let child:ChildProcessWithoutNullStreams|undefined;
let window:BrowserWindow|null=null;
let sequence=0, closing=false, stopped=false;
const pending=new Map<number,{resolve:(v:unknown)=>void,reject:(e:Error)=>void,timer:ReturnType<typeof setTimeout>}>();
function rejectAll(error:Error){for(const p of pending.values()){clearTimeout(p.timer);p.reject(error)}pending.clear()}
function start(){
  const root=resolve(__dirname,'../..');
  const venv=join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
  const packaged=join(process.resourcesPath,'backend',process.platform==='win32'?'souls-backend.exe':'souls-backend');
  const executable=app.isPackaged?packaged:process.env.SOULS_PYTHON||(existsSync(venv)?venv:process.platform==='win32'?'python':'python3');
  child=spawn(executable,app.isPackaged?[]:['-u','-m','soulseek_tui.desktop_rpc'],{cwd:app.isPackaged?app.getPath('userData'):root,windowsHide:true,stdio:'pipe',env:{...process.env,PYTHONUNBUFFERED:'1'}});
  const proc=child;
  createInterface({input:proc.stdout}).on('line',line=>{
    try{const msg=JSON.parse(line);const p=pending.get(msg.id);if(!p)return;pending.delete(msg.id);clearTimeout(p.timer);if(msg.error)p.reject(new Error(msg.error));else p.resolve(msg.result)}catch{console.error('Invalid backend response')}
  });
  proc.stderr.on('data',data=>console.error(String(data)));
  proc.on('error',e=>{rejectAll(e);if(child===proc)child=undefined});
  proc.on('exit',()=>{rejectAll(new Error('Python backend stopped'));if(child===proc)child=undefined});
  proc.stdin.on('error',rejectAll);
}
function rpc(method:string,params:unknown={}):Promise<unknown>{
  return new Promise((resolve,reject)=>{
    if(!child){reject(new Error('Backend unavailable; restart Souls'));return}
    const id=++sequence;
    const timer=setTimeout(()=>{pending.delete(id);reject(new Error('Backend request timed out'))},60000);
    pending.set(id,{resolve,reject,timer});
    child.stdin.write(JSON.stringify({id,method,params})+'\n');
  });
}
const allowed=new Set(['settings','connect','search','stop_search','results','transfers','download','cancel','retry']);
if(!app.requestSingleInstanceLock()){app.quit()}else{
  app.on('second-instance',()=>window?.focus());
  app.whenReady().then(()=>{
    start();
    window=new BrowserWindow({width:1180,height:800,minWidth:760,minHeight:560,title:'Souls',backgroundColor:'#181a1d',webPreferences:{preload:join(__dirname,'preload.js'),contextIsolation:true,nodeIntegration:false,sandbox:true}});
    window.webContents.setWindowOpenHandler(()=>({action:'deny'}));
    window.webContents.on('will-navigate',e=>e.preventDefault());
    window.loadFile(join(__dirname,'../dist/index.html'));
    ipcMain.handle('souls:rpc',(event,method:string,params:unknown)=>{
      if(event.sender!==window?.webContents||event.senderFrame!==event.sender.mainFrame||!allowed.has(method)||closing)throw new Error('Forbidden request');
      return rpc(method,params);
    });
    ipcMain.handle('souls:directory',async event=>{
      if(!window||event.sender!==window.webContents||event.senderFrame!==event.sender.mainFrame)throw new Error('Forbidden request');
      const result=await dialog.showOpenDialog(window,{properties:['openDirectory','createDirectory']});
      return result.canceled?null:result.filePaths[0];
    });
  });
  app.on('window-all-closed',()=>app.quit());
  app.on('before-quit',e=>{
    if(stopped)return;
    e.preventDefault();if(closing)return;closing=true;
    const timeout=setTimeout(()=>{child?.kill();stopped=true;app.quit()},10000);
    rpc('shutdown').catch(()=>{}).finally(()=>{clearTimeout(timeout);child?.stdin.end();stopped=true;app.quit()});
  });
}
