const assert = require('node:assert/strict');
const {randomUUID} = require('node:crypto');
const {spawnSync} = require('node:child_process');
const path = require('node:path');
const db = new URL(process.env.DATABASE_URL);
assert.equal(db.host,'127.0.0.1:15432');
assert.equal(db.pathname,'/ekos_release');
assert.equal(process.env.BULLMQ_REDIS_URL,'redis://127.0.0.1:16379/3');
assert.equal(process.env.REDIS_URL,'redis://127.0.0.1:16379/0');
const request = require('supertest');
const {createServer} = require('../../apps/api/dist/server');
const {prisma} = require('../../apps/api/dist/config/database');
const {redisClient} = require('../../apps/api/dist/config/redis');
const {queueConnection} = require('../../apps/api/dist/config/queueConnection');
const {notificationQueue,enqueueNotificationDispatch} = require('../../apps/api/dist/jobs/queues/notificationQueue');
const {startNotificationWorker} = require('../../apps/api/dist/jobs/workers/notificationWorker');
const {QueueEvents} = require('bullmq');

async function check(){
  await redisClient.connect();
  const app = createServer();
  const identities=[];
  for (const subject of ['oranges','apples']){
    const id=randomUUID();
    const credentials={email:id+'@example.invalid',password:randomUUID()+'Aa1'};
    await request(app).post('/api/auth/register').send({...credentials,organizationName:subject==='apples'?undefined:'Release '+id,firstName:'Test',lastName:'Owner'}).expect(201);
    const login=await request(app).post('/api/auth/login').send(credentials).expect(200);
    const cookie=login.headers['set-cookie'][0].split(';')[0];
    const refresh=await request(app).post('/api/auth/refresh').set('Cookie',cookie).expect(200);
    await request(app).post('/api/auth/refresh').set('Cookie',cookie).expect(401);
    const token=refresh.body.data.accessToken;
    if(subject==='apples'){
      const before=await request(app).get('/api/organizations').auth(token,{type:'bearer'}).expect(200);
      assert.equal(before.body.data.organizations.length,0);
      await request(app).post('/api/organizations').auth(token,{type:'bearer'}).send({name:'Release '+id}).expect(201);
    }
    const orgs=await request(app).get('/api/organizations').auth(token,{type:'bearer'}).expect(200);
    const org=orgs.body.data.organizations[0].organizationId;
    assert.ok(org);
    identities.push({org,token,subject});
  }
  await request(app).get('/api/organizations/'+identities[1].org).auth(identities[0].token,{type:'bearer'}).expect(404);
  console.log('PASS: real registration, login, rotation, replay rejection, organizations');
  const worker=startNotificationWorker();
  const events=new QueueEvents(notificationQueue.name,{connection:queueConnection});
  try {
    await events.waitUntilReady();
    const row=await prisma.notification.create({data:{organizationId:identities[0].org,channel:'IN_APP',body:'synthetic release test',metadata:{to:'local'}}});
    const job=await enqueueNotificationDispatch(row.id);
    await job.waitUntilFinished(events,30000);
    assert.equal((await prisma.notification.findUniqueOrThrow({where:{id:row.id}})).status,'SENT');
    console.log('PASS: Redis + BullMQ dispatch and PostgreSQL SENT');
  } finally {await events.close();await worker.close()}
  if(process.argv.includes('--pipeline')){
    const result=spawnSync(process.env.TEST_PYTHON||'python',[path.resolve(__dirname,'pipeline.py')],{input:JSON.stringify(identities),stdio:['pipe','inherit','inherit'],cwd:path.resolve(__dirname,'../../apps/ai'),timeout:300000});
    assert.equal(result.status,0);
  }
}
check().then(()=>process.exit(0)).catch(e=>{console.error(e.message.slice(0,220));process.exit(1)});
