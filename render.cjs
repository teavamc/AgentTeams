const fs = require('fs');
const path = require('path');
const load = require('module').createRequire(path.resolve('package.json'));
const esbuild = load('esbuild');
const postcss = load('postcss');
const tailwind = load('@tailwindcss/postcss');
const cp = require('child_process');
const dir = path.resolve('src/components/dashboard/sections');
const entry = `
import {createRoot} from 'react-dom/client';
import {QueryClient, QueryClientProvider} from '@tanstack/react-query';
import {TaskDetailPage} from './task-detail-page';
import {useAgentTeamsStore} from '@/lib/agentteams-store';
useAgentTeamsStore.setState({userLevel:3});
const task={runId:"install-deps",teamId:"web",title:"安装项目依赖",assignedTo:"dev",source:"api",status:"blocked",dependsOn:[],roomId:"",createdAt:1,outcome:null,spec:"运行 npm ci，安装前端依赖并检查构建结果。"};
createRoot(document.getElementById('root')).render(<QueryClientProvider client={new QueryClient()}><TaskDetailPage task={task} tasks={[task]} teamName="Web 团队" onClose={()=>{}}/></QueryClientProvider>);
`;
async function run(){
 const from=path.resolve('src/app/globals.css');
 const {css}=await postcss([tailwind()]).process(fs.readFileSync(from,'utf8'),{from});
 fs.writeFileSync('../screen.css',css);
 for (const version of ['before','after']){
  await esbuild.build({stdin:{contents:entry,resolveDir:dir,loader:'tsx'},outfile:'../'+version+'.js',bundle:true,jsx:'automatic',define:{'process.env.NODE_ENV':'"production"', 'process.env':'{}'},alias:{'@':path.resolve('src')},
   plugins:version==='after'?[]:[{name:'base',setup(build){
    build.onLoad({filter:/task-detail-page\.tsx$/},args=>({contents:cp.execFileSync('git',['show','7fd7e7f:src/components/dashboard/sections/task-detail-page.tsx'],{encoding:'utf8'}),resolveDir:dir,loader:'tsx'}))
   }}]
  });
 }
}
run().catch(e=>{console.error(e);process.exitCode=1});
