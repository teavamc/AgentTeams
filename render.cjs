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
import { TooltipProvider } from '@/components/ui/tooltip';
const task={kind:'main',runId:'main',teamId:'alpha',title:'构建与测试',assignedTo:'leader',source:'api',status:'in_progress',dependsOn:[],roomId:'',createdAt:1,outcome:null};
createRoot(document.getElementById('root')).render(<QueryClientProvider client={new QueryClient()}><TooltipProvider><TaskDetailPage task={task} tasks={[task]} teamName="Alpha" onClose={()=>{}}/></TooltipProvider></QueryClientProvider>);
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
