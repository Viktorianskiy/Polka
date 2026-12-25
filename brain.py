import os,threading,functools,zlib,time,re
from pathlib import Path
import numpy as np
from tokenizers import Tokenizer
import onnxruntime as ort
import core
lock=threading.Lock()
ROOT=Path(__file__).parent/'model'
@functools.lru_cache(maxsize=1)
def model():
    tok=Tokenizer.from_file(str(ROOT/'tokenizer.json'))
    tok.enable_truncation(max_length=320)
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=min(4,max(1,(os.cpu_count() or 2)//2))
    opts.inter_op_num_threads=1
    opts.add_session_config_entry('session.intra_op.allow_spinning','0')
    session=ort.InferenceSession(str(ROOT/'e5.onnx'),sess_options=opts,providers=['CPUExecutionProvider'])
    return tok,session
def vector(text):
    with lock:tok,session=model()
    ids=np.asarray([tok.encode(text).ids],dtype=np.int64)
    out=session.run(None,{'input_ids':ids,'attention_mask':np.ones_like(ids),'token_type_ids':np.zeros_like(ids)})[0][0].mean(axis=0)
    return out/max(float(np.linalg.norm(out)),1e-8)
def chunks(f):
    title=(f['name']+' '+f['note'])[:180]
    body=zlib.decompress(f['body']).decode() if f['body'] else ''
    body=re.sub(r'\s+',' ',body).strip()
    if not body:yield 'passage: '+title;return
    offsets=list(range(0,max(len(body)-60,1),480))
    if len(offsets)>48:offsets=[offsets[round(i*(len(offsets)-1)/47)] for i in range(48)]
    for pos in offsets:yield 'passage: '+title+'\n'+body[pos:pos+560]
def build(stop,report):
    c=core.db()
    try:
        where=" from files f where (body is not null or note<>'' or kind='Документы') and not exists(select 1 from vectors v where v.fid=f.id)"
        total=c.execute('select count(*)'+where).fetchone()[0]
        n=0;last=0;cursor=-1
        while not stop():
            batch=c.execute('select id,name,note,stamp,body'+where+' and f.id>? order by f.id limit 20',(cursor,)).fetchall()
            if not batch:break
            for f in batch:
                if stop():return
                cursor=f['id']
                if time.monotonic()-last>.5:
                    report(f'Нейроиндекс   ·   {n} из {total}   ·   '+f['name'][:55]);last=time.monotonic()
                vecs=[]
                for part in chunks(f):
                    if stop():return
                    vecs.append(vector(part).astype('<f2').tobytes())
                with c:
                    c.execute('insert or ignore into vectors select id,? from files where id=? and stamp is ? and note is ?',(b''.join(vecs),f['id'],f['stamp'],f['note']))
                n+=1
    finally:c.close()
@functools.lru_cache(maxsize=16)
def question(q):return vector('query: '+q[:1500])
def rank(c,q,d,year,topic,start,end,limit,offset):
    cond=[];args=[]
    for col,val in [('d=',d),('substr(dt,1,4)=',year),('topic=',topic),('dt>=',start),('dt<=',end)]:
        if val:cond.append(col+'?');args.append(val)
    exact=core.query(c,q,d,year,topic,start,end,500,0) if any(w not in core.STOP for w in core.tokens(q)) else []
    scores={f['id']:1.1-i*.00001 for i,f in enumerate(exact)}
    v=question(q.strip())
    cur=c.execute('select fid,vec from vectors join files on fid=files.id'+(' where '+' and '.join(cond) if cond else ''),args)
    while batch:=cur.fetchmany(128):
        lengths=[len(x['vec'])//768 for x in batch]
        arr=np.frombuffer(b''.join(x['vec'] for x in batch),dtype='<f2').reshape(-1,384).astype('f')
        sims=np.maximum.reduceat(np.einsum('ij,j->i',arr,v),np.cumsum([0]+lengths[:-1]))
        for x,s in zip(batch,sims):
            i=x['fid']
            scores[i]=float(s)+(.08 if i in scores else 0)
    ids=sorted(scores,key=scores.get,reverse=True)[:500][offset:offset+limit]
    if not ids:return []
    data={f['id']:f for f in c.execute('select f.id,d,path,f.name,dt,size,kind,topic,status,drives.name as drive from files f join drives on drives.id=d where f.id in ('+','.join('?'*len(ids))+')',ids)}
    return [data[i] for i in ids if i in data]


