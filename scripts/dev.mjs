import {spawn} from 'node:child_process';
const args=process.argv.slice(2);
function option(name,fallback){const i=args.indexOf(name);return i>=0?args[i+1]:fallback}
const child=spawn('python',['-m','uvicorn','app.main:app','--host',option('--host','127.0.0.1'),'--port',option('--port',process.env.PORT||'3000')],{stdio:'inherit',env:{...process.env,COOKIE_SECURE:'false',RUN_BOTS:'false'}});
for(const signal of ['SIGINT','SIGTERM'])process.on(signal,()=>child.kill(signal));
child.on('exit',code=>process.exit(code??0));
