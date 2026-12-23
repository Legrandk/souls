import {contextBridge,ipcRenderer} from 'electron';
contextBridge.exposeInMainWorld('souls',{
  request:(method:string,params:unknown={})=>ipcRenderer.invoke('souls:rpc',method,params),
  directory:()=>ipcRenderer.invoke('souls:directory')
});