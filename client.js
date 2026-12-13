import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import path from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';

export async function session(prefix, run) {
  const client = new Client({name:'local-check',version:'1.0.0'});
  const transport = new StdioClientTransport({
    command:process.execPath, args:[path.join(import.meta.dirname,'server.js')], env:process.env
  });
  try {
    await client.connect(transport);
    async function call(name, args = {}) {
      const reply = await client.callTool({name:prefix + '_' + name, arguments:args});
      if (reply.isError) throw Error(reply.content[0].text);
      return JSON.parse(reply.content[0].text);
    }
    async function execute(name, args) {
      const {id,dir} = await call(name, args);
      console.log(name, dir);
      const seconds = name==='vof_tank' ? 820000 : name==='vof' ? 4200 : 300;
      for (let i = 0; i < seconds; i++) {
        await sleep(1000);
        const job = await call('job',{id});
        if (job.state === 'running') continue;
        if (job.state !== 'completed') throw Error(JSON.stringify(job,null,2));
        console.log(job.result);
        return job;
      }
      throw Error('Still waiting for job ' + id + '. Inspect the job before retrying.');
    }
    return await run({call,execute,client});
  } finally { await client.close(); }
}
